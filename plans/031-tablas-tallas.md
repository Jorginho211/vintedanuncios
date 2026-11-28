# Plan 031 — Tablas de tallas: ES explícita y tops por ancho

**Estado:** implementado. Sustituye las tablas del plan 025.

## Objetivo

- Pantalones: aplicar literalmente las 17 tuplas acordadas `(mínimo, máximo, W, ES)`,
  con ancho plano en centímetros y salida `WXX | ESXX`.
- Tops: calcular la talla solo con el ancho (XS a XXL), sin matriz ancho × largo.
- Mantener la interfaz `size_for(kind, width_cm, length_cm=None)`, aunque el largo
  ya no influye en el resultado.

## Decisiones acordadas con el propietario

- Los rangos son `[mínimo, máximo)`: las bandas publicadas `45–48`, `49–52`, …
  equivalen a `[45, 49)`, `[49, 53)`, …; por ejemplo `48,5` cm es XS.
- La talla ES de pantalones se lee de cada tupla; ya no se calcula como `W + 10`
  (p. ej. `W23 | ES34`, `W24 | ES34`, `W25 | ES36`).
- Fuera de tabla se recorta al extremo, sin error de escaneo: menos de `31,5` cm
  da `W23 | ES34` y `51,5` cm o más da `W42 | ES52`; menos de `45` cm da XS y
  `69` cm o más da XXL.
- `length_cm` se mantiene en la firma por compatibilidad con el handler y los
  tests, pero se ignora: `size_for("top", 45.0)` devuelve XS con o sin largo.
- `SizeError` queda reservado a tipos de talla desconocidos.
- El publicador no cambia: `matches_vinted_size` sigue admitiendo `WXX` o `ESXX`
  en pantalones y comparación exacta en tops.

## Cambios previstos

1. `shared/sizes.py`: tuplas con cuatro valores y comas, bandas de ancho de tops,
   recorte a extremos y docstrings actualizados.
2. Tests: tablas de pantalones y tops, límites y recorte, largo ignorado,
   escaneo (`40x30` → `W31 | ES42`, `45x70` → XS, `80x30` → XXL).
3. `CONSTITUTION.md`, `docs/architecture.md` y `docs/checklist.md`: nueva
   equivalencia y desaparición del error por medida fuera de tabla.
4. Notas en los planes 018 y 025 sobre las tablas sustituidas.
5. Verificación: `ruff check`, `mypy`, `pytest` y `--dry-run`. Sin `--publish`
   ni pruebas E2E contra Vinted.
