#!/bin/sh
# =============================================================================
# Verificación de sincronización de tipos TS con openapi.yaml (contract check).
#
#   sh scripts/check_ts_contract.sh            # diff y falla si diverge
#   sh scripts/check_ts_contract.sh --update   # regenera y sobrescribe
#
# Regenera el cliente de tipos del frontend con openapi-typescript desde
# openapi.yaml (fuente de verdad) y lo compara con el committed
# ../src/shared/types/generated.ts. Si difiere: exit 1 con instrucción.
# El output de openapi-typescript es determinista para un mismo schema.
# =============================================================================
set -eu

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND_DIR="${FRONTEND_DIR:-$BACKEND_DIR/..}"
GENERATED="$FRONTEND_DIR/src/shared/types/generated.ts"
SCHEMA="$BACKEND_DIR/openapi.yaml"
TMP="$(mktemp /tmp/openapi-generated-XXXXXX.ts)"

if [ "${1:-}" = "--update" ]; then
    npx --yes openapi-typescript "$SCHEMA" -o "$GENERATED"
    echo "[contract] $GENERATED regenerado desde openapi.yaml; commitea el cambio."
    exit 0
fi

npx --yes openapi-typescript "$SCHEMA" -o "$TMP" > /dev/null

if [ ! -f "$GENERATED" ]; then
    cp "$TMP" "$GENERATED"
    echo "[contract] $GENERATED no existía: generado por primera vez; commitea el archivo."
    exit 0
fi

if diff -u "$GENERATED" "$TMP" > /tmp/contract-ts-diff.txt 2>&1; then
    echo "[contract] OK: los tipos TS están sincronizados con openapi.yaml."
    rm -f "$TMP" /tmp/contract-ts-diff.txt
else
    echo "[contract] Contrato desincronizado; regenera y commitea:" >&2
    echo "           sh backend/scripts/check_ts_contract.sh --update" >&2
    cat /tmp/contract-ts-diff.txt >&2
    rm -f "$TMP"
    exit 1
fi
