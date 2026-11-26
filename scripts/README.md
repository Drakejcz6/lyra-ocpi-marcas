# scripts/ — Herramientas del monorepo

| Script | Qué hace | Plataforma |
|---|---|---|
| [`package_project.sh`](package_project.sh) | Empaqueta el monorepo en `dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip` + SHA-256 + manifiesto de contenido | Linux / macOS / WSL2 |
| [`package_project.py`](package_project.py) | Equivalente cross-platform del empaquetado (zipfile/hashlib) | Cualquiera con Python 3.12 (incl. Windows nativo) |
| [`verify_repo.sh`](verify_repo.sh) | Verifica archivos críticos del monorepo; exit 0 = listo para empaquetar | Linux / macOS / WSL2 / Git Bash |
| [`init_git_and_push.sh`](init_git_and_push.sh) | git init + primer commit + instrucciones de push (NO hace push) | Linux / macOS / WSL2 / Git Bash |

## Uso por plataforma

### Linux / macOS

```bash
bash scripts/verify_repo.sh
bash scripts/package_project.sh
```

### Windows

- **Recomendado (WSL2)**: los tres scripts bash funcionan tal cual dentro de
  WSL2 (Ubuntu).
- **Sin WSL**: usa el empaquetado Python —
  `python scripts\package_project.py --include-docs-only`
  (mismo resultado: el manifiesto SHA-256 de ambos scripts es idéntico y
  verificable entre sí).
- Git Bash: `verify_repo.sh` e `init_git_and_push.sh` funcionan; el
  empaquetado bash requiere `zip` (no incluido en Git Bash) → usa el .py.

## Flags de empaquetado (ambos scripts)

| Flag | Efecto |
|---|---|
| *(ninguna)* | empaqueta TODO el monorepo con las exclusiones estándar |
| `--no-overwrite` | falla si el .zip del día ya existe |
| `--exclude-tests` | excluye carpetas de tests (`tests`, `test`, `__tests__`, `e2e`, `cypress`, `testing`) — entrega ligera |
| `--include-docs-only` | solo `docs/` + `README.md` + `LICENSE` + `CITATION.cff` + `VERSION` (entrega de tesis al tutor) |

## Exclusiones estándar del .zip

`.git/`, `node_modules/`, `.venv/`, `venv/`, `__pycache__/`, `*.pyc`,
`.next/`, `dist/`, `build/`, `.env` (y `.env.*` salvo `.env.example`),
`db.sqlite3`/`*.sqlite*`/`*.db`, `*.log`, `pgdata/`, `reports/`, `media/`,
`staticfiles/`, `.DS_Store`, `Thumbs.db`, `*.zip` (anidados) y temporales.

### Exclusiones extra sin editar los scripts: `.package-exclude`

Archivo raíz opcional (una entrada por línea, `#` = comentario). Cada línea
es un **nombre de archivo o carpeta** excluido por basename en cualquier
nivel. Útil para excluir material local del entorno de autoría sin tocar el
código de los scripts.

## Qué garantiza el paquete

1. `VERSION.txt` en la raíz del .zip con: versión (`VERSION`), fecha
   ISO-8601 UTC, commit git, plataforma, nº de archivos, modo y
   **SHA-256 del manifiesto de contenido** (línea `{sha256}  {ruta}` por
   archivo, orden determinista).
2. Sidecar `dist/{zip}.sha256` compatible con
   `sha256sum -c` (`cd dist && sha256sum -c *.sha256`).
3. **Verificación cruzada**: el manifiesto del script bash y el del script
   Python son bit a bit idénticos (mismo algoritmo y orden) — un paquete
   generado en Linux y otro en Windows son comparables por su hash de
   contenido aunque los bytes del .zip difieran por el compresor.
4. Idempotente: sobrescribe el .zip del mismo día (o falla con
   `--no-overwrite`).

## Detalles de implementación

- Las exclusiones se aplican **al seleccionar** archivos (find `-prune` /
  `os.walk` pruning), no con `-x` de zip: no desciende a `node_modules/` o
  `.git/`, lo que evita escanear cientos de miles de archivos.
- La lista se ordena (`LC_ALL=C` / `sorted()`): el manifiesto es
  reproducible.
- `verify_repo.sh` acepta `BACKEND_DIR`/`FRONTEND_DIR` como variables de
  entorno para entornos con layout distinto
  (ej. `FRONTEND_DIR=. bash scripts/verify_repo.sh`).
