#!/bin/sh
# =============================================================================
# Verificación de contrato (schemathesis) — reproducible local y en CI.
#
#   sh scripts/run_schemathesis.sh
#
# Levanta (si no está arriba) un servidor Django con DEBUG=false (los handlers
# 404/500 JSON del contrato solo aplican sin DEBUG), ejecuta migraciones +
# seed_demo (idempotentes), obtiene un JWT de un usuario seed y fuzzing de la
# API real contra openapi.yaml: falla con exit 1 ante 5xx, códigos/contenidos
# no documentados o violaciones de schema. Reporte JUnit en reports/.
#
# Variables (todas opcionales):
#   BASE_URL       (default http://localhost:8000)  server YA en marcha reusa
#   DATABASE_URL   (default sqlite temporal local; en CI: postgres del service)
#   REDIS_URL      (default vacío: cache LocMem + Celery eager)
#   SEED_USER / SEED_PASSWORD  (default admin1 / OcpiAdmin#2025, seed_demo)
#   MAX_EXAMPLES   (default 10)  WORKERS (default 4)
#   JUNIT_PATH     (default reports/schemathesis.xml)
#   ST_EXTRA_ARGS  argumentos extra para schemathesis run (passthrough)
# =============================================================================
set -eu

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$BACKEND_DIR"

BASE_URL="${BASE_URL:-http://localhost:8000}"
SCHEMA="${SCHEMA:-openapi.yaml}"
SEED_USER="${SEED_USER:-admin1}"
SEED_PASSWORD="${SEED_PASSWORD:-OcpiAdmin#2025}"
MAX_EXAMPLES="${MAX_EXAMPLES:-10}"
JUNIT_PATH="${JUNIT_PATH:-reports/schemathesis.xml}"

# El servidor de contrato corre con DEBUG=false: sin DEBUG aplican los
# handlers 404/500 JSON (config/urls.py) y el error-page de Django no
# diverge del envelope {code, message}.
export DEBUG="${DEBUG:-false}"
export PII_ENCRYPTION_KEY="${PII_ENCRYPTION_KEY:-AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=}"

if [ -z "${DATABASE_URL:-}" ]; then
    # Carril SQLite local (fallback): sin DATABASE_URL externa se usa un
    # archivo efímero y los tasks Celery se DESACOPLAN (eager=false, broker
    # en memoria -> los jobs quedan PENDING, shape de respuesta conforme).
    # Motivo: SQLite no soporta escritores concurrentes (hallazgo 4) y los
    # tasks eager inline escribirían en paralelo a los 4 workers del fuzzing
    # (`database is locked` -> 500). El carril autoritativo de CI corre sobre
    # PostgreSQL 16 con CELERY_TASK_ALWAYS_EAGER=true (flujo completo real).
    export DATABASE_URL="sqlite:////tmp/ocpi-contract-$$.db"
    export CELERY_TASK_ALWAYS_EAGER="${CELERY_TASK_ALWAYS_EAGER:-false}"
fi

# Workers: 4 sobre PostgreSQL (CI, plataforma autoritativa del hallazgo 4).
# En SQLite NO hay concurrencia de escritura (SQLITE_BUSY -> 500), así que el
# carril local sqlite corre con 1 worker (determinista).
DEFAULT_WORKERS=4
case "${DATABASE_URL:-}" in
    sqlite:*) DEFAULT_WORKERS=1 ;;
esac
WORKERS="${WORKERS:-$DEFAULT_WORKERS}"

SERVER_PID=""
cleanup() {
    if [ -n "$SERVER_PID" ]; then
        kill "$SERVER_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

# 1) Servidor: si /api/v1/health responde se asume externo (docker compose /
#    runserver propio); si no, se arranca uno efímero con el entorno de arriba.
if curl -fsS "$BASE_URL/api/v1/health" > /dev/null 2>&1; then
    echo "[contract] Servidor ya disponible en $BASE_URL (externo)."
else
    echo "[contract] Iniciando servidor Django (DEBUG=$DEBUG, DB=$DATABASE_URL)..."
    python manage.py migrate --noinput > /dev/null
    python manage.py seed_demo > /dev/null 2>&1 || echo "[contract] seed_demo ya aplicado (idempotente)."
    python manage.py runserver 0.0.0.0:8000 --noreload > /tmp/ocpi-contract-server.log 2>&1 &
    SERVER_PID=$!
    i=0
    until curl -fsS "$BASE_URL/api/v1/health" > /dev/null 2>&1; do
        i=$((i + 1))
        if [ "$i" -gt 60 ]; then
            echo "[contract] ERROR: el servidor no respondió en 60s (log: /tmp/ocpi-contract-server.log)." >&2
            exit 1
        fi
        sleep 1
    done
fi

# 2) JWT pre-generado desde el fixture de seed (login real de la API).
TOKEN=$(curl -fsS -X POST "$BASE_URL/api/v1/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"$SEED_USER\",\"password\":\"$SEED_PASSWORD\"}" \
    | python -c "import json,sys; print(json.load(sys.stdin)['access'])")

# 3) Fuzzing del contrato: 5xx / códigos no documentados / content-types /
#    headers / schema de respuesta / auth ignorada. Exclusiones (tarea):
#    /auth/login (auth dinámica + throttle de credenciales) y /batch (multipart).
mkdir -p "$(dirname "$JUNIT_PATH")"
echo "[contract] Ejecutando schemathesis (workers=$WORKERS, examples=$MAX_EXAMPLES)..."
schemathesis run "$SCHEMA" \
    --base-url "$BASE_URL" \
    --experimental=openapi-3.1 \
    --checks all \
    --hypothesis-max-examples="$MAX_EXAMPLES" \
    --workers="$WORKERS" \
    --stateful=links \
    --exclude-path /api/v1/auth/login \
    --exclude-path /api/v1/batch \
    --header "Authorization: Bearer $TOKEN" \
    --hypothesis-deadline=None \
    --hypothesis-suppress-health-check=too_slow \
    --junit-xml "$JUNIT_PATH" \
    --no-color \
    ${ST_EXTRA_ARGS:-}

echo "[contract] OK: la API real es conforme a openapi.yaml (reporte: $JUNIT_PATH)."
