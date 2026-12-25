from __future__ import annotations

import json
import logging
from urllib import error, request

from ..shared.settings import Settings

RECORDING_RELATIVE_PATH = "recordings/recording.json"


class RecordingPlayer:
    """Solicita al contenedor `selenium` reproducir la grabación compartida.

    El replay se ejecuta de forma síncrona por HTTP interno en la red de
    Compose. No toma el lock de Selenium: el caller debe mantenerlo.
    """

    def __init__(self, settings: Settings, logger: logging.Logger) -> None:
        self._settings = settings
        self._logger = logger

    def play_for_account(self, account: str) -> None:
        recording = self._settings.data_dir / RECORDING_RELATIVE_PATH
        if not recording.is_file():
            self._logger.info(
                "No hay grabación en %s; se omite la reproducción previa para %s",
                recording,
                account,
            )
            return

        url = f"{self._settings.replay_url}/replay/{account}"
        payload = json.dumps({"url": "https://www.vinted.es", "speed": 1.0}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self._settings.replay_token:
            headers["Authorization"] = f"Bearer {self._settings.replay_token}"
        req = request.Request(url, data=payload, headers=headers, method="POST")

        self._logger.info("Reproduciendo grabación previa para %s", account)
        try:
            with request.urlopen(req, timeout=self._settings.replay_timeout_seconds) as response:
                raw = response.read()
        except (error.URLError, TimeoutError, OSError) as exc:
            self._logger.warning(
                "No se pudo reproducir la grabación para %s: %s; se continúa con la publicación",
                account,
                exc,
            )
            return

        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._logger.warning(
                "Respuesta inválida del replay para %s: %s; se continúa con la publicación",
                account,
                exc,
            )
            return

        if not isinstance(data, dict):
            self._logger.warning(
                "Respuesta inválida del replay para %s; se continúa con la publicación",
                account,
            )
            return
        if data.get("skipped"):
            self._logger.info(
                "Reproducción omitida para %s: %s", account, data.get("reason", "desconocido")
            )
            return
        if not data.get("ok"):
            self._logger.warning(
                "No se pudo reproducir la grabación para %s: %s; se continúa con la publicación",
                account,
                data.get("error", "error desconocido"),
            )
            return
        self._logger.info(
            "Grabación reproducida para %s (%s eventos)", account, data.get("events", "?")
        )
