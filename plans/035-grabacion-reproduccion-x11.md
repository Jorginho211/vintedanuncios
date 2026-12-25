# Plan 035 — Grabación y reproducción de eventos X11 para pruebas manuales del captcha

**Estado:** implementado y verificado en el contenedor `selenium` con entradas
sintéticas (sin E2E contra Vinted ni `--publish`).

## Objetivo

Disponer de una herramienta **manual** para grabar y reproducir eventos reales del
sistema operativo (movimientos del ratón, clics izquierdo/derecho, swipes, teclado
y scroll) sobre el Xvfb del contenedor `selenium`, con el Firefox abierto a pantalla
completa y el perfil de la cuenta indicada. Permite probar el slider del captcha sin
pasar por Selenium ActionChains ni JavaScript. No se integra con `publish`, `reply`
ni el scheduler, y no incluye mecanismos anti-CAPTCHA en el flujo automático
(`CONSTITUTION.md` §2.6 permanece intacto).

## Decisiones acordadas con el propietario

1. **Resolución fija del grid:** `SE_SCREEN_WIDTH=1280`, `SE_SCREEN_HEIGHT=720` en
   el servicio `selenium`. Hay que recrear el contenedor para que Xvfb lo aplique.
2. **Firefox a ventana completa:** `--kiosk` (pantalla completa exacta de 1280×720
   sin barras; `--fullscreen` no existe como opción de Firefox 161). Se lanza con
   `--no-remote --profile /sessions/<Cuenta>` y `https://www.vinted.es` por defecto.
3. **Ambos comandos reciben la cuenta:** `vinted-record <Cuenta>` y
   `vinted-replay <Cuenta> [--speed N]` abren cada uno Firefox con ese perfil.
4. **Un único fichero compartido:** `Data/recordings/recording.json` para todas las
   cuentas (ficheros planos, sin subcarpetas; ya ignorado por `Data/*` en Git).
5. **Ejecución dentro de `selenium`:** `docker compose exec -T selenium ...`, sin
   agente HTTP, sin nuevos puertos y sin montar el socket de Docker.
6. **Control de la grabación:** un solo comando que graba hasta pulsar Enter.
7. **Fidelidad exacta:** timestamps del servidor X y deltas originales, con
   `--speed` para acelerar/frenar; se comprueba la resolución antes de reproducir.
8. **Cierre siempre:** ambos comandos cierran Firefox en `finally` y liberan el
   lock `/sessions/.selenium.lock`.
9. **Stack:** `python-xlib` (XRecord para grabar, XTest para reproducir), con
   `xdotool` para localizar/esperar la ventana de Firefox. Cubre ratón, teclado y
   scroll; el swipe es la secuencia pulsar + mover + soltar.
10. **Montaje de `Data`:** `./Data:/Data:rw` en `selenium` y exclusión explícita de
    `recordings` de `_accounts()` y del escaneo, con tests. Se documenta el cambio
    respecto al montaje `:ro` anterior.

## Cambios por fase

### Fase 1 — Aislamiento de `Data/recordings` en la app
- Constante compartida `RECORDINGS_DIR_NAME = "recordings"` (o filtro en
  `subdirectories()`).
- `features/run_sweep/handler.py::_accounts()` y
  `features/scan_listings/handler.py::handle()` ignoran esa carpeta.
- Tests unitarios: `reply` no trata `recordings` como cuenta ni crea perfiles;
  `sweep`/`scan` no lo recorren como categoría.

### Fase 2 — Scripts X11 en `tools/`
- `tools/x11_input.py`: arranque de Firefox (`--no-remote --profile
  /sessions/<Cuenta> --kiosk <url>`), validación del nombre de cuenta como en
  `check_session`, lock `/sessions/.selenium.lock`, espera de ventana con
  `xdotool`, verificación de geometría, grabación con XRecord (proceso hijo que
  escribe JSONL con timestamps del servidor X y manejo del wrap de 32 bits),
  reproducción con XTest y `--speed`, lock propio `/Data/recordings/.input.lock`.
  Formato `{"version": 1, "screen": [w, h], "events": [...]}`. Sin registrar
  valores de teclas en logs.
- `tools/vinted-record` y `tools/vinted-replay`: wrappers ejecutables.

### Fase 3 — Imagen y Compose
- `Dockerfile.selenium`: base `selenium/standalone-firefox:161.0-20261124` +
  `xdotool`, `xinput`, `x11-xkb-utils`, `procps` + `python-xlib` en
  `/home/seluser/venv` + scripts en `/usr/local/bin`.
- `docker-compose.yaml`: `build` del servicio `selenium` con ese Dockerfile e
  imagen `vinted-anuncios-selenium:local`, `SE_SCREEN_WIDTH=1280`,
  `SE_SCREEN_HEIGHT=720`, `./Data:/Data:rw` (en vez de `:ro`).

### Fase 4 — Documentación y verificación
- `README.md`, `docs/architecture.md`, `docs/security.md`.
- Verificación: `ruff`, `mypy`, `pytest`, `docker compose config`, `build`,
  `xdotool getdisplaygeometry` → `1280 720`, prueba de grabar/reproducir una
  secuencia sintética con `--speed 1.0`, sin `--publish` ni E2E contra Vinted.


## Seguimiento

- Plan 036 (decisión posterior del propietario): la reproducción de
  `recording.json` se integra como paso previo en `publish`/`sweep` reales, por
  cuenta, mediante agente HTTP interno síncrono (sin socket Docker). La
  grabación manual sigue siendo la del plan 035; no se añade resolución
  automática de CAPTCHA.
