# Capítulo 3. Materiales y métodos

> **Estado:** PLANTILLA — TODO(P0) pegar del PP3 y completar los cruces con
> el repo. Este capítulo responde "cómo se hizo y con qué".

## 3.1 Metodología de desarrollo de software

- TODO(P0): pegar del PP3 la metodología elegida y su justificación
  (incluye roles, iteraciones y entregables por fase).
- TODO(P0): mapear las fases de la metodología a los hitos del
  `CHANGELOG.md` raíz (backend 1.0.0 → 1.10.0, frontend 1.0.0 → 1.2.1).

## 3.2 Requerimientos del sistema

- Resumen de requerimientos funcionales y no funcionales.
- TODO(P0): pegar del PP3 los RF/RNF principales y dejar el listado completo
  en [`../anexos/A-anexo-requisitos.md`](../anexos/A-anexo-requisitos.md).
- Criterios de calidad operacionalizados (se prueban en el capítulo 5):
  - RNF03: panel de resumen agregado con consulta eficiente sobre grandes
    volúmenes (200k registros: 920 ms primera consulta / ~1.4 ms cacheada).
  - RNF seguridad: PII cifrada en reposo, auditoría append-only verificable.
  - RNF contrato: OpenAPI 3.1 sincronizado con los tipos del frontend.

## 3.3 Arquitectura y tecnologías

| Capa | Selección | Justificación (pegar del PP3 y ADR) |
|---|---|---|
| Monorepo | backend/ + frontend/ + docs/ | [`../decisiones-arquitectura/ADR-001-monorepo.md`](../decisiones-arquitectura/ADR-001-monorepo.md) |
| Backend | Django 5.2 + DRF 3.16 + PostgreSQL 16 + Celery + Redis | TODO(P0) justificación del PP3 |
| Motor IA | híbrido CNN + fonético + semántico + Niza, allowlist de modelos | ADR-006 y `backend/docs/REAL_AI_ENGINE.md` |
| Frontend | Next.js 16 + React 19 + TS strict + Tailwind 4 + shadcn/ui + TanStack Query v5 + Zustand + RHF/Zod | ADR-002 (adapter de API) |
| Calidad | pytest + cobertura + schemathesis + Vitest/RTL + jest-axe | §3.5 |

- TODO(P0): insertar el diagrama de arquitectura general
  (`docs/figuras/fig-XX-arquitectura-general.png`).

## 3.4 Diseño del experimento de evaluación empírica

Resumen operacional (el diseño completo, pre-registrado, está en
[`../benchmark/ANEXO_METODOLOGICO.md`](../benchmark/ANEXO_METODOLOGICO.md)):

- **Diseño**: dentro-sujeto pareado (cada examinador realiza 20 expedientes
  con el sistema y 20 sin él), contrabalanceo ABBA, sesiones separadas.
- **Participantes**: 3 examinadores de la OCPI (población disponible);
  estudio declarado como **piloto** (potencia limitada, enfoque de
  estimación con IC).
- **Muestra**: 40 expedientes históricos anonimizados, estratificados por
  clase Niza (top-5) y tipo de signo (denominativo/figurativo/mixto).
- **Gold standard**: consenso de 2 examinadores senior ajenos (κ ≥ 0.8).
- **Variables dependientes**: tiempo por expediente (log del sistema /
  cronómetro), tasa de error vs gold standard, tasa de aceptación de la
  propuesta IA (solo tratamiento); SUS y NASA-TLX abreviado.
- **Hipótesis**: H1 tiempo; H2 error (familia declarada, corrección de
  Bonferroni).

## 3.5 Estrategia de evaluación del software

1. **Verificación**: 259 tests backend sobre PostgreSQL 16 real (85.3%
   cobertura), suite frontend Vitest+RTL+jest-axe (cobertura ≥ 70% en
   dominio), carril SQLite de portabilidad.
2. **Validación de contrato**: `drf-spectacular --validate` + schemathesis
   contra la API real + `check_ts_contract.sh` (OpenAPI ↔ TypeScript).
3. **Validación con usuarios**: benchmark empírico (§3.4) + SUS.

## 3.6 Herramientas y entorno

TODO(P0): tabla del PP3 con versiones exactas (Python 3.12, Node/bun,
Docker 24+, PostgreSQL 16, Redis 7) y entorno institucional de ejecución.
