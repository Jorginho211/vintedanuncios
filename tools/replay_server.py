#!/usr/bin/env python3
"""Agente HTTP interno (síncrono) para reproducir la grabación X11.

Se ejecuta dentro del contenedor `selenium` y escucha solo en la red de
Compose (sin puerto publicado al host). El caller (`vinted`) mantiene el lock
`/sessions/.selenium.lock`; este agente NO lo adquiere para evitar deadlock.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from x11_input import (
    HOME_URL,
    RECORDING_FILE,
    InputError,
    replay_recording,
)

HOST = os.environ.get("REPLAY_SERVER_HOST", "0.0.0.0")
PORT = int(os.environ.get("REPLAY_SERVER_PORT", "8765"))
TOKEN = os.environ.get("REPLAY_TOKEN", "")


def _json(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, object]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    server_version = "vinted-replay-server/1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        sys.stderr.write(f"{self.address_string()} - {format % args}\n")

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if not path.startswith("/replay/"):
            _json(self, 404, {"ok": False, "error": "not_found"})
            return
        if TOKEN:
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {TOKEN}":
                _json(self, 401, {"ok": False, "error": "unauthorized"})
                return

        account = path.removeprefix("/replay/").strip("/")
        if not account:
            _json(self, 400, {"ok": False, "error": "missing_account"})
            return

        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            _json(self, 400, {"ok": False, "error": "invalid_json"})
            return
        if not isinstance(data, dict):
            _json(self, 400, {"ok": False, "error": "invalid_json"})
            return

        url = str(data.get("url") or HOME_URL)
        speed = float(data.get("speed", 1.0))

        if not RECORDING_FILE.is_file():
            _json(
                self,
                200,
                {
                    "ok": True,
                    "skipped": True,
                    "reason": "no_recording",
                    "recording": str(RECORDING_FILE),
                },
            )
            return

        try:
            # No tomamos .selenium.lock: el caller (vinted) ya lo mantiene.
            result = replay_recording(account, url, speed, take_selenium_lock=False)
        except InputError as exc:
            _json(self, 200, {"ok": False, "error": str(exc), "account": account})
            return
        except Exception as exc:  # pragma: no cover - defensivo
            _json(self, 200, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            return

        _json(self, 200, {"ok": True, "skipped": False, "account": account, **result})

    def do_GET(self) -> None:  # noqa: N802
        if urlsplit(self.path).path == "/health":
            _json(self, 200, {"ok": True})
            return
        _json(self, 404, {"ok": False, "error": "not_found"})


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"replay-server escuchando en {HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
