#!/bin/sh
# Entrypoint del contenedor OCPI: migraciones + estáticos + proceso solicitado.
set -e

# ---- Hardening: permisos del .env en producción (revisión senior) ----------
# El .env concentra SECRET_KEY, PII_ENCRYPTION_KEY y AI_ENGINE_CLASS (una ruta
# manipulada ahí es un vector RCE: ver README §11.1). Debe ser 600 y legible
# solo por el proceso (docs/DEPLOYMENT.md §4.5). Nota: en compose el .env NO
# viaja dentro de la imagen (.dockerignore lo excluye; env_file inyecta las
# variables): esta verificación cubre despliegues bare-metal/virtualenv y
# repos montados por bind, donde el archivo sí existe junto al código.
if [ -f .env ]; then
  # DEBUG puede no estar exportado en bare-metal (Django lee .env directo):
  # se extrae del propio archivo para no ceder ante un silencio operativo.
  if [ -z "$DEBUG" ]; then
    DEBUG=$(grep -E '^DEBUG=' .env | tail -n1 | cut -d= -f2 | tr -d ' "' || true)
  fi
  if [ "$DEBUG" = "false" ]; then
    ENV_PERMS=$(stat -c "%a" .env 2>/dev/null || true)
    if [ -n "$ENV_PERMS" ] && [ "$ENV_PERMS" != "600" ]; then
      echo "[ocpi][WARNING] Permisos inseguros en .env ($ENV_PERMS != 600): " \
           "SECRET_KEY / PII_ENCRYPTION_KEY / AI_ENGINE_CLASS pueden ser leídos " \
           "por cualquier usuario del host. Corregir con: chmod 600 .env && " \
           "chown root:root .env (lectura solo por el proceso de la app; " \
           "checklist completo en docs/DEPLOYMENT.md §4.5)." >&2
    fi
  fi
fi

echo "[ocpi] Aplicando migraciones..."
python manage.py migrate --noinput

echo "[ocpi] Recopilando estáticos..."
python manage.py collectstatic --noinput || echo "[ocpi] collectstatic omitido"

exec "$@"
