# Manual técnico

> **Estado:** PLANTILLA — TODO(P0) completar. Documentos técnicos de
> referencia ya existentes: `backend/docs/REAL_AI_ENGINE.md`,
> `backend/docs/DEPLOYMENT.md`, `backend/docs/APPS_AUDIT_DB_COMPAT.md`,
> ADRs en `docs/decisiones-arquitectura/`.

## 1. Visión general del sistema

- Componentes y flujos (referencia a `fig-XX-arquitectura-general.png`).

## 2. Backend

- Estructura por capas (views → services → selectors → models).
- Configuración por entornos (`config/settings/{base,dev,prod,test}.py`).
- Autenticación JWT, RBAC, throttling.
- Cifrado PII (`apps/common/crypto.py`) y rotación de clave.
- Auditoría en 4 capas y cadena append-only (`verify_audit_chain`).
- Idempotencia de lotes y bloqueos pesimistas (`apps/common/locks.py`).
- Tareas asíncronas Celery (cola, retención, `purge_*`).

## 3. Motor de IA

- Vías de análisis y fusión de puntajes; modelos registrados y allowlist
  (ADR-006); estados de versión; proceso de retraining y validación
  previa a ACTIVE.
- TODO(P0): parámetros/umbrales configurables y su efecto.

## 4. Contrato API

- `openapi.yaml` como fuente de verdad; envelope de errores
  `{code, message, details?}`; paginación `{count, next, previous, results}`;
  regeneración de tipos TS (`check_ts_contract.sh`); idempotency keys.
- TODO(P0): tabla de endpoints principales con propósito.

## 5. Frontend

- Arquitectura feature-based; adapter Mock/Http; TanStack Query v5
  (claves de query, invalidaciones); Zustand (auth/UI); RHF+Zod;
  convenciones de formato de fechas (`America/Havana`).

## 6. Base de datos

- PostgreSQL 16; migraciones; índices relevantes; política de retención
  (`retention.py`, `purge_old_*`).

## 7. Observabilidad y operación

- Logs por capa, health checks, métricas de rendimiento del dashboard,
  respaldos y restauración.

## 8. Guía de contribución técnica

- Remite a `CONTRIBUTING.md` (estándares ruff/black/mypy, eslint/tsc,
  Conventional Commits, contract check obligatorio).
