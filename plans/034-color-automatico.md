# Plan 034 — Retirada de la selección manual de color

**Estado:** completado.

**Objetivo:** dejar de elegir el color en el formulario de publicación porque
Vinted ya lo deduce automáticamente a partir de las fotos.

## Decisiones

- El flujo de `publish` deja de abrir el desplegable de color y de pulsar una
  sugerencia o el primer color de la lista.
- Se eliminan `_choose_color` y los selectores XPath que solo usaba ese paso.
- El selector `SELECTOR_COLOR` se conserva únicamente para que el diagnóstico
  `--check-submit` muestre qué color dedujo Vinted.
- El resto del formulario (categoría, marca, talla, estado y envío) no cambia.

## Cambios

- `adapters/vinted_publisher.py`: se quita la llamada a `_choose_color`, su
  método y la importación de `Keys`, que solo se usaba allí.
- `adapters/selectors.py`: se eliminan `XPATH_COLOR_SUGGESTION` y
  `XPATH_COLOR_FIRST`.
- `tests/integration/test_selectors.py`: se retiran esos XPath de la lista de
  selectores validados contra el snapshot.
- `tests/unit/adapters/test_vinted_publisher.py`: se adaptan los monkeypatches y
  se añade una prueba que fija que el publicador ya no selecciona color.
- `CONSTITUTION.md`, `README.md`, `docs/architecture.md` y `docs/checklist.md`
  actualizados con la nueva decisión.

## Validación

- `ruff check`, `ruff format --check`, `mypy src tests` y `pytest` en verde:
  210 tests, 97 % de cobertura sobre la lógica pura medida.
- Sin cambios en `sessions/`, sin `--publish` y sin prueba E2E contra Vinted.
