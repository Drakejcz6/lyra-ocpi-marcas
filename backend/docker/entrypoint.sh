#!/bin/sh
# Entrypoint del contenedor OCPI: migraciones + estáticos + proceso solicitado.
set -e

echo "[ocpi] Aplicando migraciones..."
python manage.py migrate --noinput

echo "[ocpi] Recopilando estáticos..."
python manage.py collectstatic --noinput || echo "[ocpi] collectstatic omitido"

exec "$@"
