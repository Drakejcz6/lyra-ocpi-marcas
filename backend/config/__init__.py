"""Paquete de configuración del proyecto OCPI.

Dos responsabilidades:

1. Importa la aplicación Celery para que los decoradores @shared_task la
   detecten automáticamente (patrón oficial de Django + Celery).

2. Resuelve el VENDOR de la base de datos de pruebas (hallazgo 4) ANTES de
   que se cargue `config.settings.test`. Por la semántica de import de
   paquetes de Python, este módulo se ejecuta siempre inmediatamente antes
   que cualquier submódulo `config.settings.*`, así que aquí es el único
   punto fiable para inyectar la variable de entorno que `test.py` consume
   en su carga (un hook en conftest.py sería DEMASIADO TARDÍO: pytest-django
   ya ejecutó django.setup() cuando el body de conftest.py corre). Decisión
   completa y evidencia: docs/APPS_AUDIT_DB_COMPAT.md y README §5.

   - `OCPI_TEST_SQLITE=1`        -> carril SQLite rápido: limpia
     TEST_DATABASE_URL (siempre gana sobre cualquier URL preexistente).
   - `TEST_DATABASE_URL` definida -> PostgreSQL externa (service container
     de CI, intranet OCPI): no se toca nada.
   - Resto (pytest a secas)      -> PostgreSQL 16 embebida via pgserver: se
     arranca/reutiliza un servidor local (pgdata en /tmp/ocpi-pgtest) y se
     inyecta su URI como TEST_DATABASE_URL. Así, `pytest` sin docker ni
     servicios corre sobre la MISMA base de datos que producción.

   Fuera de pytest (manage.py, celery, wsgi, mypy/django-stubs) NO hay
   efecto colateral: la detección usa `"pytest" in sys.modules` — el
   proceso que ejecuta la suite siempre tiene pytest importado antes de
   llamar django.setup(); mypy, manage.py y celery no.
"""

import os
import sys


def _resolve_test_database_vendor() -> None:
    """Inyecta TEST_DATABASE_URL según la decisión del hallazgo 4.

    Solo actúa bajo pytest (ver docstring del paquete). Con OCPI_TEST_SQLITE=1
    fuerza el carril SQLite; con TEST_DATABASE_URL ya definida respeta la
    PostgreSQL externa; en cualquier otro caso arranca/reutiliza la
    PostgreSQL embebida de pgserver.
    """
    if "pytest" not in sys.modules:
        return  # manage.py, celery, wsgi, mypy: sin efecto colateral
    if os.environ.get("OCPI_TEST_SQLITE", "").strip().lower() in {"1", "true"}:
        os.environ.pop("TEST_DATABASE_URL", None)  # carril SQLite rápido
        return
    if os.environ.get("TEST_DATABASE_URL", "").strip():
        return  # PostgreSQL externa ya provista (CI / intranet)
    try:
        import pgserver  # dev-dependency: pyproject [dev] / requirements-dev.txt
    except ImportError as exc:  # pragma: no cover - entorno sin dev-deps
        raise RuntimeError(
            "La suite corre por defecto sobre PostgreSQL 16 embebida "
            "(pgserver, hallazgo 4). Instala las dependencias de desarrollo "
            "(uv sync --extra dev) o elige otro carril: TEST_DATABASE_URL="
            "postgres://usuario:password@host:5432/db (PostgreSQL externa) "
            "u OCPI_TEST_SQLITE=1 (SQLite en memoria). Decisión completa: "
            "docs/APPS_AUDIT_DB_COMPAT.md."
        ) from exc
    os.environ["TEST_DATABASE_URL"] = pgserver.get_server("/tmp/ocpi-pgtest").get_uri()


_resolve_test_database_vendor()

from .celery import app as celery_app  # noqa: E402  (tras el vendor de pruebas)

__all__ = ("celery_app",)
