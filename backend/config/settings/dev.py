"""Settings de desarrollo: debug activo, CORS abierto y Celery inline.

Sin Redis configurado, las tareas Celery se ejecutan en modo EAGER dentro del
mismo proceso, por lo que el sistema funciona completo con `runserver` solo.
"""

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_ALL_ORIGINS = True  # solo desarrollo; en prod rige CORS_ALLOWED_ORIGINS

# Desarrollo sin worker: tareas Celery inline y sin latencia del stub de IA.
if not REDIS_URL:  # noqa: F405
    CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=True)  # noqa: F405

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
