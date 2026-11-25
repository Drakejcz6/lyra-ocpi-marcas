"""Settings de pytest contra PostgreSQL REAL (hallazgo 3 y coordinación hallazgo 4).

Objetivo: ejecutar las pruebas `@pytest.mark.postgres_only` (triggers
append-only de auditoría y futuras pruebas vendor-específicas) sobre la misma
versión de PostgreSQL que producción (16).

Uso:

    # con PostgreSQL de la intranet o docker-compose:
    docker compose up -d db
    TEST_DATABASE_URL=postgres://ocpi:ocpi@localhost:5432/ocpi \
      pytest --ds=config.settings.pgtest -q -m postgres_only

    # con PostgreSQL embebido (pgserver, sin servicios):
    python scripts/pgtest_server.py   # imprime la URI; exportarla como TEST_DATABASE_URL

Nota: pytest-django crea/borra `test_<nombre>` en cada ejecución; el usuario
de la URI necesita permisos CREATEDB (el rol `ocpi` de docker-compose es
superusuario; en la intranet usar un rol de CI equivalente).

Las pruebas `postgres_only` que validan los triggers son las de
`apps/audit/tests/test_audit_append_only.py`. Los tests de manipulación de
`test_audit_chain.py` (`.update()` directo) siguen siendo válidos SOLO en la
suite SQLite: en PostgreSQL el trigger los bloquea correctamente (comportamiento
esperado; la portabilidad completa de la suite se coordina en el hallazgo 4).
"""

import os

import environ

from .test import *  # noqa: F403

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")
if not _TEST_DB_URL:
    raise RuntimeError(
        "config.settings.pgtest requiere la variable TEST_DATABASE_URL "
        "(postgres://usuario:password@host:puerto/dbname)."
    )

env = environ.Env()
DATABASES = {"default": env.db("TEST_DATABASE_URL")}
