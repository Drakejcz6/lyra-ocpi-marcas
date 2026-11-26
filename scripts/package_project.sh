#!/usr/bin/env bash
# =============================================================================
# package_project.sh — Empaqueta el monorepo OCPI · Marcas Tesis en un .zip
# reproducible (Linux / macOS / WSL2).
#
# Uso:
#   bash scripts/package_project.sh [flags]
#
# Flags:
#   --no-overwrite       Falla si el .zip de hoy ya existe (no lo sobrescribe).
#   --exclude-tests      Excluye carpetas de tests (entrega ligera opcional).
#   --include-docs-only  Empaqueta solo docs/ (+ README/LICENSE/CITATION/VERSION
#                        para que el paquete sea auto-descriptivo). Útil para
#                        entregar solo la tesis al tutor.
#   -h | --help          Muestra esta ayuda.
#
# Salida:
#   dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip
#   dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip.sha256
#
# Notas de diseño:
# - Las exclusiones se aplican al SELECCIONAR archivos (find -prune), que es
#   equivalente a los patrones -x de zip pero robusto ante directorios enormes
#   (no desciende a node_modules/.git/etc.).
# - Exclusiones extra sin editar el script: archivo raíz `.package-exclude`
#   (un nombre de archivo/carpeta por línea, coincidencia por basename).
# - El hash SHA-256 "del contenido" es el hash del MANIFIESTO: una línea
#   "{sha256}  {ruta}" por cada archivo incluido, ordenada (LC_ALL=C). El
#   script Python produce exactamente el mismo manifiesto, por lo que ambos
#   paquetes son verificables entre sí.
# - Idempotente: si el .zip existe lo sobrescribe (salvo --no-overwrite).
# =============================================================================
set -euo pipefail

# ── Raíz del repo ────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
if GIT_TOP="$(git -C "$ROOT_DIR" rev-parse --show-toplevel 2>/dev/null)"; then
  ROOT_DIR="$GIT_TOP"
fi

# ── Flags ────────────────────────────────────────────────────────────────────
NO_OVERWRITE=false
EXCLUDE_TESTS=false
DOCS_ONLY=false

usage() { sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; }

for arg in "$@"; do
  case "$arg" in
    --no-overwrite)      NO_OVERWRITE=true ;;
    --exclude-tests)     EXCLUDE_TESTS=true ;;
    --include-docs-only) DOCS_ONLY=true ;;
    -h|--help)           usage; exit 0 ;;
    *) echo "[error] Flag desconocida: $arg (usa --help)" >&2; exit 2 ;;
  esac
done

# ── Helpers ──────────────────────────────────────────────────────────────────
die() { echo "[error] $*" >&2; exit 1; }

hash_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | cut -d' ' -f1
  else
    die "No se encontró 'sha256sum' ni 'shasum' (instala coreutils/perllib)."
  fi
}

# ── Dependencias y entradas ──────────────────────────────────────────────────
command -v zip >/dev/null 2>&1 || die "'zip' no está instalado (Linux: apt install zip | macOS: viene incluido | Windows: usa WSL2 o package_project.py)."
[[ -f "$ROOT_DIR/VERSION" ]] || die "No existe $ROOT_DIR/VERSION."

VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"
DATE_STAMP="$(date +%Y%m%d)"
DATE_ISO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ZIP_NAME="OCPI-Marcas-Tesis-v${VERSION}-${DATE_STAMP}.zip"
DIST_DIR="$ROOT_DIR/dist"
ZIP_PATH="$DIST_DIR/$ZIP_NAME"

if [[ -n "$(git -C "$ROOT_DIR" rev-parse HEAD 2>/dev/null || true)" ]]; then
  GIT_COMMIT="$(git -C "$ROOT_DIR" rev-parse HEAD)"
else
  GIT_COMMIT="sin-repositorio"
fi
PLATFORM="$(uname -s) $(uname -m)"

# ── Preparar salida ──────────────────────────────────────────────────────────
mkdir -p "$DIST_DIR"
if [[ "$NO_OVERWRITE" == true && -e "$ZIP_PATH" ]]; then
  die "Ya existe $ZIP_PATH (flag --no-overwrite). Ejecuta sin la flag o borra el archivo."
fi
rm -f "$ZIP_PATH" "${ZIP_PATH}.sha256"

TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "$TMP_DIR"; rm -f "$ROOT_DIR/VERSION.txt"; }
trap cleanup EXIT

# ── Selección de archivos (exclusiones por prune) ────────────────────────────
PRUNE_DIRS=( .git node_modules .venv venv __pycache__ .next dist build pgdata
             reports .pytest_cache .mypy_cache .ruff_cache .idea .vscode
             htmlcov coverage staticfiles media .turbo )
if [[ -f "$ROOT_DIR/.package-exclude" ]]; then
  # Exclusiones extra definidas por el repo (una por línea, # = comentario).
  while IFS= read -r line; do
    line="${line%%\#*}"
    line="$(echo "$line" | tr -d '[:space:]')"
    [[ -n "$line" ]] && PRUNE_DIRS+=("$line")
  done < "$ROOT_DIR/.package-exclude"
fi
if [[ "$EXCLUDE_TESTS" == true ]]; then
  PRUNE_DIRS+=( tests test __tests__ e2e cypress testing )
fi

prune_args=()
for d in "${PRUNE_DIRS[@]}"; do prune_args+=(-name "$d" -o); done
prune_args+=(-name '__prune_end__')   # completa la cadena "-o" final

FILE_EXPR=(
  ! \( -name '.env' -o \( -name '.env.*' ! -name '.env.example' \) \)
  ! -name '*.pyc' ! -name '*.pyo' ! -name '*.log'
  ! -name '.DS_Store' ! -name 'Thumbs.db' ! -name 'desktop.ini'
  ! -name 'db.sqlite3' ! -name '*.sqlite3' ! -name '*.sqlite' ! -name '*.db'
  ! -name '*.zip' ! -name '*.dump' ! -name '.coverage' ! -name 'celerybeat-schedule*'
  ! -name 'VERSION.txt'
)

if [[ "$DOCS_ONLY" == true ]]; then
  {
    find . \( -type d \( "${prune_args[@]}" \) -prune \) -o \
             -type f \( -path './docs' -o -path './docs/*' \) \
             "${FILE_EXPR[@]}" -print
    find . -maxdepth 1 -type f \
             \( -name 'README.md' -o -name 'LICENSE' -o -name 'CITATION.cff' -o -name 'VERSION' \) -print
  } | sed -e 's|^\./||' | LC_ALL=C sort -u > "$TMP_DIR/files.txt"
else
  find . \( -type d \( "${prune_args[@]}" \) -prune \) -o \
           -type f "${FILE_EXPR[@]}" -print \
    | sed -e 's|^\./||' | LC_ALL=C sort -u > "$TMP_DIR/files.txt"
fi

[[ -s "$TMP_DIR/files.txt" ]] || die "La lista de archivos a empaquetar quedó vacía."
N_FILES="$(wc -l < "$TMP_DIR/files.txt" | tr -d '[:space:]')"

# ── Manifiesto de contenido (SHA-256 por archivo) ────────────────────────────
MANIFEST="$TMP_DIR/manifest.sha"
: > "$MANIFEST"
while IFS= read -r rel; do
  printf '%s  %s\n' "$(hash_file "$ROOT_DIR/$rel")" "$rel" >> "$MANIFEST"
done < "$TMP_DIR/files.txt"
CONTENT_SHA="$(hash_file "$MANIFEST")"

# ── VERSION.txt (se incluye en la raíz del .zip) ─────────────────────────────
MODE="completo"
[[ "$EXCLUDE_TESTS" == true ]] && MODE="sin-tests"
[[ "$DOCS_ONLY" == true ]] && MODE="solo-docs"
cat > "$ROOT_DIR/VERSION.txt" <<EOF
OCPI · Marcas Tesis — Información de empaquetado
================================================
Versión:                    ${VERSION}
Fecha de empaquetado (UTC): ${DATE_ISO}
Commit Git:                 ${GIT_COMMIT}
Plataforma de empaquetado:  ${PLATFORM}
Archivos incluidos:         ${N_FILES}
Modo de empaquetado:        ${MODE}
Generado por:               scripts/package_project.sh
SHA-256 del contenido:      ${CONTENT_SHA}
  (manifiesto: línea "{sha256}  {ruta}" por archivo incluido, orden LC_ALL=C;
   equivalente a scripts/package_project.py — verificación cruzada bash/python)
EOF

# ── Comprimir ────────────────────────────────────────────────────────────────
echo "[1/4] Comprimiendo ${N_FILES} archivos (modo: ${MODE})..."
(cd "$ROOT_DIR" && zip -q "$ZIP_PATH" -@ < "$TMP_DIR/files.txt")
(cd "$ROOT_DIR" && zip -q "$ZIP_PATH" VERSION.txt)

# ── Hash del .zip final ──────────────────────────────────────────────────────
ZIP_SHA="$(hash_file "$ZIP_PATH")"
printf '%s  %s\n' "$ZIP_SHA" "$ZIP_NAME" > "${ZIP_PATH}.sha256"

# ── Resumen ──────────────────────────────────────────────────────────────────
SIZE_HUMAN="$(du -h "$ZIP_PATH" | cut -f1)"
echo "[2/4] .zip creado:   $ZIP_PATH"
echo "[3/4] Tamaño:        ${SIZE_HUMAN} (${N_FILES} archivos)"
echo "[4/4] SHA-256:       ${ZIP_SHA}"
echo "      sidecar:       ${ZIP_PATH}.sha256  (verificable: cd dist && sha256sum -c *.sha256)"
echo "      SHA-256 contenido (manifiesto): ${CONTENT_SHA}"
echo "Listo: paquete reproducible en dist/."
