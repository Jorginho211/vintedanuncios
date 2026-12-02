# Plan 033 — Clic nativo centrado en los desplegables

**Estado:** completado (validado el 2026-12-02 con CuentaA en `--check-submit`).

**Objetivo:** evitar `ElementClickInterceptedException` al abrir la categoría
cuando la cabecera fija de Vinted tapa el botón.

## Diagnóstico

- El error apareció en «Pantalones Anchos»:
  `Element <button id="category"> is not clickable ... because another element
  <input id="search_text"> obscures it`.
- El botón estaba en la parte superior de la ventana, bajo la barra de búsqueda
  fija. Selenium intentaba pulsar su centro y el clic lo recibía la cabecera.
- No se puede sustituir por clic JavaScript: Radix necesita eventos de puntero
  nativos para abrir el desplegable.

## Cambios

- `click_css_native` centra el control con
  `scrollIntoView({block: 'center', inline: 'nearest'})` antes de pulsarlo.
- Si aun así el clic queda interceptado, activa el botón con `Enter`, que es el
  comportamiento de teclado esperado por Radix.
- Test unitario para el caso `ElementClickInterceptedException` y para el
  desplazamiento previo.
- `CONSTITUTION.md` y `docs/architecture.md` actualizados.

## Validación

- Anuncio temporal de «Pantalones Anchos» restaurado desde la copia de
  seguridad externa y probado con `--check-submit`: categoría «Pantalones
  anchos», marca «Levi's», talla «W33 | ES 42», color «Azul claro» y estado
  «Muy bueno»; «Subir» habilitado y no pulsado.
- La carpeta temporal se eliminó después de la prueba.
- `ruff check`, `ruff format --check`, `mypy src tests` y `pytest` en verde.
