# Plan 030 — Parada del reply tras dos respondidas consecutivas

**Estado:** completado.

**Objetivo:** evitar que una conversación respondida de forma manual (por mensaje
del comprador o por respuesta y oferta hechas a mano) corte el barrido de
favoritos y deje pendientes sin responder. El barrido solo se detiene cuando dos
notificaciones consecutivas ya están respondidas.

## Problema observado

`VintedFavoriteReplier.scan_favorites()` detenía el barrido en la **primera**
conversación respondida (`offer-current-price-label` o mensajes existentes). Una
respuesta manual suelta no implica que el resto de notificaciones estén
contestadas, por lo que las siguientes quedaban sin oferta ni mensaje.

## Decisiones acordadas con el propietario

1. Se detiene el barrido de esa cuenta solo tras **dos respondidas consecutivas**.
2. Una pendiente entre respondidas se procesa con normalidad (oferta y mensaje)
   y reinicia el conteo de consecutivas.
3. Los errores de inspección o acción (modal ausente, timeout, precio ilegible,
   fallo al enviar) reinician el conteo; los errores al cerrar la pestaña solo se
   registran, porque no cambian el estado de la conversación.
4. `stopped_reason` conserva el valor `replied_found`; cambian los mensajes de
   log para reflejar el criterio de dos consecutivas.
5. El tope sigue siendo de 40 favoritos por cuenta. El listado hace scroll más
   despacio: 20 intentos (antes 12), saltos de 180-320 px (antes 260-520),
   pausas de 1,5-3,0 s y 2,0-4,0 s (antes 0,8-1,8 y 1,2-2,6) y 3 intentos sin
   novedades para cortar (antes 2). Todo como constantes del adapter, sin
   variables de entorno nuevas.
6. Sin `--publish`, sin pruebas E2E contra Vinted y sin modificar `sessions/`.

## Cambios por fase

### Fase 1 — Adapter
- `vinted_replier.py`: constantes `REPLIED_STREAK_TO_STOP`, `SCROLL_MIN_PX`,
  `SCROLL_MAX_PX` y `STAGNANT_LIMIT`; contador `consecutive_replied` en
  `scan_favorites()`, con reinicio en pendientes y errores de inspección/acción.
- `_collect_favorites()` usa los nuevos saltos, pausas y umbral de estancamiento.

### Fase 2 — Tests
- `tests/unit/adapters/test_vinted_replier.py`: estados por notificación en el
  driver falso; casos de una respondida suelta, dos consecutivas, patrón
  `R-P-R-P-R-R`, error de modal, precio ilegible y error al cerrar pestaña;
  verificación del nuevo umbral de scroll.

### Fase 3 — Documentación
- `CONSTITUTION.md`, `README.md`, `docs/architecture.md` y `docs/checklist.md`:
  criterio vigente de parada y scroll más lento.
- Planes 027, 028 y 029: actualizar las referencias a la primera respondida.

## Criterios de aceptación

- Una respondida seguida de una pendiente: se responde la pendiente y se sigue
  recorriendo la lista.
- Dos respondidas seguidas: se detiene y no se abre la siguiente notificación.
- Un error entre respondidas reinicia el conteo; un error al cerrar la pestaña no.
- Se recogen como máximo 40 favoritos, con 20 intentos de scroll como máximo.
- `ruff check .`, `ruff format --check .`, `mypy src tests` y `pytest` en verde.

## Resultado

- Implementado en `vinted_replier.py` y verificado con tests unitarios del
  adapter. El resto de la suite (run_sweep, CLI, scheduler) queda en verde sin
  cambios: `stopped_reason` mantiene su valor y el contrato de modelos no cambia.
- `ruff check .`, `ruff format --check .`, `mypy src tests` y `pytest` en verde.
- Sin `--publish`, sin E2E contra Vinted y sin cambios en `sessions/`.
