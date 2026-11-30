"""Settings base compartidos por todos los entornos del backend OCPI.

Seguridad, JWT, DRF, Celery, cache, IA desacoplada y cifrado de PII se
configuran aquí; cada entorno (dev/prod/test) solo sobrescribe lo necesario.

Cambios de la revisión senior (hallazgos P0/P1/P2):

  1. DATABASE_URL SIN credenciales por defecto (P0): la credencial real que
     estaba como default quedó expuesta en el historial de git — ROTARLA en
     PostgreSQL. Sin DATABASE_URL el sistema NO arranca (falla al importar
     settings, no a mitad de un request): definirlo en backend/.env.
  2. Catálogo de reglas DIVIDIDO (P1 jurídico): AI_GENERIC_TERMS (género,
     Art. 16.1.b -> NONE genérico) y AI_GEOGRAPHIC_TERMS (procedencia y otras
     características, Art. 16.1.c -> LOW descriptivo + nota Art. 16.2). Antes
     se mezclaban y el filtro aplicaba la consecuencia del inciso b) a
     términos del c) (HABANA/CUBA...), negando al examinador la vía del
     Art. 16.2 que la norma prevé expresamente para el c). La cita legal del
     comentario se actualizó: Decreto-Ley 103/2025 (la 203/2000 es la norma
     que este proyecto da por sustituida).
  3. Parámetros del LLM y de la fusión EN SETTINGS (P2): antes hardcoded en
     apps/distinctiveness/llm.py (+0.05 de acuerdo, tope 0.80 de
     discrepancia, 0.95 de la regla). Calibrables por entorno sin tocar
     código; llm.py conserva los mismos valores como defaults.
  4. BERT_MODEL_PATH y BATCH_ENABLED unificados a environ.Env (P3): un solo
     punto de auditoría de configuración.
  5. Conexiones BD persistentes + health check (CONN_MAX_AGE /
     CONN_HEALTH_CHECKS): evita reabrir el TCP en cada tarea del worker
     prefork y de gunicorn. Nunca cruza el fork: el fixup Django de Celery
     y config/celery.py cierran las conexiones tras cada task y en
     worker_process_init (los children jamás heredan sockets abiertos).
  6. Guard de secretos obligatorios fuera de desarrollo (P0, revisión 3):
     cuando el módulo de settings activo es de producción, SECRET_KEY no
     puede ser el sentinel de desarrollo y la clave PII efectiva no puede
     estar vacía: ImproperlyConfigured al importar settings, no a mitad de
     un request. El gate es por DJANGO_SETTINGS_MODULE (nombre que empieza
     por "prod"), NO por ``if not DEBUG``: durante el import de base.py
     DEBUG siempre vale False (dev.py lo pisa DESPUÉS de importar), así que
     un gate por DEBUG dispararía también en desarrollo.
  7. AI_LLM_SOLO_CONF_CAP (P2, revisión 3): tope de calibración para la
     confianza del camino LLM-solo (sin segunda opinión BETO). Los 1B
     cuantizados son sobreconfiados: un 0.99 de un modelo bajo ataque ya
     pasó por aquí sin ningún tope (el AI_FUSION_DISAGREE_CAP solo protege
     la fusión CON BETO). apps/distinctiveness/llm.py lo aplica.
  8. Cableado Celery del GGUF (revisión 4, fork-safety): el motor base se
     calienta en el MASTER y los children lo heredan vía CoW (estrategia
     existente), pero el GGUF del LLM SOLO se precarga EN CADA CHILD
     (worker_process_init, tras reset_for_fork — el contexto de llama.cpp
     es estado mutable y el master jamás debe cargarlo). Knob:
     AI_WARMUP_LLM_CHILDREN. config/celery.py ejecuta el cableado.
  9. Límites anti-cuelgue globales de Celery (revisión 4):
     CELERY_TASK_SOFT_TIME_LIMIT (degradación graceful: el analizador
     captura SoftTimeLimitExceeded y cae a la cadena previa) y
     CELERY_TASK_TIME_LIMIT (SIGKILL del child). Dimensionados SOBRE el
     presupuesto de batch para que solo muerdan en cuelgues reales (código
     nativo de llama.cpp bloqueado, BD colgada), nunca en trabajo legítimo.
  10. Recuperación del huérfano SIGKILL + routing opcional (revisión 6):
     CORRECCIÓN de la revisión 4: con ACKS_LATE el hard limit NO re-encola —
     el mensaje se ackea (task_acks_on_failure_or_timeout=True por defecto)
     y el expediente queda huérfano en IN_ANALYSIS/QUEUED. El beat
     revert_stale_analyses (cada 5 min) lo devuelve a PENDING; su corte
     deriva de analysis_lock_ttl() (apps/exams/services.py), que también
     unifica el TTL del lock entre start_analysis y run_analysis (H3).
     Routing del análisis a cola dedicada OPT-IN
     (CELERY_ANALYSIS_DEDICATED_QUEUE).
"""

from datetime import timedelta
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from corsheaders.defaults import default_headers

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

# ── LLM local para distintividad (llama-cpp-python) ─────────────────────
# Ruta relativa => se resuelve contra BASE_DIR (backend/), inmune al CWD
# del proceso (worker Celery, gunicorn, pytest). Ruta absoluta => se respeta.
_LLM_MODEL_PATH_RAW = env.str(
    "LLM_MODEL_PATH",
    default="ml_models/Llama-3.2-1B-Instruct-Q4_K_M.gguf",
)
_llm_path = Path(_LLM_MODEL_PATH_RAW)
LLM_MODEL_PATH = _llm_path if _llm_path.is_absolute() else (BASE_DIR / _llm_path).resolve()

# Parámetros del motor LLM (leídos por apps/distinctiveness/llm.py con
# defaults idénticos si algún setting no existe).
LLM_N_CTX = env.int("LLM_N_CTX", default=4096)
LLM_N_GPU_LAYERS = env.int("LLM_N_GPU_LAYERS", default=0)
LLM_N_THREADS = env.int("LLM_N_THREADS", default=0)  # 0 => llama.cpp decide
LLM_TEMPERATURE = env.float("LLM_TEMPERATURE", default=0.1)
LLM_MAX_TOKENS = env.int(
    "LLM_MAX_TOKENS", default=512
)  # antes 400: los JSON truncados degradaban silenciosamente
LLM_SEED = env.int("LLM_SEED", default=42)
LLM_VERBOSE = env.bool("LLM_VERBOSE", default=False)

# Modo y umbrales de la distintividad con LLM (apps/distinctiveness/llm.py).
AI_DISTINCTIVENESS_LLM_ENABLED = env.bool("AI_DISTINCTIVENESS_LLM_ENABLED", default=True)
# "always"  -> reglas -> LLM primario (BETO segunda opinión);
# "fallback"-> reglas -> BETO manda si conf >= BETO_CONF_MIN, LLM refina;
# "off"     -> EXACTAMENTE el comportamiento previo al LLM (rollback puro:
#              sin reglas, sin decoración — escape hatch de incidentes).
AI_DISTINCTIVENESS_LLM_MODE = env.str("AI_DISTINCTIVENESS_LLM_MODE", default="always")
AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN = env.float(
    "AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN", default=0.55
)
# Filtro de reglas apagable SIN apagar el LLM (p. ej. falsos positivos del
# catálogo mientras se depura): False => el signo pasa directo al LLM.
AI_RULE_FILTER_ENABLED = env.bool("AI_RULE_FILTER_ENABLED", default=True)

# Precarga del GGUF en CADA child del pool prefork (revisión 4). True: el
# child carga el GGUF en worker_process_init (primer job sin cold start). El
# coste PRIVADO por child es el contexto/KV-cache de llama.cpp — los pesos
# viajan mmap file-backed COMPARTIDOS entre children (no se duplican).
# False: carga perezosa en la primera tarea de cada child (RAM diferida,
# cold start de ~1-3 s por child). El MASTER NUNCA carga el GGUF
# (fork-safety: contexto mutable de llama.cpp) — lo ejecuta config/celery.py.
# La concurrencia del pool (CLI -c) NO es un setting de aquí, pero acota la
# RAM total: cada child extra multiplica el contexto privado; para el 1B en
# CPU, -c 2..4 con LLM_N_THREADS tal que threads*concurrency <= núcleos físicos.
AI_WARMUP_LLM_CHILDREN = env.bool("AI_WARMUP_LLM_CHILDREN", default=True)

# Confianzas del filtro determinístico y parámetros de la fusión LLM+BETO
# (antes hardcoded en llm.py — revisión P2: calibrables sin redeploy).
AI_RULE_GENERIC_CONFIDENCE = env.float("AI_RULE_GENERIC_CONFIDENCE", default=0.95)
AI_GEOGRAPHIC_RULE_CONFIDENCE = env.float("AI_GEOGRAPHIC_RULE_CONFIDENCE", default=0.85)
AI_FUSION_AGREE_BONUS = env.float("AI_FUSION_AGREE_BONUS", default=0.05)
AI_FUSION_DISAGREE_CAP = env.float("AI_FUSION_DISAGREE_CAP", default=0.80)
# Tope de calibración del camino LLM-SOLO (sin BETO que discrepe): los 1B
# cuantizados emiten 0.99 con facilidad (se midió 0.99 bajo ataque de
# inyección en el smoke real). Sin este tope esa confianza llegaría a
# persistencia y al dictamen sin ningún filtro humano explícito. El valor NO
# cambia el nivel (eso es la matriz de consistencia), solo aplasta la
# confianza declarada. 0.90 = "el LLM solo nunca está más seguro que eso";
# la fusión con BETO tiene su propio régimen (bonus/cap).
AI_LLM_SOLO_CONF_CAP = env.float("AI_LLM_SOLO_CONF_CAP", default=0.90)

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

# Credenciales FUERA del código (hallazgo P0): el valor histórico quedó
# expuesto en el historial de git — ROTAR la contraseña en PostgreSQL. Sin
# DATABASE_URL el sistema NO arranca (ImproperlyConfigured al importar
# settings): definirlo en backend/.env, nunca en el código.
DATABASE_URL = env.str("DATABASE_URL", default="")
if not DATABASE_URL:
    raise ImproperlyConfigured(
        "DATABASE_URL es obligatorio (defínelo en backend/.env). El código ya no "
        "contiene credenciales por defecto: además, ROTA la contraseña que "
        "quedó en el historial del repositorio antes de desplegar."
    )
DATABASES = {"default": env.db("DATABASE_URL")}
# Conexiones persistentes + health check (revisión 2): evita reabrir el TCP
# en cada tarea. No cruza el fork: config/celery.py cierra las conexiones
# del master tras su warmup y en cada child al arrancar, y el fixup Django
# de Celery cierra tras cada task. DB_CONN_MAX_AGE=0 vuelve al comportamiento
# por request (p. ej. para depurar conexiones).
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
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

CORS_ALLOW_HEADERS = (
    *default_headers,
    "idempotency-key",
)

CORS_EXPOSE_HEADERS = ["X-Idempotent-Replay"]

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

# Routing OPT-IN del análisis a cola dedicada (revisión 6): con el motor
# caliente cada child ronda los ~1.5 GB (BETO + GGUF + catálogos), así que
# conviene aislar el análisis del resto de colas para dimensionar concurrencia
# y memoria por separado (worker dedicado: `celery -A config worker -Q analysis
# --concurrency=2 --max-tasks-per-child=20`). OPT-IN a propósito: activar esto
# SIN un worker que consuma "analysis" deja los análisis encolados sin
# consumir — se activa el mismo día que se añade el worker dedicado, o se usa
# un único worker con `-Q celery,analysis`.
if env.bool("CELERY_ANALYSIS_DEDICATED_QUEUE", default=False):
    CELERY_TASK_ROUTES = {
        "apps.exams.tasks.run_analysis": {"queue": "analysis"},
    }

# Protección anti-cuelgue GLOBAL (revisión 4): el default se dimensiona desde
# el presupuesto de negocio de batch (BATCH_TASK_TIMEOUT_SECONDS, definido
# arriba) para que un trabajo legítimo jamás lo toque — solo disparan ante
# cuelgues reales (código nativo de llama.cpp bloqueado, BD colgada, bucle
# infinito). Doble valla:
#   - SOFT (graceful): lanza SoftTimeLimitExceeded EN la tarea; el analizador
#     de distintividad lo captura (try/except de evaluate()) y degrada a la
#     cadena previa (BETO/semántico) en vez de tumbar el expediente. Nota
#     honesta: si el proceso está atrapado en código NATIVO (inferencia de
#     llama.cpp), la señal no interrumpe hasta volver a Python — de eso
#     responde el límite duro.
#   - HARD (time_limit): SIGKILL del child; billiard lo sustituye. CORRECCIÓN
#     rev 6 (esto era falso): el mensaje NO se re-encola — con
#     task_acks_on_failure_or_timeout=True (default) se ackea al perder el
#     child, y reject_on_worker_lost=False (default) no lo devuelve al
#     broker. El expediente que queda huérfano (IN_ANALYSIS/QUEUED con su
#     job en RUNNING eterno) lo recupera el beat "revert-stale-analyses"
#     (task apps.exams.tasks.revert_stale_analyses, cada 5 min): devuelve a
#     PENDING lo que lleve muerto más de lock TTL + 60 s, corte SIEMPRE por
#     encima de este hard limit por construcción (ver analysis_lock_ttl en
#     apps/exams/services.py).
#   NOTA Redis: el visibility_timeout default del broker (3600 s) supera el
#   hard limit (1020 s) -> margen suficiente. Si CELERY_TASK_TIME_LIMIT
#   llegara a subir de ~3000 s, fijar también
#   CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": <hard + 600>}
#   para que Redis no re-entregue la tarea con la primera instancia viva.
# Cada task puede ENDURECER estos valores en su decorador
# (soft_time_limit/time_limit); jamás relajarlos sin revisar el presupuesto
# de batch. Overrides por .env para entornos con hardware limitado.
CELERY_TASK_SOFT_TIME_LIMIT = env.int(
    "CELERY_TASK_SOFT_TIME_LIMIT", default=BATCH_TASK_TIMEOUT_SECONDS + 300
)
CELERY_TASK_TIME_LIMIT = env.int("CELERY_TASK_TIME_LIMIT", default=BATCH_TASK_TIMEOUT_SECONDS + 420)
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
    # (rev 6) Sweeper del gap SIGKILL: el hard limit ackea el mensaje sin
    # re-encolar (corrección del bloque de límites de arriba) y ni el finally
    # de run_analysis ni su _revert_exam_on_failure llegan a correr. Este
    # beat devuelve a PENDING los exámenes en IN_ANALYSIS/QUEUED con
    # updated_at de edad > lock TTL + 60 s: corte SIEMPRE > hard limit por
    # construcción (analysis_lock_ttl en apps/exams/services.py).
    "revert-stale-analyses": {
        "task": "apps.exams.tasks.revert_stale_analyses",
        "schedule": 300.0,  # cada 5 min
    },
}

# --------------------------------------------------------- IA desacoplada ----
# Motor de IA real: ruta a los pesos descargados
ML_MODEL_PATH = Path(env("ML_MODEL_PATH", default=str(BASE_DIR / "ml_models")))
ML_MODEL_VERSION = env("ML_MODEL_VERSION", default="v1.4.2")

# Tesseract (solo Windows o si está fuera del PATH)
TESSERACT_CMD = env.str("TESSERACT_CMD", default="")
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

# Umbrales por enfoque de interferencias (independientes del score fusionado).
# Un referente se incluye en los resultados si CUALQUIER enfoque supera su
# umbral, aunque el fused quede por debajo de AI_INTERFERENCE_THRESHOLD.
# Esto permite que una coincidencia fonética fuerte no se pierda por no
# tener también coincidencia visual, y viceversa. Configurables por sector
# si la práctica de examen lo requiere (p. ej. bajar PHONETIC en farma).
AI_VISUAL_THRESHOLD = env.float("AI_VISUAL_THRESHOLD", default=60.0)
AI_PHONETIC_THRESHOLD = env.float("AI_PHONETIC_THRESHOLD", default=60.0)
AI_SEMANTIC_THRESHOLD = env.float("AI_SEMANTIC_THRESHOLD", default=60.0)

# Ruta al modelo de IA (por defecto en la raíz del proyecto).
# Unificada a environ.Env (antes os.getenv): un solo punto de auditoría de
# configuración; BERT_MODEL_PATH queda overridable por .env como el resto.
BERT_MODEL_PATH = env.str(
    "BERT_MODEL_PATH", default=str(BASE_DIR / "ai_models" / "bert-base-spanish-wwm-uncased")
)

# ------------------------------------------------- cifrado de PII (AES-256) --
# Clave urlsafe de 32 bytes para AESGCM (ver apps/common/crypto.py).
PII_ENCRYPTION_KEY = env("PII_ENCRYPTION_KEY", default="")

# Hallazgo 5 — keyring multi-versión para la rotación de la clave PII:
# si CURRENT está vacía, crypto usa la variable histórica PII_ENCRYPTION_KEY
# (compatibilidad con despliegues previos a la primera rotación).
PII_ENCRYPTION_KEY_CURRENT = env.str("PII_ENCRYPTION_KEY_CURRENT", default="")
PII_ENCRYPTION_KEY_PREVIOUS = env.str("PII_ENCRYPTION_KEY_PREVIOUS", default="")
PII_KEY_VERSION_CURRENT = env.int("PII_KEY_VERSION_CURRENT", default=1)

# --- Seguridad: secretos obligatorios fuera de desarrollo (P0, revisión 3) ---
# El gate es por MÓDULO DE SETTINGS, no por ``if not DEBUG``: al importar
# base.py, DEBUG aún vale False (dev.py lo pisa DESPUÉS de ``from .base
# import *``), así que un gate por DEBUG bloquearía también el arranque en
# desarrollo. Django conoce el módulo activo ANTES de importarlo, y
# ``DJANGO_SETTINGS_MODULE`` ya está en os.environ en ese punto. El nombre
# se compara por prefijo del último componente: cubre prod, prod_local y
# production sin registrar una lista de módulos. Equivalencias:
#   dev.py / test.py  -> gate inactivo (el sentinel de dev sigue siendo válido)
#   prod.py           -> gate activo: faltan secretos => ImproperlyConfigured
# Doble cinturón: prod_guard_snippet.py (al final de prod.py) mantiene sus
# propios checks de endurecimiento; este guard garantiza la política AUNQUE
# alguien cargue settings de producción por una vía no prevista.
_SETTINGS_MODULE_NAME = os.environ.get("DJANGO_SETTINGS_MODULE", "").rpartition(".")[-1]
if _SETTINGS_MODULE_NAME.startswith("prod"):
    if not SECRET_KEY or SECRET_KEY == "insecure-dev-key-DO-NOT-USE-IN-PROD":
        raise ImproperlyConfigured(
            "SECRET_KEY obligatoria en producción (settings: "
            f"{os.environ.get('DJANGO_SETTINGS_MODULE')}). Genere una con: "
            'python -c "import secrets; print(secrets.token_urlsafe(64))" '
            "y defínala como SECRET_KEY en backend/.env — firma los JWT "
            "(SIMPLE_JWT['SIGNING_KEY']), así que NUNCA use el sentinel de "
            "desarrollo fuera de dev."
        )
    # Clave PII EFECTIVA: crypto usa CURRENT si existe y si no la histórica
    # (ver apps/common/crypto.py y el keyring multi-versión de arriba).
    if not (PII_ENCRYPTION_KEY_CURRENT or PII_ENCRYPTION_KEY):
        raise ImproperlyConfigured(
            "Clave PII obligatoria en producción: defina "
            "PII_ENCRYPTION_KEY_CURRENT (o la histórica PII_ENCRYPTION_KEY) en "
            "backend/.env. Genere una con: "
            'python -c "import secrets; print(secrets.token_urlsafe(32))" '
            "(urlsafe de 32 bytes para AESGCM, apps/common/crypto.py)."
        )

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


# Catálogo de reglas DIVIDIDO por categoría legal (hallazgo jurídico P1):
# las dos categorías NO son equivalentes y el filtro determinístico aplica la
# consecuencia de SU inciso del Art. 16.1 del Decreto-Ley 103/2025 (ver
# apps/distinctiveness/legal_corpus.py — la cita al Decreto-Ley 203/2000 que
# había aquí era la norma sustituida).

# Términos que indican el GÉNERO del producto/servicio o son habituales /
# designación técnica (Art. 16.1, inciso b): acierto fuerte => NONE genérico.
# El Art. 16.2 (aptitud adquirida por uso) NO alcanza a este inciso.
AI_GENERIC_TERMS = [
    "TIENDA",
    "CAFE",
    "CAFÉ",
    "RON",
    "AZUCAR",
    "AZÚCAR",
    "MIEL",
    "AGUA",
    "CERVEZA",
    "VINO",
    "PAN",
    "ARROZ",
    "TABACO",
]

# Términos que indican PROCEDENCIA GEOGRÁFICA u otra característica
# (Art. 16.1, inciso c): acierto fuerte => LOW descriptivo + nota de aptitud
# adquirida por uso (Art. 16.2 aplica EXPRESAMENTE a este inciso). Confianza
# menor que el genérico (AI_GEOGRAPHIC_RULE_CONFIDENCE): la descriptividad de
# una procedencia depende del producto solicitado ("HABANA" para ron
# habanero es descriptivo; para software, arbitrario).
AI_GEOGRAPHIC_TERMS = [
    "HABANA",
    "CUBA",
    "CUBANO",
    "CUBANA",
    "NACIONAL",
    "IMPORTADO",
]

# La validación legal definitiva sigue siendo del examinador; esto es solo un
# primer filtro auditable y configurable sin redeploy.
BATCH_ENABLED = env.bool("BATCH_ENABLED", default=False)
