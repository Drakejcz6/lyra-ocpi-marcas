# Anexo D. Manual de instalación institucional

> **Estado:** PLANTILLA — la guía técnica completa y actualizada vive en
> [`../../INSTALL.md`](../../INSTALL.md); este anexo la formaliza para la
> OCPI con los pasos del entorno institucional.

## D.1 Requisitos del nodo de despliegue

- TODO(P0): hardware mínimo del entorno OCPI (CPU/RAM/disco), SO soportado
  (Linux recomendado; Windows Server vía Docker), acceso a red.

## D.2 Software base

| Componente | Versión | Nota |
|---|---|---|
| Docker + Compose v2 | 24+ | motor de despliegue |
| Python | 3.12 | solo para tareas administrativas |
| PostgreSQL | 16 | via compose o servicio institucional |
| Redis | 7 | cache + colas Celery |

## D.3 Pasos de despliegue (resumen)

1. Obtener el paquete: `dist/OCPI-Marcas-Tesis-v{VERSION}-{fecha}.zip`
   (verificar SHA-256 con `dist/*.sha256`).
2. Descomprimir y seguir [`../../INSTALL.md`](../../INSTALL.md) §2-§4
   (backend `uv sync --extra dev` + `.env` + `docker compose up -d` +
   `migrate` + `seed_demo` opcional; frontend `bun install` + `.env.local`
   con `NEXT_PUBLIC_USE_MOCKS=false`).
3. TODO(P0): variaciones institucionales del PP3 (reverse proxy corporativo,
   certificados, cuenta de servicio de BD, respaldo).

## D.4 Verificación post-instalación

- [ ] `uv run python manage.py check` sin errores.
- [ ] `docker compose ps` — todos los servicios "Up (healthy)".
- [ ] Login E2E desde el frontend contra la API real.
- [ ] `sh scripts/run_schemathesis.sh` sin violaciones de contrato.
- [ ] `uv run python manage.py verify_audit_chain` — cadena íntegra.

## D.5 Operación y mantenimiento

- Respaldos de PostgreSQL (TODO(P0): política institucional del PP3).
- Rotación de clave PII: `uv run python manage.py rotate_pii_key`
  (ver `FAQ.md`).
- Actualización de versión: `git pull` / nuevo `.zip` → `docker compose up -d
  --build` → `migrate` → verificar contrato (`check_ts_contract.sh`).
- Monitoreo: panel admin (frontend) y logs de contenedores.

## D.6 Contingencias

TODO(P0): qué hacer si Redis cae (degradación a LocMem/eager documentada),
si falla la carga de modelos IA (allowlist/rollback — ADR-006),
restauración de respaldo, contacto de soporte (placeholders).
