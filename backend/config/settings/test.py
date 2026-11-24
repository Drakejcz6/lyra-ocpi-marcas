"""Settings de pruebas (pytest): SQLite en memoria, Celery eager, throttling alto."""

from .base import *  # noqa: F403

DEBUG = False

# SQLite en memoria: velocidad y sin dependencia de PostgreSQL en CI.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"

AI_STUB_LATENCY = 0.0

# Contraseñas rápidas y sin throttling en pruebas.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {**REST_FRAMEWORK}  # noqa: F405
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "anon": "10000/min",
    "user": "10000/min",
    "login": "10000/min",
    "refresh": "10000/min",
}

PII_ENCRYPTION_KEY = PII_ENCRYPTION_KEY or (  # noqa: F405
    "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="  # 32 bytes (bytes(range(32)))
)

MEDIA_ROOT = BASE_DIR / "media_test"  # noqa: F405
