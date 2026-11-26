# ADR-001: Monorepo para backend, frontend y documentación

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** estructura del repositorio

## Contexto

El TFG tiene tres productos acoplados: API Django/DRF con contrato OpenAPI,
SPA Next.js que consume ese contrato, y documentación de tesis (benchmark,
ADRs, capítulos) que referencia ambos. Con repos separados, cada cambio de
contrato exigía PRs sincronizados en dos repos y la documentación quedaba
fuera del control de versiones del código.

## Decisión

Un único repositorio (monorepo) con `backend/`, `frontend/` y `docs/` en la
raíz, CI por rutas (`.github/workflows/ci-*.yml` con `paths:`) y
empaquetado reproducible del conjunto (`scripts/package_project.sh`).

## Consecuencias

**Positivas**
- Cambios de contrato atómicos: serializer + openapi.yaml + tipos TS
  generados + ajustes de UI en un mismo commit/PR.
- `ci-contract.yml` valida la coherencia OpenAPI ↔ TypeScript en cada PR
  que toque el contrato.
- La tesis cita rutas estables del repo (ADRs, benchmark) dentro del mismo
  control de versiones.
- Versionado coordinado (`VERSION` raíz = `openapi.yaml#info.version`).

**Negativas / costos**
- El repositorio crece (historial de ambos subproyectos).
- CI necesita filtros por rutas para no correr todo en cada cambio.
- Clonado inicial más pesado.

**Neutras**
- Si los subproyectos se separaran a futuro, la historia git es particionable.

## Alternativas consideradas

- **Dos repos + repositorio de docs aparte**: descartada por el costo de
  sincronizar contrato y docs; el acoplamiento contrato-consumidor es el
  corazón del sistema.
- **Monorepo con tooling pesado (Nx/Turborepo)**: innecesario para 2
  subproyectos; los filtros por rutas de GitHub Actions cubren la necesidad.
