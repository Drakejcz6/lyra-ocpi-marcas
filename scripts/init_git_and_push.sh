#!/usr/bin/env bash
# =============================================================================
# init_git_and_push.sh — Inicializa el repositorio git del monorepo OCPI ·
# Marcas Tesis, crea el primer commit y PREPARA las instrucciones de push.
#
# SEGURIDAD: este script NO hace push (ninguna credencial se ejecuta aquí).
# Imprime los comandos exactos para que el alumno los revise y ejecute.
#
# Uso:
#   bash scripts/init_git_and_push.sh [--force]
#
#   --force  Continúa aunque se detecten archivos sensibles trackeados
#            (NO recomendado: úsalo solo si sabes exactamente lo que haces).
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
FORCE=false
[[ "${1:-}" == "--force" ]] && FORCE=true

die() { echo "[error] $*" >&2; exit 1; }

command -v git >/dev/null 2>&1 || die "git no está instalado (https://git-scm.com)."
[[ -f "$ROOT_DIR/VERSION" ]] || die "No existe $ROOT_DIR/VERSION. Ejecuta desde el monorepo."
VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"

# ── 1. git init (idempotente) ────────────────────────────────────────────────
if [[ -d "$ROOT_DIR/.git" ]]; then
  echo "[1/5] .git ya existe — se reutiliza el repositorio actual."
else
  echo "[1/5] git init..."
  git -C "$ROOT_DIR" init
fi

# ── 2. Revisión del .gitignore ───────────────────────────────────────────────
echo "[2/5] Recordatorio: revisa .gitignore ANTES de continuar."
echo "      Debe ignorar: .env*, db.sqlite3, node_modules/, .venv/, __pycache__/,"
echo "      .next/, dist/, pgdata/, *.log, media/, reports/."
echo ""

# ── 3. git add + verificación de archivos sensibles trackeados ───────────────
echo "[3/5] git add . ..."
git -C "$ROOT_DIR" add .

LEAKS="$(git -C "$ROOT_DIR" ls-files \
  | grep -E '(^|/)\.env$|(^|/)db\.sqlite3$|(^|/)node_modules/|(^|/)pgdata/' || true)"

if [[ -n "$LEAKS" ]]; then
  echo "" >&2
  echo "ATENCIÓN: archivos SENSIBLES quedaron trackeados:" >&2
  echo "$LEAKS" >&2
  echo "" >&2
  echo "Corrige .gitignore y des-rastrea (sin borrar en disco):" >&2
  echo "  git rm -r --cached node_modules 2>/dev/null || true" >&2
  echo "  git rm --cached .env db.sqlite3 2>/dev/null || true" >&2
  echo "  # ... y vuelve a ejecutar este script." >&2
  if [[ "$FORCE" != true ]]; then
    die "Commit cancelado por seguridad (usa --force bajo tu responsabilidad)."
  fi
  echo "--force activo: se continúa BAJO TU RESPONSABILIDAD." >&2
fi

# ── 4. Permisos de ejecución en git + commit ─────────────────────────────────
echo "[4/5] Marcando scripts como ejecutables en git..."
git -C "$ROOT_DIR" update-index --chmod=+x \
  scripts/package_project.sh scripts/package_project.py \
  scripts/verify_repo.sh scripts/init_git_and_push.sh 2>/dev/null || true

COMMIT_MSG="chore: initial commit del monorepo OCPI Marcas Tesis v${VERSION}"
if git -C "$ROOT_DIR" diff --cached --quiet 2>/dev/null; then
  echo "      No hay cambios que commitear (repo ya commiteado)."
else
  if ! git -C "$ROOT_DIR" commit -m "$COMMIT_MSG"; then
    echo "" >&2
    die "git commit falló. Configura tu identidad:
  git config --global user.name  \"Tu Nombre\"
  git config --global user.email \"tu-correo@ejemplo.com\"
  y vuelve a ejecutar este script."
  fi
fi
git -C "$ROOT_DIR" branch -M main
echo "      Commit creado en la rama main."

# ── 5. Instrucciones de push (NO se ejecutan) ────────────────────────────────
echo ""
echo "[5/5] Listo. Para publicar en GitHub (revista y ejecuta TÚ estos comandos):"
echo ""
echo "  # Opción A — con GitHub CLI (crea el repo remoto privado y hace push):"
echo "  gh repo create ocpi-marcas-tesis --private --source=. --remote=origin --push"
echo ""
echo "  # Opción B — manual:"
echo "  git remote add origin https://github.com/USUARIO-PLACEHOLDER/ocpi-marcas-tesis.git"
echo "  git push -u origin main"
echo ""
echo "  # Tras el push, para crear el release empaquetado:"
echo "  git tag v${VERSION} && git push origin v${VERSION}   # (release.yml empaqueta y publica)"
echo ""
echo "Recordatorios:"
echo "  - NO publiques el repo público si contiene material de la OCPI sin"
echo "    autorización (ver LICENSE, nota institucional)."
echo "  - El repo NO debe contener .env ni datos personales (SECURITY.md)."
