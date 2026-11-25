"""Settings de pruebas (pytest): PostgreSQL 16 REAL por defecto, SQLite opcional.

DECISIÓN DEL HALLAZGO 4 (informe completo: docs/APPS_AUDIT_DB_COMPAT.md): los
tests deben validar el MISMO comportamiento que producción. La suite corre POR
DEFECTO sobre PostgreSQL real para que ningún test pase gracias a un
comportamiento que prod no replica (triggers append-only de auditoría,
`select_for_update`, CHECK constraints y collation reales).

El vendor se resuelve en `config/__init__.py` (inyecta TEST_DATABASE_URL
ANTES de este módulo; ahí está documentado por qué):

- TEST_DATABASE_URL definida -> PostgreSQL real: CI (service container
  postgres:16) o intranet OCPI. El rol necesita CREATEDB (pytest-django crea
  `test_<nombre>` en cada corrida).
- Resto                      -> PostgreSQL embebida via pgserver: `pytest` a
  secas funciona sin docker ni servicios (pgdata: /tmp/ocpi-pgtest).
- OCPI_TEST_SQLITE=1         -> SQLite en memoria: carril rápido EXPLÍCITO.
  Limitaciones declaradas (aceptables porque la suite PG es la autoridad):
  los triggers append-only no aplican (los tests `@pytest.mark.postgres_only`
  se saltan vía hook en conftest.py), `select_for_update()` es no-op y la
  collation de LIKE/ORDER BY difiere de PostgreSQL.
"""

import os

import environ

from .base import *  # noqa: F403

DEBUG = False

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
if _TEST_DB_URL:
    DATABASES = {"default": environ.Env().db_url("TEST_DATABASE_URL")}
else:
    # Carril SQLite explícito (OCPI_TEST_SQLITE=1) o introspección estática
    # (mypy/django-stubs, que cargan settings sin pytest ni BD real).
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"

AI_STUB_LATENCY = 0.0

# Contraseñas rápidas y sin throttling en pruebas.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# TODOS los scopes declarados en base.py deben aparecer aquí: ScopedRateThrottle lanza
# ImproperlyConfigured si el scope de la vista falta en DEFAULT_THROTTLE_RATES.
# Los tests específicos de throttling fijan sus límites con override_settings.
REST_FRAMEWORK = {**REST_FRAMEWORK}  # noqa: F405
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "anon": "10000/min",
    "user": "10000/min",
    "login": "10000/min",
    "refresh": "10000/min",
    "batch": "10000/min",
    "retrain": "10000/min",
    "rollback": "10000/min",
    "jobs": "10000/min",
}

PII_ENCRYPTION_KEY = PII_ENCRYPTION_KEY or (  # noqa: F405
    "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="  # 32 bytes (bytes(range(32)))
)

# Hallazgo 5 — keyring multi-versión: en pruebas el keyring lo fijan los tests
# (fixture `v1_keyring` / override_settings); estos defaults dejan el estado
# "v1 con la clave histórica" para la suite general.
PII_ENCRYPTION_KEY_CURRENT = ""  # noqa: F405  (vacío => crypto usa PII_ENCRYPTION_KEY)
PII_ENCRYPTION_KEY_PREVIOUS = ""  # noqa: F405
PII_KEY_VERSION_CURRENT = 1  # noqa: F405

MEDIA_ROOT = BASE_DIR / "media_test"  # noqa: F405
