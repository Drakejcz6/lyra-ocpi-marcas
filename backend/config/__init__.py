"""Paquete de configuración del proyecto OCPI.

Importa la aplicación Celery para que los decoradores @shared_task la
detecten automáticamente (patrón oficial de Django + Celery).
"""

from .celery import app as celery_app

__all__ = ("celery_app",)
