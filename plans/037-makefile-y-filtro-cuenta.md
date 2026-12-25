# 037. Makefile y filtro por cuenta en CLI

## Objetivo

Añadir un `Makefile` en la raíz para ejecutar desde el host los comandos más
frecuentes dentro de los contenedores, y permitir limitar `publish`/`reply`/
`sweep` a una cuenta concreta.

## Decisiones

- `make publish ACCOUNT=CuentaA` ejecuta
  `docker compose run --rm vinted publish --publish --account CuentaA`.
- `make reply ACCOUNT=CuentaA` ejecuta
  `docker compose run --rm vinted reply --publish --account CuentaA`.
- `make record/replay/check-session` delegan en los comandos existentes del
  contenedor `selenium`/`vinted`; `replay` acepta `SPEED=1.0`.
- `publish`, `reply` y `sweep` aceptan `--account <nombre>` (opcional). Sin la
  opción mantienen el comportamiento actual (todas las cuentas).
- Si se pasa `--account` y la carpeta `Data/<cuenta>` no existe, el comando
  falla con `ConfigError` (exit 1). No se publica/responde nada.
- El scheduler no cambia: sigue ejecutando el barrido completo sin filtro.

## Cambios

- `Makefile`: targets `help`, `up`, `down`, `build`, `logs`, `publish`, `reply`,
  `record`, `replay`, `check-session`.
- `src/vinted_anuncios/cli.py`: opción `--account` en `publish`, `reply`,
  `sweep`; se propaga al handler.
- `src/vinted_anuncios/features/run_sweep/handler.py`: parámetro `account`;
  filtra cuentas para reply y listings/cuentas runtime para publish; valida
  existencia de la cuenta.
- `src/vinted_anuncios/features/scan_listings/handler.py`/`query.py`: filtro
  opcional por cuenta durante el escaneo (evita procesar otras cuentas).
- Tests: CLI, run_sweep/handler, scan_listings.
- `README.md`: documentar `--account` y ejemplos con `make`.

## No incluido

- No se añaden targets con `--dry-run`/`--simulate-send` (se pueden invocar con
  `docker compose run --rm ...`).
- No se cambia el scheduler ni los comandos `record`/`replay`.
