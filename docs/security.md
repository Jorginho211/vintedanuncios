# Seguridad

- Selenium y VNC publicados **solo en `127.0.0.1`** (sin contraseña en VNC,
  decisión del propietario; el riesgo queda aceptado y documentado).
- En Docker, la app alcanza el grid por la red interna (`http://selenium:4444`);
  no se publican puertos adicionales. `Data/` se monta lectura/escritura en la
  app y en Selenium (plan 035: la herramienta manual guarda su grabación compartida
  en `Data/recordings/recording.json`, excluida del escaneo de cuentas y anuncios
  e ignorada por Git).
- La reproducción previa a la publicación (plan 036) se solicita por HTTP interno
  en la red de Compose (`http://selenium:8765`, sin puerto publicado al host).
  `vinted` mantiene el lock único de Selenium; el agente no lo re-adquiere.
  `REPLAY_TOKEN` (opcional) protege el endpoint. No se monta el socket de Docker.
- `.dockerignore` evita que `.env`, `Data/`, `sessions/` y `logs/` entren en el
  contexto de build de la imagen.
- El scheduler del contenedor corre con `--publish --schedule` por decisión
  explícita del propietario (plan 024); cualquier otra ejecución sigue en
  simulación salvo que se pase `--publish`.
- `Data/` contiene los anuncios, fotos y archivos de configuración del propietario:
  contenido ignorado por Git; solo se versionan `Data/.gitkeep` y los tres
  archivos `*.example` sin datos personales.
- `sessions/` contiene los perfiles de Firefox: contenido ignorado por Git,
  únicamente `sessions/.gitkeep` versionado.
- Variables sensibles y rutas en `.env` (plantilla en `.env.example`), nunca en código.
- Escaneo de secretos con `detect-secrets` en pre-commit.
- Logs con identificadores y fechas; se prohíbe registrar mensajes de compradores.
- Pausas configurables entre anuncios y cuentas para evitar saturación.
- Sin mecanismos de evasión de controles anti-bot. Las condiciones de servicio
  de Vinted fueron revisadas y el riesgo aceptado por el propietario. La
  grabación/reproducción de entradas X11 (plan 035) es manual; su reproducción
  puede ejecutarse como paso previo a publish real por cuenta (plan 036, decisión
  explícita), mediante agente HTTP interno en `selenium` (sin puerto al host, sin
  socket de Docker). No resuelve CAPTCHAs automáticamente ni registra valores de
  teclas en logs.
- `Data/recordings/` puede contener los movimientos y clics usados para resolver
  un captcha a mano; es un fichero local del propietario, no se versiona y no se
  envía a ningún servicio.
- Revisión manual de dependencias con `pip-audit` antes de actualizar versiones.
- No se validan nombres de carpeta (decisión del propietario); la mitigación es
  el modo `--dry-run` y mensajes de error claros.
