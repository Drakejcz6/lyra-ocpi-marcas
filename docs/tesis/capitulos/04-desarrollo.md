# Capítulo 4. Desarrollo de la solución

> **Estado:** PLANTILLA — TODO(P0) pegar del PP3; las referencias cruzadas
> al repo están listas. Regla: el capítulo explica QUÉ se construyó y por
> qué; el detalle operativo vive en los documentos enlazados.

## 4.1 Visión general de la solución

- TODO(P0): pegar del PP3 la descripción general e insertar el diagrama
  `fig-XX-arquitectura-general.png` (ver `docs/figuras/`).
- Estructura del monorepo y justificación:
  [`../decisiones-arquitectura/ADR-001-monorepo.md`](../decisiones-arquitectura/ADR-001-monorepo.md).

## 4.2 Backend (Django 5.2 + DRF 3.16)

- TODO(P0): pegar del PP3 el diseño del backend (arquitectura por capas:
  views → services → selectors → models) y su justificación.
- Módulos: tabla de las 18 apps con propósito — lista lista para pegar en
  `REPO_STRUCTURE.md` §"Desglose de backend/apps/".
- Decisiones clave de backend:
  - Auditoría en 4 capas append-only con cadena verificable:
    [`../decisiones-arquitectura/ADR-003-auditoria-4-capas.md`](../decisiones-arquitectura/ADR-003-auditoria-4-capas.md).
  - Idempotencia pesimista del procesamiento por lotes:
    [`../decisiones-arquitectura/ADR-004-idempotencia-pesimista.md`](../decisiones-arquitectura/ADR-004-idempotencia-pesimista.md).
  - PostgreSQL 16 real en tests (triggers y restricciones honestas):
    [`../decisiones-arquitectura/ADR-005-postgres-real-en-tests.md`](../decisiones-arquitectura/ADR-005-postgres-real-en-tests.md).
  - Cifrado de PII en reposo y rotación de clave (`backend/apps/common/crypto.py`,
    comando `rotate_pii_key`).
  - Throttling y RBAC (`backend/apps/common/throttling.py`, `accounts`).

## 4.3 Motor de IA híbrido

- TODO(P0): pegar del PP3 la descripción de cada componente y SUS pesos:
  similaridad **visual (CNN)**, **fonética**, **semántica** y **Niza/afinidad**.
  Detalle técnico de referencia: [`../../../backend/docs/REAL_AI_ENGINE.md`](../../../backend/docs/REAL_AI_ENGINE.md).
- TODO(P0): explicar el umbral de disparo de cada vía y la fusión de puntajes
  (ScoreBadge del frontend muestra el score compuesto).
- **Aprendizaje activo (bucle completo)**: feedback del examinador
  (`backend/apps/feedback`) → operaciones de reentrenamiento
  (`backend/apps/admin_ops`) → registro y despliegue seguro de versiones
  ACTIVE/SHADOW/ARCHIVED con rollback (`backend/apps/model_registry`) y
  **allowlist de modelos**:
  [`../decisiones-arquitectura/ADR-006-allowlist-ai-engine.md`](../decisiones-arquitectura/ADR-006-allowlist-ai-engine.md).
- **Human-in-the-loop**: la IA preselecciona interferencias; la decisión y el
  dictamen (`backend/apps/decisions`, `backend/apps/dictamen`) son siempre del
  examinador.

## 4.4 Frontend (Next.js 16 + React 19)

- TODO(P0): pegar del PP3 el diseño de UI y los wireframes definitivos
  (anexo B).
- Arquitectura feature-based (`src/features/...`) y **adapter de API** con
  dos implementaciones (`MockApiClient` / `HttpApiClient` según
  `NEXT_PUBLIC_USE_MOCKS`):
  [`../decisiones-arquitectura/ADR-002-adapter-api.md`](../decisiones-arquitectura/ADR-002-adapter-api.md).
- Estado: TanStack Query v5 (servidor), Zustand (auth/UI), RHF+Zod
  (formularios), tokens solo en memoria, RBAC en cliente
  (`src/shared/lib/rbac.ts`).
- Pantallas: login, dashboard (métricas desde `GET /exams` y
  `dashboard/summary`), lista y detalle de examen con pestañas
  (resumen/interferencias/Niza/distintividad/documentos/dictamen/feedback/
  auditoría), lotes, glosario, administración.

## 4.5 Seguridad, auditoría y trazabilidad

- TODO(P0): pegar del PP3 la sección de seguridad y ampliar con:
  auditoría en 4 capas (ADR-003), cifrado PII, throttling, cadena append-only
  verificable (`verify_audit_chain`) y visión desde la UI
  (pestaña Auditoría del detalle de examen).

## 4.6 Despliegue y operación

- TODO(P0): pegar del PP3 el esquema de despliegue (docker compose:
  API + PostgreSQL 16 + Redis + nginx; `backend/docs/DEPLOYMENT.md`).
- Manual de instalación institucional: `docs/manuales/manual-instalacion.md`
  y anexo D.

## 4.7 Gestión de la configuración

- Monorepo git con Conventional Commits (`CONTRIBUTING.md`), versiones
  sincronizadas (`VERSION` = `openapi.yaml#info.version`), CI en
  GitHub Actions (backend/frontend/contrato/CodeQL) y empaquetado
  reproducible (`scripts/package_project.sh` con SHA-256).
