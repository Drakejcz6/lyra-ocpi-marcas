# INSTALL.md — Instalación end-to-end del monorepo

Guía reproducible para montar el proyecto completo en Linux, macOS o Windows
(vía **WSL2**, recomendado para scripts bash). Tiempo estimado: 30-45 minutos
la primera vez.

## 0. Requisitos previos

| Herramienta | Versión mínima | Verificar | Instalar |
|---|---|---|---|
| Python | 3.12 | `python3 --version` | gestor de paquetes del SO o pyenv |
| uv | 0.5+ | `uv --version` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Node | 20+ | `node --version` | (bun lo incluye) |
| bun | 1.1+ | `bun --version` | `curl -fsSL https://bun.sh/install \| bash` |
| Docker + Compose v2 | 24+ | `docker compose version` | Docker Desktop / engine |
| git | 2.40+ | `git --version` | gestor de paquetes del SO |
| make | cualquier | `make --version` | (Linux/macOS nativo; Windows: dentro de WSL2) |

> **Windows**: instala todo dentro de WSL2 (Ubuntu 24.04). Los scripts bash de
> `scripts/` y el `Makefile` asumen shell POSIX. `just` es una alternativa a
> `make` documentada en el Makefile pero no requerida.

## 1. Clonar

```bash
git clone https://github.com/USUARIO-PLACEHOLDER/ocpi-marcas-tesis.git
cd ocpi-marcas-tesis
bash scripts/verify_repo.sh   # exit 0 = estructura completa
```

## 2. Backend (Django 5.2 + DRF 3.16)

```bash
cd backend

# Opción recomendada (usa pyproject.toml + uv.lock, igual que CI):
uv sync --extra dev

# Alternativa con requirements clásicos (venv activado):
#   uv venv && source .venv/bin/activate
#   uv pip install -r requirements.txt && uv pip install -r requirements-dev.txt

cp .env.example .env    # revisa cada variable: están comentadas en el propio archivo
```

Verificación rápida del entorno Django:

```bash
uv run python manage.py check
```

## 3. Base de datos y servicios (Docker Compose)

```bash
docker compose up -d --build     # API + PostgreSQL 16 + Redis + nginx
docker compose ps                # todo debe estar "Up (healthy)"
```

Migraciones y datos de demostración (idempotentes):

```bash
uv run python manage.py migrate
uv run python manage.py seed_demo    # usuarios + expedientes sintéticos para probar la UI
```

> Sin Docker: cualquier PostgreSQL 16 + Redis 7 locales sirven; ajusta
> `DATABASE_URL`/`REDIS_URL` en `backend/.env` y ejecuta `migrate` igual.

## 4. Frontend (Next.js 16 + React 19)

```bash
cd ../frontend
bun install
cp .env.example .env.local
```

Conexión con el backend real (la SPA soporta dos modos vía el adapter de
`src/shared/api/index.ts`):

```bash
# En frontend/.env.local
NEXT_PUBLIC_USE_MOCKS=false      # false = HttpApiClient contra el backend Django
# (la base URL de la API se documenta junto a la variable en .env.example;
#  por defecto apunta al backend en http://localhost:8000/api/v1)
```

Arranque en desarrollo:

```bash
bun run dev     # http://localhost:3000 (hash router: #/login, #/exams, ...)
```

## 5. Verificación E2E (backend ↔ frontend conectados)

1. Con `docker compose up` + `seed_demo` y `bun run dev`: abre
   `http://localhost:3000/#/login`.
2. Entra con un usuario de `seed_demo` (credenciales documentadas en el
   output del comando y en `backend/.env.example`).
3. Comprueba: el **dashboard** carga métricas desde la API real (no el mock),
   la lista de **exámenes** muestra los expedientes sembrados y abrir un
   detalle muestra las pestañas con datos.
4. Contrato en vivo:

```bash
cd backend
sh scripts/run_schemathesis.sh     # fuzzing de la API real contra openapi.yaml
sh scripts/check_ts_contract.sh    # tipos TS == openapi.yaml (en monorepo: FRONTEND_DIR=../frontend)
```

## 6. Tests

```bash
# Backend — PostgreSQL 16 real (carril autoritativo, 259 tests, cobertura ≥ 80%)
cd backend
TEST_DATABASE_URL="postgres://ocpi:ocpi@localhost:5432/ocpi" uv run pytest -q -m "not slow"

# Backend — carril rápido de portabilidad (SQLite, opcional)
OCPI_TEST_SQLITE=1 uv run pytest -q -m "not slow"

# Frontend — Vitest + RTL + jest-axe (cobertura ≥ 70% en dominio)
cd ../frontend
bun run test
bun run test:coverage
```

## 7. Empaquetar el entregable

```bash
bash scripts/verify_repo.sh        # exit 0 antes de empaquetar
bash scripts/package_project.sh    # Linux/macOS/WSL2
python scripts/package_project.py  # Windows (sin WSL)
# → dist/OCPI-Marcas-Tesis-v{VERSION}-{YYYYMMDD}.zip + .sha256
```

## 8. Troubleshooting

| Síntoma | Causa probable | Solución |
|---|---|---|
| `pytest` falla creando la base de test | `TEST_DATABASE_URL` apunta a un rol sin permisos CREATEDB | usa el rol `ocpi` del compose (superusuario) como en CI |
| El frontend muestra datos falsos | `NEXT_PUBLIC_USE_MOCKS` sigue en `true` | ponlo en `false` y reinicia `bun run dev` |
| `check_ts_contract.sh` diverge | los tipos generados no coinciden con `openapi.yaml` | `sh scripts/check_ts_contract.sh --update` y commitea |
| Docker: puerto 5432/6379 ocupado | servicios locales en uso | cambia el mapeo de puertos en `docker-compose.yml` (no las variables internas) |
| Redis no disponible | celery/cache sin Redis | en dev el backend degrada a cache LocMem + Celery eager (ver `run_schemathesis.sh`); en producción revisa `REDIS_URL` |
| `spectacular --validate` falla | drift del schema | regenera con `uv run python manage.py spectacular --file openapi.yaml --fail-on-warn` y revisa el diff |
| Windows: `make` no existe | no estás en WSL2 | abre WSL2, o usa los comandos individuales de la sección `Makefile` a mano |
| Login rechazado tras seed | credenciales distintas a las documentadas | revisa el output de `seed_demo` (imprime usuarios creados) |

## 9. Siguiente paso

- Recorrido de la arquitectura: [`REPO_STRUCTURE.md`](REPO_STRUCTURE.md) y los
  [ADRs](docs/decisiones-arquitectura/README.md).
- Manual técnico del motor IA: [`backend/docs/REAL_AI_ENGINE.md`](backend/docs/REAL_AI_ENGINE.md).
- Para ejecutar el benchmark empírico: [`docs/benchmark/README.md`](docs/benchmark/README.md).
