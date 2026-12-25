from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal
from urllib import error

import pytest

from vinted_anuncios.adapters.recording_player import RecordingPlayer
from vinted_anuncios.shared.settings import Settings, load_settings


def _settings(tmp_path: Path, **env: str) -> Settings:
    base = {
        "DATA_DIR": str(tmp_path / "Data"),
        "PROFILES_DIR": str(tmp_path / "sessions"),
        "REPLAY_URL": "http://selenium:8765",
        "REPLAY_TIMEOUT_SECONDS": "900",
    }
    base.update(env)
    return load_settings(base)


def test_omite_si_no_hay_grabacion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    called = False

    def forbidden(*_args: object, **_kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("no debe llamar a urlopen")

    monkeypatch.setattr("vinted_anuncios.adapters.recording_player.request.urlopen", forbidden)
    player = RecordingPlayer(_settings(tmp_path), logging.getLogger("test"))

    with caplog.at_level(logging.INFO):
        player.play_for_account("CuentaA")

    assert called is False
    assert "se omite la reproducción previa" in caplog.text


def test_reproduce_cuando_existe_grabacion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    recording = tmp_path / "Data" / "recordings" / "recording.json"
    recording.parent.mkdir(parents=True)
    recording.write_text("{}", encoding="utf-8")
    captured: dict[str, object] = {}

    class Response:
        def read(self) -> bytes:
            return json.dumps({"ok": True, "skipped": False, "events": 472}).encode("utf-8")

        def __enter__(self) -> Response:
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> Literal[False]:
            return False

    def fake_urlopen(req: object, timeout: float) -> Response:
        captured["url"] = req.full_url  # type: ignore[attr-defined]
        captured["timeout"] = timeout
        captured["auth"] = req.headers.get("Authorization")  # type: ignore[attr-defined]
        captured["body"] = req.data  # type: ignore[attr-defined]
        return Response()

    monkeypatch.setattr("vinted_anuncios.adapters.recording_player.request.urlopen", fake_urlopen)
    player = RecordingPlayer(_settings(tmp_path), logging.getLogger("test"))

    with caplog.at_level(logging.INFO):
        player.play_for_account("CuentaA")

    assert captured["url"] == "http://selenium:8765/replay/CuentaA"
    assert captured["timeout"] == 900.0
    assert captured["auth"] is None
    assert json.loads(captured["body"]) == {"url": "https://www.vinted.es", "speed": 1.0}  # type: ignore[arg-type]
    assert "Grabación reproducida para CuentaA" in caplog.text


def test_envia_token_cuando_esta_configurado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording = tmp_path / "Data" / "recordings" / "recording.json"
    recording.parent.mkdir(parents=True)
    recording.write_text("{}", encoding="utf-8")
    captured: dict[str, object] = {}

    class Response:
        def read(self) -> bytes:
            return b'{"ok": true, "skipped": false, "events": 1}'

        def __enter__(self) -> Response:
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> Literal[False]:
            return False

    def fake_urlopen(req: object, timeout: float) -> Response:
        captured["auth"] = req.headers.get("Authorization")  # type: ignore[attr-defined]
        return Response()

    monkeypatch.setattr("vinted_anuncios.adapters.recording_player.request.urlopen", fake_urlopen)
    player = RecordingPlayer(_settings(tmp_path, REPLAY_TOKEN="secreto"), logging.getLogger("test"))
    player.play_for_account("CuentaA")

    assert captured["auth"] == "Bearer secreto"


@pytest.mark.parametrize(
    "failure",
    [
        error.URLError("no conecta"),
        TimeoutError("timeout"),
        OSError("boom"),
    ],
)
def test_fallo_de_red_no_propaga(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: Exception,
) -> None:
    recording = tmp_path / "Data" / "recordings" / "recording.json"
    recording.parent.mkdir(parents=True)
    recording.write_text("{}", encoding="utf-8")

    def fake_urlopen(*_args: object, **_kwargs: object) -> object:
        raise failure

    monkeypatch.setattr("vinted_anuncios.adapters.recording_player.request.urlopen", fake_urlopen)
    player = RecordingPlayer(_settings(tmp_path), logging.getLogger("test"))

    with caplog.at_level(logging.WARNING):
        player.play_for_account("CuentaA")

    assert "No se pudo reproducir la grabación para CuentaA" in caplog.text
    assert "se continúa con la publicación" in caplog.text


def test_respuesta_error_no_propaga(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    recording = tmp_path / "Data" / "recordings" / "recording.json"
    recording.parent.mkdir(parents=True)
    recording.write_text("{}", encoding="utf-8")

    class Response:
        def read(self) -> bytes:
            return b'{"ok": false, "error": "Fallo X11"}'

        def __enter__(self) -> Response:
            return self

        def __exit__(self, exc_type: object, exc: object, tb: object) -> Literal[False]:
            return False

    monkeypatch.setattr(
        "vinted_anuncios.adapters.recording_player.request.urlopen",
        lambda *_a, **_k: Response(),
    )
    player = RecordingPlayer(_settings(tmp_path), logging.getLogger("test"))

    with caplog.at_level(logging.WARNING):
        player.play_for_account("CuentaA")

    assert "Fallo X11" in caplog.text
