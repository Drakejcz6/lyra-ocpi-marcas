#!/usr/bin/env python
"""Utilidad de administración de Django del backend OCPI."""
import os
import sys


def main() -> None:
    """Punto de entrada estándar de manage.py."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "No se pudo importar Django. ¿Está activado el entorno virtual "
            "y instaladas las dependencias (uv sync / pip install -r requirements-dev.txt)?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
