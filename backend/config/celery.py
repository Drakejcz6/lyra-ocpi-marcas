"""Configuración de Celery para las tareas asíncronas del sistema OCPI.

Tareas del dominio: análisis de IA, borrador de dictamen, exportación PDF,
procesamiento de lotes, re-entrenamiento y verificación de feedback pendiente.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("ocpi")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
