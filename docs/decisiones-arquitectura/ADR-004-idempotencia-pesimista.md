# ADR-004: Idempotencia pesimista del procesamiento por lotes

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** backend (`backend/apps/batch/`, `backend/apps/common/idempotency.py`, `locks.py`)

## Contexto

La carga masiva de expedientes (lotes) se procesa asíncronamente con Celery.
Los reintentos (por timeouts, reinicios de worker, o un usuario que
re-subes el mismo archivo) pueden duplicar expedientes o ejecutar análisis
dos veces, corrompiendo métricas y estado. Se requiere que re-enviar un
lote sea seguro ("idempotente") sin renunciar a la consistencia durante la
concurrencia.

## Decisión

Idempotencia **pesimista**:

1. **Clave de idempotencia** por operación (hash del contenido del lote +
   scope) almacenada en un modelo dedicado; una operación con la misma
   clave devuelve el resultado previo en vez de ejecutar de nuevo.
2. **Bloqueo pesimista** (`select_for_update`, `apps/common/locks.py`) al
   tomar la clave de idempotencia y los registros del lote: la primera
   transacción en reclamar la clave procesa; las demás esperan/observan.
3. Estados del lote explícitos (pendiente/procesando/completado/error) con
   transición única garantizada por la exclusión mutua.

Los tests lo cubren incluyendo concurrencia real
(`batch/tests/test_batch_idempotency.py`, `test_analysis_concurrency.py`
en exams, `common/tests/test_idempotency.py`).

## Consecuencias

**Positivas**
- Reenvío de lotes seguro: mismo archivo → mismo resultado (crítico para
  la operación OCPI y para el benchmark).
- Sin duplicados bajo concurrencia (workers múltiples / reintentos Celery).
- Métricas del dashboard no infladas por reprocesos.

**Negativas / costos**
- Los bloqueos pesimistas requieren PostgreSQL (row locks reales): otra
  razón para ADR-005.
- Ventanas de espera ante lotes gigantes concurrentes: mitigado con
  throttling (`common/throttling.py`) y límites por lote (testeados).

## Alternativas consideradas

- **Idempotencia optimista (unique constraint + catch de violación)**:
  más simple, pero permite carreras donde dos workers ejecutan el análisis
  completo antes de fallar el segundo — costo real de CPU/facturación de
  modelo; el pesimista evita el trabajo duplicado.
- **Outbox/estado final en Redis**: mezclar verdad de estado en Redis
  rompe la trazabilidad de auditoría y complica recuperación ante caída.
