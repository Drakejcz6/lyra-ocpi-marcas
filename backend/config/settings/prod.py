"""Settings de producción para la intranet OCPI (TLS 1.3 asumido en el edge).

Requiere: SECRET_KEY, DATABASE_URL, PII_ENCRYPTION_KEY y ALLOWED_HOSTS por
variables de entorno. RNF05-RNF07: cabeceras HSTS, cookies seguras y
redirección HTTPS activadas por defecto.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

SECRET_KEY = env("SECRET_KEY")  # noqa: F405 - obligatoria en prod
if not SECRET_KEY or SECRET_KEY.startswith("insecure"):
    raise ImproperlyConfigured("SECRET_KEY segura es obligatoria en producción.")

PII_ENCRYPTION_KEY = env("PII_ENCRYPTION_KEY")  # noqa: F405 - obligatoria en prod
if not PII_ENCRYPTION_KEY:  # noqa: F405
    raise ImproperlyConfigured("PII_ENCRYPTION_KEY es obligatoria en producción.")

_allowed = env.list("ALLOWED_HOSTS", default=[])  # noqa: F405
if not _allowed:
    raise ImproperlyConfigured("ALLOWED_HOSTS es obligatorio en producción.")
ALLOWED_HOSTS = _allowed  # noqa: F405

# HTTPS/TLS 1.3 en el edge (nginx/traefik); Django refuerza las cabeceras.
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

CORS_ALLOW_ALL_ORIGINS = False

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="localhost")  # noqa: F405
EMAIL_PORT = env.int("EMAIL_PORT", default=25)  # noqa: F405
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="ocpi@ocpi.cu")  # noqa: F405
