# Checklist manual de verificación

Antes de dar por bueno un cambio:

1. `poetry run ruff check .`
2. `poetry run mypy src tests`
3. `poetry run pytest`
   - No se commitea si falla alguno de los tres: primero se corrige el código o
     se adaptan el test y la documentación a la decisión vigente. La suite queda
     siempre en verde.
4. Comprobar que `config.json` y `description.txt` existen en `Data/` (copiados
   de los `*.example`). Renombrar `config.json` temporalmente y verificar que
   `vinted --dry-run` termina con código 1 y un error que indica qué copiar.
   Para probar `reply` en modos reales, comprobar además
   `reply_added_favorites.txt` (pasos 9 y 12).
5. `docker compose up -d` y comprobar que Selenium responde en `http://127.0.0.1:4444`.
6. `poetry run vinted --dry-run`
   - Revisar que se listan las cuentas y categorías esperadas.
   - Revisar que los títulos salen de la categoría correcta (incluida la variante `levis`).
   - Revisar que la descripción contiene el texto de `description.txt`, con
     `{{TALLA}}` sustituido por la talla calculada (`W31 | ES42` o, por
     ejemplo, `XS`), y que un ancho fuera de tabla se recorta a la talla
     extrema en lugar de aparecer en `errors`.
   - Confirmar que no se ha borrado ninguna carpeta ni publicado nada.
7. Si el cambio afecta a Selenium o a los perfiles:
   - `poetry run vinted check-session CuentaA` con `docker compose up -d`.
   - Ver en `http://127.0.0.1:7900` que cargue `https://www.vinted.es` y que
     la sesión sigue iniciada; pulsar Enter y confirmar que el driver se cierra.
   - Repetir `check-session` con la misma cuenta y confirmar que sigue iniciada:
     el perfil se usa in situ, no se copia a `/tmp/rust_mozprofile...`.
   - Si se hizo login en VNC, comprobar que `cookies.sqlite` de `sessions/<Cuenta>/`
     cambia de fecha tras pulsar Enter.
   - Comprobar que un nombre de sesión inexistente termina con código 1.
8. Si el cambio afecta a publicación:
   - Probar con **una** cuenta y **un** anuncio cuyas fotos sean JPEG/PNG/GIF.
     Con `.HEIC`, Vinted muestra un error crítico y el anuncio no se publica.
   - Verificar que la foto con la caption en el nombre aparece primero en el
     formulario y que las demás mantienen el orden por nombre.
   - Hacer una copia de `Data/` antes de `--simulate-send`: borra las carpetas de
     los anuncios, pero conserva las de cuenta y categoría.
   - `poetry run vinted --simulate-send`: ver en `http://127.0.0.1:7900` que se
     rellenan todas las secciones, incluido el campo «Talla» con la primera
     opción de Vinted que contenga la talla calculada; confirmar en los logs que **no** se pulsó
     «Subir», que se volvió atrás descartando cambios y que solo desaparecieron
     las carpetas hojas de los anuncios.
   - Con un anuncio sin marca, ver que el desplegable «Marca» se desplaza por la
     lista completa y termina con `Vintage Dressing` en el campo, sin usar el
     buscador; si Vinted no ofrece esa opción, la simulación falla en el paso
     «marca» sin publicar.
   - Con `Data/` de prueba, `poetry run vinted publish --check-submit`: ver en
     los logs el estado de título, descripción, precio, categoría, marca, talla,
     color (deducido por Vinted), estado y del botón «Subir» antes del clic;
     confirmar que los desplegables se abren con clic nativo, que el color no se
     selecciona manualmente y que no se publica ni se borra
     ninguna carpeta. Si el botón está deshabilitado, el mensaje lo indica.
   - Comprobar que `--dry-run`, `--simulate-send`, `--check-submit` y
     `--publish` son exclusivos: combinar dos de ellos termina con código 1.
   - Usar `--publish` solo después de revisar los pasos 6 y 8.
   - Confirmar que la carpeta se borra solo tras el mensaje de éxito de Vinted;
     si el resultado es ambiguo, no se borra y no hay reintentos.
   - Si falla la talla, el mensaje debe incluir las etiquetas reales de las
     opciones del desplegable; si falla «Subir», debe distinguir «no se pudo
     pulsar» de «pulsado pero Vinted no navegó» (plan 026).
9. Si el cambio afecta al reply de favoritos (`vinted reply`):
   - Con `--dry-run`, verificar que recorre cuentas desde `Data/<Cuenta>/` sin
     abrir navegador ni exigir plantilla.
   - Con un modo real y Selenium levantado, confirmar que navega a
     `/member/notifications` y recoge máximo 40 wrappers
     `inbox-notification-intersection-wrapper` cuyo contenido contenga
     “a sus favoritos”.
   - Confirmar que abre cada notificación en pestaña secuencial, vuelve a la
     principal y cierra la pestaña secundaria.
   - En una conversación pendiente, ver en VNC que aparece la modal: el
     placeholder `XX,XX €` se convierte en `XX,XX` con 2 € menos (por ejemplo
     `24,95 €` → `22,95`), se pulsa `offer-submit-button` y el texto de
     `reply_added_favorites.txt` llega a `composer--input` y se envía con Enter.
   - Confirmar que el listado avanza con scroll en pasos de 180-320 px, con
     pausas de 1,5-3,0 s y 2,0-4,0 s, y que deja de bajar tras 3 intentos sin
     notificaciones nuevas (20 intentos como máximo).
   - Confirmar que al detectar `offer-current-price-label` o mensajes ya
     existentes (`conversation-message`) no se actúa. Una respondida suelta no
     detiene el barrido: se comprueba la siguiente y, si está pendiente, se le
     ofrece y se le envía la plantilla.
   - Confirmar que el barrido se detiene solo al encontrar dos respondidas
     consecutivas, sin abrir la notificación siguiente.
   - Confirmar que un timeout, un precio ilegible o ≤ 2 € se registra con error
     en el log, reinicia el conteo de respondidas y continúa con la siguiente.
   - Confirmar que sin `--publish` no se rellena ningún input ni se pulsa
     ningún botón de la modal o del composer.
   - Comprobar que los logs no contienen texto de compradores.
10. Comprobar los comandos separados en simulación:
    - `poetry run vinted publish --dry-run`: publica anuncios, no inspecciona favoritos.
    - `poetry run vinted reply --dry-run`: recorre cuentas y simula el reply, sin
      plantilla, sin navegador, sin escaneo de anuncios y sin escribir en Vinted.
    - `poetry run vinted sweep --dry-run`: publica como `vinted --dry-run`, sin
      inspeccionar favoritos.
    - `poetry run vinted --schedule`: comprobar en logs que se registran
      `publicacion_diaria` y `respuesta_favoritos`, y que el próximo reply cae a
      30-60 minutos fuera de la franja 01:00-08:00 de `TIMEZONE`.
    - Sin lanzar el scheduler de madrugada: los tests de `scheduler` comprueban
      que un disparo calculado dentro de esa franja se difiere a las 08:00 más
      0-30 minutos aleatorios.
11. Renombrar temporalmente `Data/config.json`: `vinted reply --dry-run` debe seguir
    terminando con código 0, mientras `vinted publish --dry-run` termina con código 1.
12. Con `Data/` sin carpetas de cuenta, `vinted reply --dry-run` avisa y termina con
    código 0. Con cuentas pero sin plantilla, `reply --dry-run` sigue terminando
    con código 0, mientras `reply --publish` termina con código 1 y un error que
    indica qué archivo copiar.
13. Revisar que `vinted --help` muestra `publish`, `reply`, `sweep`,
    `--simulate-send` y `--schedule`; que la ayuda de `reply` indica que solo
    `--publish` escribe, y que `.env.example` documenta el intervalo aleatorio
    30-60 min sin `REPLY_CRON` y la franja sin disparos 01:00-08:00.
14. `pip-audit` antes de actualizar dependencias.
