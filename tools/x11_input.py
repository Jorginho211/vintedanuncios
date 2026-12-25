#!/usr/bin/env python3
"""Grabación y reproducción de eventos X11 reales sobre el Xvfb del grid Selenium."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

from Xlib import XK, X
from Xlib import display as xdisplay
from Xlib.ext import record
from Xlib.protocol import rq

VERSION = 1
SESSIONS_DIR = Path(os.environ.get("SESSIONS_DIR", "/sessions"))
RECORDING_FILE = Path(os.environ.get("RECORDING_FILE", "/Data/recordings/recording.json"))
INPUT_LOCK_FILE = RECORDING_FILE.parent / ".input.lock"
SELENIUM_LOCK_FILE = SESSIONS_DIR / ".selenium.lock"
HOME_URL = "https://www.vinted.es"
EXPECTED_WIDTH = 1280
EXPECTED_HEIGHT = 720
MASK_32 = 0xFFFFFFFF
MAX_INTERPOLATION_STEP = 8
EVENT_TYPES = {
    X.KeyPress: "key_press",
    X.KeyRelease: "key_release",
    X.ButtonPress: "button_press",
    X.ButtonRelease: "button_release",
    X.MotionNotify: "move",
}


class InputError(Exception):
    """Error de validación o ejecución de la herramienta de entrada X11."""


@contextmanager
def file_lock(path: Path, *, blocking: bool = True) -> Iterator[None]:
    """Bloqueo de fichero cross-process con fcntl.flock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as handle:
        mode = fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB)
        try:
            fcntl.flock(handle.fileno(), mode)
        except BlockingIOError as exc:
            raise InputError(f"Ya hay otra grabación o reproducción en curso ({path})") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def validate_account(name: str) -> Path:
    """Valida el nombre de cuenta y devuelve su carpeta de perfil en sessions/."""
    if not name or name in {".", ".."} or Path(name).name != name:
        raise InputError(f"Nombre de cuenta no válido: {name!r}")
    profile = SESSIONS_DIR / name
    if not profile.is_dir():
        raise InputError(f"No existe la carpeta de perfil {profile}")
    if not os.access(profile, os.W_OK):
        raise InputError(f"El perfil {profile} no es escribible por el usuario del contenedor")
    return profile


def _visible_firefox_window() -> str | None:
    result = subprocess.run(
        ["xdotool", "search", "--onlyvisible", "--class", "firefox"],
        capture_output=True,
        text=True,
        check=False,
    )
    ids = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return ids[0] if ids else None


def _window_geometry(wid: str) -> tuple[int, int, int, int]:
    result = subprocess.run(
        ["xdotool", "getwindowgeometry", "--shell", wid],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise InputError(f"No se pudo leer la geometría de la ventana {wid}")
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return (int(values["X"]), int(values["Y"]), int(values["WIDTH"]), int(values["HEIGHT"]))


def _wait_for_fullscreen_window(proc: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise InputError("Firefox terminó antes de abrir la ventana")
        wid = _visible_firefox_window()
        if wid is not None:
            geometry = _window_geometry(wid)
            expected = (0, 0, EXPECTED_WIDTH, EXPECTED_HEIGHT)
            if geometry != expected:
                x, y, width, height = geometry
                raise InputError(
                    f"Geometría inesperada de Firefox: {width}x{height} en ({x},{y}); "
                    f"se esperaba {EXPECTED_WIDTH}x{EXPECTED_HEIGHT} en (0,0)"
                )
            return
        time.sleep(0.25)
    raise InputError("Firefox no abrió ninguna ventana visible en 30 s")


def _terminate_process_group(proc: subprocess.Popen[bytes]) -> None:
    # No interrumpir el cierre si llega una segunda señal durante la limpieza.
    # `signal.signal` solo funciona en el hilo principal; el agente HTTP de
    # replay invoca esta función desde un hilo de ThreadingHTTPServer.
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)


def launch_firefox(account: str, url: str = HOME_URL) -> subprocess.Popen[bytes]:
    """Abre Firefox a pantalla completa con el perfil de la cuenta y --no-remote."""
    profile = validate_account(account)
    if _visible_firefox_window() is not None:
        raise InputError("Ya hay un Firefox abierto en el grid; ciérralo antes de continuar")
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":99.0")
    proc = subprocess.Popen(
        [
            "firefox",
            "--no-remote",
            "--profile",
            str(profile),
            "--kiosk",
            url,
        ],
        env=env,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_fullscreen_window(proc)
    except BaseException:
        _terminate_process_group(proc)
        raise
    return proc


def _record_worker(jsonl_path: Path) -> None:
    """Proceso hijo que escribe los eventos XRecord recibidos, línea a línea."""
    display = xdisplay.Display()
    context = display.record_create_context(
        0,
        [record.AllClients],
        [
            {
                "core_requests": (0, 0),
                "core_replies": (0, 0),
                "ext_requests": (0, 0, 0, 0),
                "ext_replies": (0, 0, 0, 0),
                "delivered_events": (0, 0),
                "device_events": (X.KeyPress, X.MotionNotify),
                "errors": (0, 0),
                "client_started": False,
                "client_died": False,
            }
        ],
    )
    parser = rq.EventField(None)

    def on_reply(reply: Any) -> None:
        if reply.category != record.FromServer or reply.client_swapped:
            return
        data = reply.data
        while len(data):
            ev, data = parser.parse_binary_value(data, display.display, None, None)
            event_name = EVENT_TYPES.get(ev.type)
            if event_name is None:
                continue
            item: dict[str, Any] = {
                "type": event_name,
                "t": int(ev.time),
                "detail": int(ev.detail),
            }
            if event_name == "move" or event_name.startswith("button_"):
                item["x"] = int(ev.root_x)
                item["y"] = int(ev.root_y)
            if event_name.startswith("key_"):
                keysym = display.keycode_to_keysym(item["detail"], 0)
                item["keysym"] = XK.keysym_to_string(keysym) or ""
            if hasattr(ev, "state"):
                item["state"] = int(ev.state)
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
            out.flush()

    with jsonl_path.open("w", encoding="utf-8") as out:
        out.flush()
        display.record_enable_context(context, on_reply)
        display.record_free_context(context)


def _wait_for_worker(jsonl_path: Path, worker: subprocess.Popen[bytes], stderr_path: Path) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if jsonl_path.exists():
            return
        if worker.poll() is not None:
            details = stderr_path.read_text(encoding="utf-8", errors="replace").strip()
            raise InputError(f"El grabador XRecord falló al arrancar: {details}")
        time.sleep(0.1)
    raise InputError("El grabador XRecord no arrancó en 10 s")


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            # Última línea truncada al detener el proceso hijo.
            continue
        if isinstance(item, dict):
            items.append(item)
    return items


def _save_recording(raw_events: list[dict[str, Any]]) -> None:
    if not raw_events:
        raise InputError("No se capturó ningún evento")
    origin = int(raw_events[0]["t"])
    events = []
    for ev in raw_events:
        relative = {
            key: ((int(value) - origin) & MASK_32) if key == "t" else value
            for key, value in ev.items()
        }
        events.append(relative)
    payload = {
        "version": VERSION,
        "screen": [EXPECTED_WIDTH, EXPECTED_HEIGHT],
        "events": events,
    }
    tmp_path = RECORDING_FILE.with_name(RECORDING_FILE.name + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(RECORDING_FILE)


def cmd_record(account: str, url: str) -> None:
    """Graba hasta que el usuario pulsa Enter y guarda la grabación compartida."""
    with file_lock(INPUT_LOCK_FILE, blocking=False), file_lock(SELENIUM_LOCK_FILE):
        proc = launch_firefox(account, url)
        try:
            RECORDING_FILE.parent.mkdir(parents=True, exist_ok=True)
            jsonl_path = RECORDING_FILE.parent / ".recording.tmp.jsonl"
            stderr_path = RECORDING_FILE.parent / ".recording.stderr"
            with stderr_path.open("wb") as stderr_file:
                worker = subprocess.Popen(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "_record-worker",
                        str(jsonl_path),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_file,
                    start_new_session=True,
                )
                try:
                    _wait_for_worker(jsonl_path, worker, stderr_path)
                    print(
                        "Grabando eventos... resuelve el captcha por VNC y pulsa Enter para parar."
                    )
                    with suppress(EOFError):
                        input()
                    unexpected = worker.poll()
                finally:
                    _terminate_process_group(worker)
            if unexpected is not None and unexpected != 0:
                details = stderr_path.read_text(encoding="utf-8", errors="replace").strip()
                raise InputError(f"El grabador XRecord terminó inesperadamente: {details}")
            events = _load_jsonl(jsonl_path)
            jsonl_path.unlink(missing_ok=True)
            _save_recording(events)
            print(f"Grabación guardada en {RECORDING_FILE} ({len(events)} eventos)")
        finally:
            _terminate_process_group(proc)


def _load_recording() -> dict[str, Any]:
    if not RECORDING_FILE.is_file():
        raise InputError(f"No existe la grabación {RECORDING_FILE}")
    try:
        payload = json.loads(RECORDING_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"No se pudo leer {RECORDING_FILE}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("version") != VERSION:
        raise InputError(f"Formato de grabación no soportado en {RECORDING_FILE}")
    events = payload.get("events")
    screen = payload.get("screen")
    if not isinstance(events, list) or not isinstance(screen, list) or len(screen) != 2:
        raise InputError(f"Grabación incompleta en {RECORDING_FILE}")
    return payload


def _interpolate_points(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    dx, dy = end[0] - start[0], end[1] - start[1]
    steps = max(1, max(abs(dx), abs(dy)) // MAX_INTERPOLATION_STEP)
    if steps == 1:
        return [end]
    return [
        (round(start[0] + dx * step / steps), round(start[1] + dy * step / steps))
        for step in range(1, steps + 1)
    ]


def _play_events(display: Any, events: list[dict[str, Any]], speed: float) -> None:
    cursor = (EXPECTED_WIDTH // 2, EXPECTED_HEIGHT // 2)
    # XRecord entrega timestamps del servidor X en milisegundos; el reloj
    # monotónico evita acumular el coste de los viajes de ida y vuelta al servidor.
    origin = time.monotonic()
    previous_deadline = origin
    held_buttons: set[int] = set()
    for ev in events:
        current_t = int(ev["t"])
        deadline = origin + current_t / (1000.0 * speed)
        etype = ev["type"]
        if etype == "move":
            target = (int(ev["x"]), int(ev["y"]))
            points = _interpolate_points(cursor, target)
            for index, (px, py) in enumerate(points):
                point_deadline = previous_deadline + (deadline - previous_deadline) * (
                    (index + 1) / len(points)
                )
                remaining = point_deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                display.xtest_fake_input(X.MotionNotify, 0, X.CurrentTime, X.NONE, px, py)
                display.sync()
            cursor = target
        else:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            event_type = {
                "button_press": X.ButtonPress,
                "button_release": X.ButtonRelease,
                "key_press": X.KeyPress,
                "key_release": X.KeyRelease,
            }.get(etype)
            if event_type is not None:
                detail = int(ev["detail"])
                display.xtest_fake_input(event_type, detail)
                display.sync()
                if etype == "button_press":
                    held_buttons.add(detail)
                elif etype == "button_release":
                    held_buttons.discard(detail)
        previous_deadline = deadline
    # Si la grabación terminó a mitad de un arrastre, no dejamos botones pulsados.
    for button in sorted(held_buttons):
        display.xtest_fake_input(X.ButtonRelease, button)
        display.sync()


def replay_recording(
    account: str,
    url: str = HOME_URL,
    speed: float = 1.0,
    *,
    take_selenium_lock: bool = True,
) -> dict[str, Any]:
    """Reproduce la grabación compartida.

    Cuando `take_selenium_lock` es False, el caller debe haber adquirido ya
    `/sessions/.selenium.lock` (caso: agente interno invocado por `vinted`).
    """
    if speed <= 0:
        raise InputError("--speed debe ser mayor que 0")
    recording = _load_recording()
    locks = [file_lock(INPUT_LOCK_FILE, blocking=False)]
    if take_selenium_lock:
        locks.append(file_lock(SELENIUM_LOCK_FILE))
    from contextlib import ExitStack

    with ExitStack() as stack:
        for lock in locks:
            stack.enter_context(lock)
        proc = launch_firefox(account, url)
        try:
            display = xdisplay.Display()
            geometry = display.screen().root.get_geometry()
            recorded_screen = recording["screen"]
            if (geometry.width, geometry.height) != tuple(recorded_screen):
                raise InputError(
                    f"Resolución actual {geometry.width}x{geometry.height} distinta de la "
                    f"grabación {recorded_screen[0]}x{recorded_screen[1]}; "
                    f"recrea el contenedor selenium a {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}"
                )
            events: list[dict[str, Any]] = recording["events"]
            _play_events(display, events, speed)
            return {"events": len(events), "recording": str(RECORDING_FILE)}
        finally:
            _terminate_process_group(proc)


def cmd_replay(account: str, url: str, speed: float) -> None:
    """Abre Firefox con el perfil indicado y reproduce la grabación compartida."""
    result = replay_recording(account, url, speed, take_selenium_lock=True)
    print(f"Reproducidos {result['events']} eventos desde {result['recording']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Graba y reproduce eventos X11 reales en el Xvfb del grid Selenium."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    record_parser = subparsers.add_parser("record", help="Graba hasta pulsar Enter")
    record_parser.add_argument("account", help="Nombre de la carpeta de perfil en sessions/")
    record_parser.add_argument("--url", default=HOME_URL, help="URL inicial de Firefox")
    replay_parser = subparsers.add_parser("replay", help="Reproduce la grabación compartida")
    replay_parser.add_argument("account", help="Nombre de la carpeta de perfil en sessions/")
    replay_parser.add_argument("--url", default=HOME_URL, help="URL inicial de Firefox")
    replay_parser.add_argument(
        "--speed", type=float, default=1.0, help="Factor de velocidad (1.0 = deltas originales)"
    )
    worker_parser = subparsers.add_parser("_record-worker", help=argparse.SUPPRESS)
    worker_parser.add_argument("jsonl_path")
    return parser


def _raise_interrupt(_signum: int, _frame: Any) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in {"record", "replay"}:
        signal.signal(signal.SIGINT, _raise_interrupt)
        signal.signal(signal.SIGTERM, _raise_interrupt)
    try:
        if args.command == "record":
            cmd_record(args.account, args.url)
        elif args.command == "replay":
            cmd_replay(args.account, args.url, args.speed)
        elif args.command == "_record-worker":
            _record_worker(Path(args.jsonl_path))
    except KeyboardInterrupt:
        print("Interrumpido; Firefox cerrado.", file=sys.stderr)
        return 130
    except InputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
