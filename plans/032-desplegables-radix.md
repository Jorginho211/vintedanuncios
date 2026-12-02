# Plan 032 — Desplegables Radix del formulario de publicación

**Estado:** completado (validado el 2026-12-02 con CuentaA en `--check-submit`).

**Objetivo:** recuperar el flujo de `publish` después de que Vinted sustituyera
los campos de categoría, marca, talla, color y estado por desplegables Radix
basados en botones.

## Diagnóstico

- Categoría, marca, talla, color y estado ya no son `input`: son `<button>` con
  `aria-expanded` y `data-state`.
- `arguments[0].click()` (clic por JavaScript) no dispara los eventos de puntero
  que Radix necesita para abrir el desplegable; el clic nativo sí.
- Las opciones del desplegable siguen siendo `div[role="checkbox"]` o
  `div[role="radio"]`; en categoría el clic nativo puede fallar con
  `ElementNotInteractableException` porque no logra desplazarlas a la vista, así
  que se activan por JavaScript.
- La sugerencia de marca ya no está en el atributo `value` del control, sino en
  el texto del botón (`...--value`). Leer solo `value` hacía que el publicador
  intentara buscar una marca ya sugerida y fallara al no ofrecer opciones.
- El campo de talla se confirma por el texto del botón (`S`) o por
  `aria-checked` de la opción, no por un `input` oculto.

## Cambios

- `adapters/vinted_wait.py`: nuevo `click_css_native` (clic real con
  `wait_for_clickable` y reintento ante nodos obsoletos).
- `adapters/selectors.py`: la talla pasa a
  `[data-testid^="category-size-single-grid"][id="size"]` (botón).
- `adapters/vinted_publisher.py`:
  - categoría, marca, talla, color, estado y envío se abren con
    `click_css_native`;
  - las opciones siguen usando clic JavaScript;
  - `_control_text` lee `value` y, si no existe, el texto del botón;
  - la sugerencia de marca y la talla confirmada usan `_control_text`;
  - el diagnóstico `--check-submit` incluye color y estado.
- `tests/fixtures/vinted_snapshot.html`: refleja los controles como botones.
- Tests unitarios: clic nativo del disparador, opciones por JavaScript, marca
  sugerida en el texto del botón y `click_css_native`.
- `CONSTITUTION.md`, `docs/architecture.md` y `docs/checklist.md` actualizados.

## Validación

- Diagnóstico en vivo con CuentaA: categoría, marca, talla, color, estado y
  envío quedaron seleccionados; «Subir» habilitado sin pulsarlo.
- `poetry run vinted publish --check-submit`: el formulario se rellenó y el
  diagnóstico terminó en «diagnóstico (sin pulsar Subir)», sin borrar carpetas.
- `ruff check`, `ruff format --check`, `mypy src tests` y `pytest` en verde.
