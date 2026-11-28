# Plan 027 — Listado automático de notificaciones de favoritos

**Estado:** completado. La fase de inspección sigue vigente; el envío de la
oferta y del mensaje se implementa en el plan 028.

**Objetivo:** volver a ejecutar automáticamente la revisión de favoritos cada 30-60
minutos, pero solo para **inspeccionar/listar** notificaciones de artículos añadidos
a favoritos. No se envía ningún mensaje en esta fase.

## Decisiones acordadas

1. `vinted reply` inspecciona notificaciones; el envío se añadió después en el
   plan 028, sin cambiar la detección ni el orden del barrido.
2. Intervalo aleatorio real: tras cada ejecución se calcula el siguiente disparo con
   `random.randint(30, 60)` minutos. No se usa cron.
3. `REPLY_CRON` se elimina; el intervalo queda documentado como 30-60 min aleatorio.
4. `Data/reply_added_favorites.txt` no era obligatoria en esta fase; el plan 028
   la exige solo en modos reales.
5. Se inspeccionan cuentas desde `Data/<Cuenta>/`, usando el perfil
   `sessions/<Cuenta>/` igual que el resto de comandos.
6. Lock global cross-process para Selenium: ningún job/comando debe pisar sesiones
   activas.
7. Alcance de listado: máximo 40 wrappers
   `data-testid="inbox-notification-intersection-wrapper"` cuyo contenido contenga
   `a sus favoritos`.
8. Flujo por notificación: abrir secuencialmente en pestaña nueva; si la conversación
   ya está respondida (`data-testid="offer-current-price-label"`), no hacer ninguna
   acción. La decisión vigente (plan 030) exige dos respondidas consecutivas para
   detener el barrido.

## No objetivos de esta fase

- No enviar mensajes ni tocar inputs/botones de conversación (ampliado en el
  plan 028).
- No automatizar E2E contra Vinted.
- No modificar `sessions/`.
- No ejecutar `--publish`.

## Cambios previstos

### Fase 1 — Contrato y lock
- Nuevo resultado `FavoriteScanResult`/modelos de notificación en `shared/models.py`.
- Puerto de inspección en `shared/ports.py`; `reply(template)` queda fuera de esta fase.
- `shared/selenium_lock.py`: lock de fichero con `fcntl.flock` en `profiles_dir`.

### Fase 2 — Runtime, handler y adapter
- `run_reply` recorre cuentas de `Data/<Cuenta>`, sin plantilla.
- `reply_favorites` pasa a scan; dry-run simula sin navegador.
- `vinted_replier.py` navega a `/member/notifications`, hace scroll hasta 40
  favoritos, abre pestañas secuencialmente, detecta marcador de respondida y
  para tras dos consecutivas (decisión vigente del plan 030).
- `runtime.py` y `DriverPort`/helpers mínimos para pestañas/handles, encapsulados.

### Fase 3 — Scheduler y CLI
- `scheduler.py` registra `publicacion_diaria` y `respuesta_favoritos` con
  `max_instances=1`, `coalesce=True` y lock compartido de Selenium.
- `respuesta_favoritos` se reprograma con delay aleatorio real 30-60 min.
- CLI/help actualizados: `reply` inspecciona; `--schedule` arranca ambos jobs.

### Fase 4 — Tests y docs
- Tests unitarios de lock, scheduler, settings, run_reply, handler, CLI.
- Actualizar `CONSTITUTION.md`, `README.md`, `.env.example`, `docs/*`, planes afectados.
- Verificación: `ruff check .`, `ruff format .`, `mypy src tests`, `pytest`.

## Criterios de aceptación

- `vinted reply --dry-run` recorre cuentas sin exigir plantilla ni abrir navegador.
- El modo real navega a `/member/notifications`, recoge máximo 40 favoritos y
  abre pestañas secuencialmente; para tras dos respondidas consecutivas
  (decisión vigente del plan 030). En esta fase no enviaba mensajes; el plan 028
  añade la oferta y el mensaje.
- El scheduler registra publicación y reply; el próximo reply se programa 30-60 min
  después de cada ejecución.
- Dos comandos/jobs no pisan Selenium gracias al lock global.
- `ruff`, `mypy` y `pytest` en verde.

## Resultado

- Inspección, lock, scheduler aleatorio y CLI verificados con tests unitarios y
  comprobaciones en `--dry-run`. El envío de respuestas continúa en el plan 028.