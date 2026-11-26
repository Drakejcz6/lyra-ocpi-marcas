#!/usr/bin/env python3
"""package_project.py - Cross-platform reproducible packaging for the
OCPI / Marcas Tesis monorepo (Windows-friendly equivalent of
scripts/package_project.sh).

Usage:
    python scripts/package_project.py [--no-overwrite] [--exclude-tests]
                                      [--include-docs-only]

Flags:
    --no-overwrite        Fail if today's .zip already exists.
    --exclude-tests       Exclude test folders (lightweight delivery).
    --include-docs-only   Package docs/ only (+ README/LICENSE/CITATION/VERSION
                          so the package stays self-describing).

Output:
    dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip
    dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip.sha256

Design notes (must stay in sync with package_project.sh):
- Exclusions are applied while SELECTING files (os.walk pruning), equivalent
  to zip -x patterns but robust for huge directories.
- Extra exclusions without editing code: root `.package-exclude` file (one
  file/dir basename per line; '#' comments allowed).
- The "content SHA-256" is the hash of the MANIFEST: one line
  "{sha256}  {relative path}\n" per included file, sorted. UTF-8 byte order
  (LC_ALL=C) equals Python code-point order, so bash and Python produce the
  SAME manifest hash and can cross-verify each other.
- Idempotent: overwrites today's .zip unless --no-overwrite.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

# ── Exclusion sets (keep in sync with package_project.sh) ────────────────────
PRUNE_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".next", "dist",
    "build", "pgdata", "reports", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".idea", ".vscode", "htmlcov", "coverage", "staticfiles",
    "media", ".turbo",
}
EXCLUDE_TESTS_DIRS = {"tests", "test", "__tests__", "e2e", "cypress", "testing"}
EXCLUDE_FILE_NAMES = {
    ".DS_Store", "Thumbs.db", "desktop.ini", "db.sqlite3", ".coverage",
    "VERSION.txt",
}
EXCLUDE_FILE_SUFFIXES = (".pyc", ".pyo", ".log", ".sqlite3", ".sqlite", ".db",
                         ".zip", ".dump")
DOCS_ONLY_ROOT_FILES = ("README.md", "LICENSE", "CITATION.cff", "VERSION")


def is_secret_env(name: str) -> bool:
    """Exclude .env* secrets but keep .env.example templates."""
    if name == ".env":
        return True
    if name.startswith(".env.") and name != ".env.example":
        return True
    return False


def read_package_exclude(root: Path) -> set[str]:
    """Parse the optional root .package-exclude file (basenames)."""
    extra: set[str] = set()
    path = root / ".package-exclude"
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.split("#", 1)[0].strip()
            if line:
                extra.add(line)
    return extra


def collect_files(root: Path, *, exclude_tests: bool, docs_only: bool) -> list[str]:
    """Return the sorted list of relative (posix) paths to package."""
    extra = read_package_exclude(root)
    prune = set(PRUNE_DIRS) | extra
    if exclude_tests:
        prune |= EXCLUDE_TESTS_DIRS

    selected: list[str] = []

    def excluded_file(name: str) -> bool:
        return (
            name in EXCLUDE_FILE_NAMES
            or name.endswith(EXCLUDE_FILE_SUFFIXES)
            or is_secret_env(name)
        )

    if docs_only:
        docs_dir = root / "docs"
        if docs_dir.is_dir():
            for dirpath, dirnames, filenames in os.walk(docs_dir):
                dirnames[:] = [d for d in dirnames
                               if d not in prune and not excluded_file(d)]
                for fn in sorted(filenames):
                    if not excluded_file(fn) and not is_secret_env(fn):
                        rel = Path(dirpath, fn).relative_to(root)
                        selected.append(rel.as_posix())
        for name in DOCS_ONLY_ROOT_FILES:
            if (root / name).is_file():
                selected.append(name)
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            # Prune directories in place (top-down) exactly like find -prune.
            dirnames[:] = [d for d in dirnames
                           if d not in prune and not excluded_file(d)]
            dirnames.sort()
            for fn in sorted(filenames):
                if not excluded_file(fn) and not is_secret_env(fn):
                    rel = Path(dirpath, fn).relative_to(root)
                    selected.append(rel.as_posix())

    return sorted(set(selected))


def sha256_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path, files: list[str], tmp_dir: Path) -> str:
    """Manifest hash: sha256 over '{sha256}  {path}\n' lines (sorted input)."""
    manifest = tmp_dir / "manifest.sha"
    with manifest.open("w", encoding="utf-8", newline="\n") as fh:
        for rel in files:
            fh.write(f"{sha256_of_file(root / rel)}  {rel}\n")
    return sha256_of_file(manifest)


def git_commit(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except OSError:
        pass
    return "sin-repositorio"


def version_txt(version: str, iso: str, commit: str, n_files: int,
                mode: str, content_sha: str) -> str:
    platform = f"{os.uname().sysname} {os.uname().machine}" \
        if hasattr(os, "uname") else f"{sys.platform}"
    return (
        "OCPI · Marcas Tesis — Información de empaquetado\n"
        "================================================\n"
        f"Versión:                    {version}\n"
        f"Fecha de empaquetado (UTC): {iso}\n"
        f"Commit Git:                 {commit}\n"
        f"Plataforma de empaquetado:  {platform}\n"
        f"Archivos incluidos:         {n_files}\n"
        f"Modo de empaquetado:        {mode}\n"
        f"Generado por:               scripts/package_project.py\n"
        f"SHA-256 del contenido:      {content_sha}\n"
        "  (manifiesto: línea \"{sha256}  {ruta}\" por archivo incluido, orden "
        "LC_ALL=C;\n   equivalente a scripts/package_project.sh — "
        "verificación cruzada bash/python)\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Empaqueta el monorepo OCPI · Marcas Tesis en un .zip "
                    "reproducible (equivalente cross-platform del script bash).")
    parser.add_argument("--no-overwrite", action="store_true",
                        help="falla si el .zip de hoy ya existe")
    parser.add_argument("--exclude-tests", action="store_true",
                        help="excluye carpetas de tests (entrega ligera)")
    parser.add_argument("--include-docs-only", action="store_true",
                        help="empaqueta solo docs/ (+ README/LICENSE/CITATION/VERSION)")
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    root = script_dir.parent
    # Prefer git toplevel when available (same behavior as the bash script).
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=False)
        if out.returncode == 0 and out.stdout.strip():
            root = Path(out.stdout.strip())
    except OSError:
        pass

    version_file = root / "VERSION"
    if not version_file.is_file():
        print(f"[error] No existe {version_file}.", file=sys.stderr)
        return 1
    version = version_file.read_text(encoding="utf-8").strip()

    now = _dt.datetime.now(_dt.timezone.utc)
    zip_name = f"OCPI-Marcas-Tesis-v{version}-{now:%Y%m%d}.zip"
    dist_dir = root / "dist"
    dist_dir.mkdir(exist_ok=True)
    zip_path = dist_dir / zip_name

    if args.no_overwrite and zip_path.exists():
        print(f"[error] Ya existe {zip_path} (flag --no-overwrite).",
              file=sys.stderr)
        return 1
    if zip_path.exists():
        zip_path.unlink()
    sidecar = zip_path.with_suffix(zip_path.suffix + ".sha256")
    if sidecar.exists():
        sidecar.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        files = collect_files(root, exclude_tests=args.exclude_tests,
                              docs_only=args.include_docs_only)
        if not files:
            print("[error] La lista de archivos a empaquetar quedó vacía.",
                  file=sys.stderr)
            return 1

        content_sha = build_manifest(root, files, tmp_dir)
        mode = ("solo-docs" if args.include_docs_only
                else "sin-tests" if args.exclude_tests else "completo")
        iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        commit = git_commit(root)

        print(f"[1/4] Comprimiendo {len(files)} archivos (modo: {mode})...")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in files:
                zf.write(root / rel, arcname=rel)
            zf.writestr("VERSION.txt",
                        version_txt(version, iso, commit, len(files), mode,
                                    content_sha))

    zip_sha = sha256_of_file(zip_path)
    sidecar.write_text(f"{zip_sha}  {zip_name}\n", encoding="utf-8")

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"[2/4] .zip creado:   {zip_path}")
    print(f"[3/4] Tamaño:        {size_mb:.1f} MB ({len(files)} archivos)")
    print(f"[4/4] SHA-256:       {zip_sha}")
    print(f"      sidecar:       {sidecar}  "
          "(verificable: cd dist && sha256sum -c *.sha256)")
    print(f"      SHA-256 contenido (manifiesto): {content_sha}")
    print("Listo: paquete reproducible en dist/.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[abortado] Interrumpido por el usuario.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001 - clear CLI error, nonzero exit
        print(f"[error] {exc}", file=sys.stderr)
        sys.exit(1)
