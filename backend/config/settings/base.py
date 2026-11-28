"""Settings base compartidos por todos los entornos del backend OCPI.

Seguridad, JWT, DRF, Celery, cache, IA desacoplada y cifrado de PII se
configuran aquí; cada entorno (dev/prod/test) solo sobrescribe lo necesario.
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

# BASE_DIR = carpeta backend/ (config/settings/base.py -> sube 3 niveles)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(str(BASE_DIR / ".env"))

# ------------------------------------------------------------------ Django --
SECRET_KEY = env("SECRET_KEY", default="insecure-dev-key-DO-NOT-USE-IN-PROD")
DEBUG = False
APP_VERSION = env("APP_VERSION", default="1.0.0")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
]

LOCAL_APPS = [
    "apps.common",
    "apps.accounts",
    "apps.audit",
    "apps.ai_engine",
    "apps.exams",
    "apps.trademarks",
    "apps.interference",
    "apps.niza",
    "apps.distinctiveness",
    "apps.documents",
    "apps.dictamen",
    "apps.decisions",
    "apps.feedback",
    "apps.admin_ops",
    "apps.model_registry",
    "apps.batch",
    "apps.glossary",
    "apps.dashboard",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # CorsMiddleware DEBE ir antes de CommonMiddleware para inyectar cabeceras
    # CORS también en respuestas generadas por CommonMiddleware (redirecciones,
    # 404/500 personalizados). Ver docs django-cors-headers §setup.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Guarda la petición en un ContextVar para auditoría (IP, user-agent).
    "apps.common.middleware.RequestContextMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "apps" / "dictamen" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL", default="postgres://ocpi:ocpi@localhost:5432/ocpi")}
if DATABASES["default"].get("ENGINE") == "django.db.backends.sqlite3":
    # Carril SQLite (contract testing local con workers concurrentes): WAL +
    # busy timeout eliminan el artefacto `database is locked`
    # (OperationalError -> 500) del modo journal por defecto. La suite
    # autoritativa corre sobre PostgreSQL real (hallazgo 4) y no lo necesita;
    # el carril SQLite de tests (test.py, :memory:) redefinen DATABASES.
    DATABASES["default"].setdefault("OPTIONS", {}).update(
        {"init_command": "PRAGMA journal_mode=WAL;", "timeout": 20}
    )
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ----------------------------------------------------------------------- i18n
LANGUAGE_CODE = "es"
TIME_ZONE = "America/Havana"
USE_I18N = True
USE_TZ = True
DATE_INPUT_FORMATS = ["%Y-%m-%d", "%d/%m/%Y"]

# ------------------------------------------------------------------- estáticos
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = env("MEDIA_ROOT", default=str(BASE_DIR / "media"))
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10 MB por archivo
# Máximo de negocio por archivo subido (validación de magic bytes + tamaño,
# apps/common/validators.py, hallazgo P2.3): FileField/BatchUploadSerializer
# lo aplican antes de persistir. FILE_UPLOAD_MAX_MEMORY_SIZE es el umbral de
# streaming de Django (mismo valor por defecto), no una validación de negocio.
UPLOAD_MAX_MB = env.int("UPLOAD_MAX_MB", default=10)

# Límites de operación de lotes (hallazgo P2.4): se validan en la frontera
# (BatchUploadSerializer + BatchUploadView vía `assert_batch_limits`,
# apps/batch/services.py) y se re-aplican en el worker como presupuesto de
# tiempo (soft/hard time limit de `process_batch`). BATCH_MAX_FILES solo puede
# ENDURECER el techo duro del contrato (10 archivos por lote: ListField
# max_length y MAX_FILES en apps/batch/models.py), nunca superarlo.
BATCH_MAX_FILES = env.int("BATCH_MAX_FILES", default=10)
BATCH_MAX_FILE_MB = env.int("BATCH_MAX_FILE_MB", default=10)
BATCH_MAX_TOTAL_MB = env.int("BATCH_MAX_TOTAL_MB", default=50)
BATCH_TASK_TIMEOUT_SECONDS = env.int("BATCH_TASK_TIMEOUT_SECONDS", default=600)
DATA_UPLOAD_MAX_NUMBER_FILES = BATCH_MAX_FILES

# ------------------------------------------------- retención de datos (P2.5) --
# Ciclo de vida: Feedback ya consumido por el entrenamiento que sale de su
# ventana se ANONIMIZA (justification -> "[purged]"), NUNCA se borra.
# AuditEvent es append-only: RETENTION_AUDIT_EVENT_DAYS es None por política
# (no existe ruta de borrado); si se configura un valor, comandos y tareas lo
# IGNORAN con advertencia. Los BatchJob terminales fuera de su ventana se
# eliminan (valor operacional efímero); los Exámenes creados por un lote son
# registros de negocio y nunca se tocan aquí.
RETENTION_FEEDBACK_DAYS = env.int("RETENTION_FEEDBACK_DAYS", default=1825)  # 5 años
RETENTION_BATCH_RESULTS_DAYS = env.int("RETENTION_BATCH_RESULTS_DAYS", default=90)
_retention_audit_days_raw = env.str("RETENTION_AUDIT_EVENT_DAYS", default="").strip()
RETENTION_AUDIT_EVENT_DAYS: int | None = (
    int(_retention_audit_days_raw) if _retention_audit_days_raw else None
)

# ---------------------------------------------------------------------- DRF --
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    # camelCase <-> snake_case automático: el contrato del frontend es camelCase.
    "DEFAULT_RENDERER_CLASSES": ("djangorestframework_camel_case.render.CamelCaseJSONRenderer",),
    # [opcional] En dev, si quieres navegar la API en el browser de DRF
    # (http://127.0.0.1:8000/api/v1/) sin curl, añade en dev.py:
    #     REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] += (
    #         "rest_framework.renderers.BrowsableAPIRenderer",
    #     )
    # No lo activamos aquí para que prod sirva solo JSON (superficie mínima).
    "DEFAULT_PARSER_CLASSES": (
        "djangorestframework_camel_case.parser.CamelCaseJSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ),
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    # AutoSchema que plasma el envelope de error global {code, message, details?}
    # en cada operación (400/401/403/404/429 -> componente ApiError): sin esto el
    # schema no describe el comportamiento real y schemathesis marcaría cada
    # respuesta de error como undocumented (ver apps/common/schema.py).
    "DEFAULT_SCHEMA_CLASS": "apps.common.schema.ContractAutoSchema",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    # Scopes de throttling con límites documentados (hallazgo P2.1, tabla con
    # justificación en README §16.1): los scopes login/refresh/batch/retrain/
    # rollback/jobs se aplican por vista con ScopedRateThrottle; anon/user son
    # los globales de DRF. `jobs` existe porque el frontend hace polling de
    # GET /jobs/{id} cada 2 s (30 req/min legítimas): sin scope propio el
    # polling agotaría la cuota global `user` (200/h) y rompería el flujo del
    # frontend ("polling cada 2s", apps/common/views.py JobStatusView).
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",
        "refresh": "10/min",
        "anon": "30/min",
        # [opcional] configurable por env para subir en dev sin tocar código
        # (p. ej. THROTTLE_USER_RATE=1000/hour en .env de desarrollo).
        # El default preserva el valor contractual del README §16.1.
        "user": env.str("THROTTLE_USER_RATE", default="200/hour"),
        "batch": "5/hour",
        "retrain": "2/hour",
        "rollback": "5/hour",
        "jobs": "300/min",
    },
    # Identificación del cliente tras proxy inverso: nginx añade la IP real
    # como ÚLTIMA entrada de X-Forwarded-For ($proxy_add_x_forwarded_for);
    # NUM_PROXIES=1 confía solo en esa última entrada (no es spoofable: nginx
    # la sobrescribe). Si gunicorn se expone DIRECTO sin proxy, fijar 0 (el
    # XFF del cliente sería spoofable y permitiría rotar identidad de throttle).
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),
    "JSON_UNDERSCOREIZE": {"no_underscore_before_number": True},
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "SIGNING_KEY": SECRET_KEY,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "OCPI - API de Examen Sustantivo de Marcas",
    "DESCRIPTION": (
        "API REST del sistema híbrido de IA para el examen sustantivo de marcas "
        "de la Oficina Cubana de la Propiedad Industrial (OCPI)."
    ),
    "VERSION": APP_VERSION,
    "OAS_VERSION": "3.1.0",  # OpenAPI 3.1 como fuente de verdad del contrato
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    # Nombres estables para enums repetidos (evita colisiones tipo StatusAc7Enum).
    "ENUM_NAME_OVERRIDES": {
        "ExamStatusEnum": "apps.exams.models.ExamStatus",
        "SignTypeEnum": "apps.exams.models.SignType",
        "ModelVersionStatusEnum": "apps.model_registry.models.VersionStatus",
        "BatchStateEnum": "apps.batch.models.BatchState",
        "BatchItemStateEnum": "apps.batch.models.BatchItemState",
        "RetrainStatusEnum": "apps.admin_ops.models.RetrainStatus",
        "RetrainTriggerEnum": "apps.admin_ops.models.RetrainTrigger",
        "HealthStatusEnum": "apps.common.services.HealthStatus",
        "DictamenRecommendationEnum": "apps.dictamen.models.Recommendation",
        "DictamenGeneratedByEnum": "apps.dictamen.models.GeneratedBy",
        "DecisionTypeEnum": "apps.decisions.models.DecisionType",
        "SimilarityTypeEnum": "apps.interference.models.SimilarityType",
        "InterferenceSourceEnum": "apps.interference.models.InterferenceSource",
    },
    # El contrato del frontend es camelCase (djangorestframework-camel-case):
    # sin este hook el schema declara propiedades snake_case (job_id) mientras
    # la API responde camelCase (jobId) — divergencia que schemathesis detecta.
    # postprocess_contract_links declara la hipermedia de recursos (id del
    # listado -> operaciones del recurso) para schemathesis --stateful=links.
    # Orden obligatorio: enums primero (nombra componentes), camelCase después.
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "apps.common.schema.postprocess_camel_case_properties",
        "apps.common.schema.postprocess_fix_unconstrained_oneof",
        "apps.common.schema.postprocess_contract_links",
    ],
}

# --------------------------------------------------------------------- CORS --
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:3000", "http://127.0.0.1:3000"]
)
# [opcional] Explícito para documentar la decisión de autenticación:
# el frontend usa JWT Bearer (header Authorization), NO cookies. Por eso
# CORS_ALLOW_CREDENTIALS=False es lo correcto y el default de corsheaders.
# Si en el futuro migras a cookies de sesión (poco probable con JWT), cambia
# este valor a True Y quita CORS_ALLOW_ALL_ORIGINS=True de dev.py.
CORS_ALLOW_CREDENTIALS = False

# -------------------------------------------------------------------- cache --
REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "ocpi",
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --------------------------------------------------------- idempotencia ----
# Claves Idempotency-Key para los POST críticos (apps/common/idempotency.py).
# TTL de 24 h: reintentos de red legítimos ocurren en segundos/minutos.
IDEMPOTENCY_ENABLED = env.bool("IDEMPOTENCY_ENABLED", default=True)
IDEMPOTENCY_TTL_SECONDS = env.int("IDEMPOTENCY_TTL_SECONDS", default=60 * 60 * 24)

# ------------------------------------------------------------------- Celery --
CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULE = {
    # Regla de negocio 3: re-entrenamiento automático cada 100 feedback nuevos.
    "check-pending-feedback": {
        "task": "apps.feedback.tasks.check_pending_feedback",
        "schedule": crontab(minute=0),
    },
    # Retención semanal (hallazgo P2.5), hora local America/Havana: domingo
    # 03:30 feedback (anonimización) y 03:45 resultados de lotes (borrado).
    "purge-feedback-retention": {
        "task": "apps.feedback.tasks.purge_feedback_retention",
        "schedule": crontab(day_of_week="sunday", hour=3, minute=30),
    },
    "purge-batch-results": {
        "task": "apps.batch.tasks.purge_batch_results",
        "schedule": crontab(day_of_week="sunday", hour=3, minute=45),
    },
}

# --------------------------------------------------------- IA desacoplada ----
# Motor de IA real: ruta a los pesos descargados
ML_MODEL_PATH = Path(env("ML_MODEL_PATH", default=str(BASE_DIR / "ml_models")))
ML_MODEL_VERSION = env("ML_MODEL_VERSION", default="v1.4.2")

# Tesseract (solo Windows o si está fuera del PATH)
TESSERACT_CMD = env("TESSERACT_CMD", default="")
AI_WARMUP_TESSERACT = env.bool("AI_WARMUP_TESSERACT", default=True)

# Clase que implementa apps.ai_engine.interfaces.AIEngine.
# Mitigación RCE (revisión senior): get_ai_engine() valida la ruta contra
# AI_ENGINE_ALLOWLIST ANTES de importarla (apps/ai_engine/registry.py).
AI_ENGINE_CLASS = env("AI_ENGINE_CLASS", default="apps.ai_engine.stub.StubAIEngine")
# Override de la allowlist SOLO para desarrollo/pruebas (coma-separada). Se
# honra únicamente con DEBUG=true; en producción (DEBUG=false hardcodeado en
# prod.py) se ignora con warning. Nunca usar como mecanismo de despliegue.
AI_ENGINE_ALLOWLIST_OVERRIDE = env.list("AI_ENGINE_ALLOWLIST_OVERRIDE", default=[])
AI_STUB_LATENCY = env.float("AI_STUB_LATENCY", default=0.15)

# Pesos del aprendizaje activo (hallazgo P2.8): el feedback NEGATIVO
# (CORRECT/REJECT del examinador) pesa más que el positivo (ACCEPT) en la
# construcción del dataset de fine-tuning. Antes estaban 3x/1x HARDCODEADOS
# en StubAIEngine.sampling_weight: ahora son configurables por entorno y la
# convención contractual es que TODO motor (Stub y Real, docs/
# REAL_AI_ENGINE.md) los lea de AQUÍ para que el balance del dataset no
# dependa de la implementación elegida vía AI_ENGINE_CLASS.
AI_FEEDBACK_NEGATIVE_WEIGHT = env.float("AI_FEEDBACK_NEGATIVE_WEIGHT", default=3.0)
AI_FEEDBACK_POSITIVE_WEIGHT = env.float("AI_FEEDBACK_POSITIVE_WEIGHT", default=1.0)

# ------------------------------------------------- cifrado de PII (AES-256) --
# Clave urlsafe de 32 bytes para AESGCM (ver apps/common/crypto.py).
PII_ENCRYPTION_KEY = env("PII_ENCRYPTION_KEY", default="")

# Hallazgo 5 — keyring multi-versión para la rotación de la clave PII:
# si CURRENT está vacía, crypto usa la variable histórica PII_ENCRYPTION_KEY
# (compatibilidad con despliegues previos a la primera rotación).
PII_ENCRYPTION_KEY_CURRENT = env.str("PII_ENCRYPTION_KEY_CURRENT", default="")
PII_ENCRYPTION_KEY_PREVIOUS = env.str("PII_ENCRYPTION_KEY_PREVIOUS", default="")
PII_KEY_VERSION_CURRENT = env.int("PII_KEY_VERSION_CURRENT", default=1)

# ------------------------------------------------------------- seguridad -----
# Token compartido para GET /api/v1/health/full desde la red interna (hallazgo
# P2.10): nginx lo inyecta al proxy_pass para los scrapers de monitoreo
# (Prometheus/Zabbix) sin usuario JWT. Vacío => solo ADMIN autenticado.
# Comparación en tiempo constante (hmac.compare_digest); NO es un secreto de
# negocio, solo evita enumerar el estado completo desde la red de usuarios.
HEALTH_INTERNAL_TOKEN = env("HEALTH_INTERNAL_TOKEN", default="")

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_HTTPONLY = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# ------------------------------------------------------------------ logging --
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "ocpi": {"level": "INFO"},
    },
}

# ------------------------------------------------------------------- alertas --
ADMIN_ALERT_EMAIL = env("ADMIN_ALERT_EMAIL", default="admin@ocpi.cu")
# Webhook opcional para alertas operativas (hallazgo P2.6): POST JSON con
# {"event": "MODEL_DEPLOY_ABORTED", ...}; timeout 5 s; vacío => canal off.
# Para Slack/Teams el cuerpo puede requerir el adaptador {"text": ...} — ver
# apps/admin_ops/services._send_aborted_webhook y DEPLOYMENT §5.2.
ADMIN_ALERT_WEBHOOK = env("ADMIN_ALERT_WEBHOOK", default="")
