# Manual de instalación

> **Estado:** PLANTILLA — la guía operativa viva y completa está en
> [`../../INSTALL.md`](../../INSTALL.md) (raíz del monorepo) y en el anexo D.
> Este manual institucional solo la complementa.

## 1. Escenarios soportados

- Desarrollo local (Linux/macOS/WSL2).
- Despliegue dockerizado institucional (`backend/docker-compose.yml`).
- Despliegue sin Docker (PostgreSQL/Redis administrados).

## 2. Pasos rápidos (remite a INSTALL.md)

```bash
# backend
cd backend && uv sync --extra dev && cp .env.example .env
uv run python manage.py migrate

# infraestructura
docker compose up -d --build

# frontend
cd ../frontend && bun install && cp .env.example .env.local
# NEXT_PUBLIC_USE_MOCKS=false  (API real)
bun run dev
```

## 3. Variables de entorno

- TODO(P0): tabla con cada variable de `backend/.env.example` y
  `frontend/.env.example`: nombre, propósito, valor por defecto, crítica sí/no.
  **No** documentar valores secretos reales.

## 4. Inicialización de datos

- Migraciones, `seed_demo` (datos sintéticos de demostración), carga
  inicial de clasificación Niza y glosario. TODO(P0): detalle del PP3.

## 5. Verificación post-instalación

- Checklist idéntico al anexo D §D.4 (check, compose ps, login E2E,
  schemathesis, verify_audit_chain).

## 6. Actualización de versión

- Nuevo `.zip` del paquete (SHA-256 verificado) → `docker compose up -d
  --build` → `migrate` → `check_ts_contract.sh` → smoke E2E.

## 7. Desinstalación / limpieza

- `make clean` (artefactos), `docker compose down` (volúmenes), borrado
  seguro de volúmenes con PII (TODO(P0): procedimiento institucional).
