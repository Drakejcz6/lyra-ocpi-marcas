# ADR-005: PostgreSQL 16 real como carril autoritativo de tests

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** backend (tests), CI (`.github/workflows/ci-backend.yml`)

## Contexto

La suite de tests valida comportamientos que dependen del motor de base de
datos: triggers append-only de auditoría (ADR-003), bloqueos pesimistas
(ADR-004), restricciones y tipos nativos. SQLite no implementa triggers
equivalentes ni `select_for_update` con la misma semántica: un suite sobre
SQLite "pasaría" sin probar la garantía que el sistema promete. La decisión
histórica del hallazgo 4 (`backend/docs/APPS_AUDIT_DB_COMPAT.md`) fijó
PostgreSQL 16 como carril AUTORITATIVO.

## Decisión

1. La suite completa corre contra **PostgreSQL 16 real** (service container
   en CI; pgserver/local en desarrollo) en cada push:
   `TEST_DATABASE_URL=postgres://... uv run pytest -q -m "not slow"`.
2. Se conserva un carril rápido **SQLite explícito** (`OCPI_TEST_SQLITE=1`)
   con las pruebas `postgres_only` saltadas, cuyo propósito es detectar
   regresiones de **portabilidad** del modelo de datos — no reemplaza al
   carril autoritativo.
3. La cobertura se evalúa en el carril PostgreSQL con gate ≥ 80% en CI.

## Consecuencias

**Positivas**
- Los tests prueban las garantías reales de producción (triggers, locks,
  restricciones), no una aproximación.
- Menos bugs "solo aparece en producción".
- Portabilidad sigue vigilada por el carril SQLite sin engañar a nadie.

**Negativas / costos**
- CI requiere service containers (más lento/fragile al inicio): mitigado
  con health checks del compose de CI.
- Desarrollo local necesita Docker o un PG local: documentado en
  `INSTALL.md`.

## Alternativas consideradas

- **SQLite para todo + tests de integración aparte**: descartada — divide
  la verdad; los defects escaparían por el carril rápido.
- **Testcontainers dinámico por test**: más lento que un service container
  compartido por corrida.
