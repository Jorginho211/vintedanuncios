# Plan 036 — Reproducción previa de grabación X11 antes de publicar

**Estado:** implementado.

## Objetivo

Antes de publicar anuncios (`publish`/`sweep`) en modos reales, reproducir la
grabación manual `Data/recordings/recording.json` una vez por cada cuenta con
anuncios pendientes, justo antes de iterar y publicar esa cuenta.

## Decisiones

- Solo modos reales de publicación: `--publish`, `--simulate-send`,
  `--check-submit`. Nunca en `--dry-run` ni en `reply`.
- Si `Data/recordings/recording.json` no existe, se omite el paso con log.
- Si la reproducción falla (red, timeout, error del replay, geometría, etc.),
  se registra `warning` y se continúa con la publicación de esa cuenta.
- La grabación se reproduce, no se graba (`vinted-replay` / `recording.json` ya
  existente).
- La CLI se ejecuta en el contenedor `vinted`; la reproducción X11 ocurre dentro
  de `selenium` mediante un endpoint HTTP interno síncrono en la red de Compose
  (sin puerto publicado al host, sin socket Docker).
- Se mantiene un **único lock** de Selenium para todo el barrido real
  (`sessions/.selenium.lock`), igual que antes. El endpoint interno no toma ese
  lock (el caller ya lo mantiene) para evitar deadlock; sí usa el lock propio de
  entrada X11.
- `REPLAY_TIMEOUT_SECONDS` (por defecto 900) controla el timeout de lectura; la
  grabación puede durar varios minutos.
- Actualiza la decisión del plan 035: la reproducción se integra en publish por
  decisión explícita del propietario; `CONSTITUTION.md` §2.6 sigue intacto (sin
  resolución automática de CAPTCHA ni evasión distinta; riesgo ToS aceptado).

## Cambios

- `tools/x11_input.py`: `replay_recording(..., take_selenium_lock=...)` reutilizable.
- `tools/replay_server.py` + `tools/replay-server.conf`: agente HTTP síncrono en
  `selenium` (supervisor), protegido por token opcional.
- `adapters/recording_player.py`: cliente HTTP inyectable; fallo/ausencia => no bloquea.
- `features/publish_listings/handler.py`: hook `before_account` por cuenta.
- `features/run_sweep/handler.py`: replay por cuenta en publish real bajo el lock único.
- `settings`: `REPLAY_URL`, `REPLAY_TOKEN`, `REPLAY_TIMEOUT_SECONDS`.
- Compose/Dockerfile selenium: agente interno; sin socket Docker.
- Docs/constitución/tests actualizados.
