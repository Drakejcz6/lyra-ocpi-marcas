#!/usr/bin/env bash
# =============================================================================
# verify_repo.sh — Verifica que existan todos los archivos críticos del
# monorepo OCPI · Marcas Tesis ANTES de empaquetar o publicar.
#
# Uso:
#   bash scripts/verify_repo.sh
#
# Variables de entorno (opcional, para entornos de autoría con layouts
# distintos):
#   BACKEND_DIR   (default: backend)
#   FRONTEND_DIR  (default: frontend)
#
# Salida:
#   exit 0 → "Repo listo para empaquetar" (con advertencias opcionales)
#   exit 1 → lista COMPLETA de archivos faltantes (falla en bloque)
# =============================================================================
set -euo pipefail

BACKEND_DIR="${BACKEND_DIR:-backend}"
FRONTEND_DIR="${FRONTEND_DIR:-frontend}"

MISSING=()
WARN=()

check_required() {
  for f in "$@"; do
    [[ -f "$f" ]] || MISSING+=("$f")
  done
}

check_warn() {
  for f in "$@"; do
    [[ -f "$f" ]] || WARN+=("$f")
  done
}

# ── Archivos críticos (todos DEBEN existir) ──────────────────────────────────
check_required \
  README.md \
  LICENSE \
  CITATION.cff \
  VERSION \
  INSTALL.md \
  .gitignore \
  .gitattributes \
  "$BACKEND_DIR/manage.py" \
  "$BACKEND_DIR/requirements.txt" \
  "$BACKEND_DIR/openapi.yaml" \
  "$FRONTEND_DIR/package.json" \
  docs/tesis/README.md \
  docs/benchmark/README.md \
  docs/defensa/README.md \
  scripts/package_project.sh \
  .github/workflows/ci-backend.yml \
  .github/workflows/ci-frontend.yml

# ── Recomendados (no bloquean el empaquetado) ────────────────────────────────
check_warn \
  Makefile \
  CHANGELOG.md \
  CONTRIBUTING.md \
  SECURITY.md \
  DELIVERABLES.md \
  "$BACKEND_DIR/README.md" \
  "$BACKEND_DIR/CHANGELOG.md" \
  "$BACKEND_DIR/docker-compose.yml" \
  "$BACKEND_DIR/scripts/run_schemathesis.sh" \
  "$BACKEND_DIR/scripts/check_ts_contract.sh" \
  "$FRONTEND_DIR/README.md" \
  "$FRONTEND_DIR/CHANGELOG.md" \
  docs/tesis/capitulos/05-resultados.md \
  docs/benchmark/ANEXO_METODOLOGICO.md \
  docs/benchmark/scripts/benchmark_analysis.py \
  docs/anexos/E-anexo-benchmark.md \
  docs/decisiones-arquitectura/README.md

echo "Verificando archivos críticos del monorepo (BACKEND_DIR=$BACKEND_DIR, FRONTEND_DIR=$FRONTEND_DIR)..."

if [[ ${#MISSING[@]} -gt 0 ]]; then
  echo ""
  echo "FALTAN ${#MISSING[@]} archivo(s) crítico(s):" >&2
  for f in "${MISSING[@]}"; do
    echo "  - $f" >&2
  done
  echo "" >&2
  echo "Recuerda: en la máquina final, backend/ y frontend/ deben contener los" >&2
  echo "proyectos reales (Django y Next.js). Este envoltorio no los incluye." >&2
  exit 1
fi

if [[ ${#WARN[@]} -gt 0 ]]; then
  echo ""
  echo "Advertencias (${#WARN[@]} archivo(s) recomendado(s) ausentes):"
  for f in "${WARN[@]}"; do
    echo "  ! $f"
  done
fi

echo ""
echo "Repo listo para empaquetar."
exit 0
