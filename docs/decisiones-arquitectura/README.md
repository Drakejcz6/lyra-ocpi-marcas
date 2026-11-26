# ADRs — Decisiones de arquitectura

Registro de decisiones de arquitectura (Architecture Decision Records).
Formato: Contexto → Decisión → Consecuencias → Alternativas.

| ADR | Decisión | Estado |
|---|---|---|
| [ADR-001](ADR-001-monorepo.md) | Monorepo backend+frontend+docs | Aceptada |
| [ADR-002](ADR-002-adapter-api.md) | Adapter de API (Mock/Http) en el frontend | Aceptada |
| [ADR-003](ADR-003-auditoria-4-capas.md) | Auditoría en 4 capas append-only | Aceptada |
| [ADR-004](ADR-004-idempotencia-pesimista.md) | Idempotencia pesimista del procesamiento por lotes | Aceptada |
| [ADR-005](ADR-005-postgres-real-en-tests.md) | PostgreSQL 16 real en la suite de tests | Aceptada |
| [ADR-006](ADR-006-allowlist-ai-engine.md) | Allowlist de modelos en el motor IA | Aceptada |

## Reglas

- Una decisión significativa e irreversible-ish = un ADR numerado secuencial.
- Los ADR no se editan para cambiar su decisión: se marca `Sustituida por
  ADR-XXX` y se crea uno nuevo.
- Cada ADR se cita desde los capítulos 3-4 de la tesis cuando corresponda.
