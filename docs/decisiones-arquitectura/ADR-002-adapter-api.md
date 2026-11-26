# ADR-002: Adapter de API con implementaciones Mock y Http en el frontend

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** frontend (`frontend/src/shared/api/`)

## Contexto

El frontend debía desarrollarse y probarse sin depender de la disponibilidad
del backend Django (que evolucionaba en paralelo), y los tests unitarios de
componentes/hooks requerían respuestas deterministas y rápidas. Además, la
demo de la tesis debía funcionar sin infraestructura.

## Decisión

Patrón **Adapter**: una interfaz de cliente de API (`ApiClient`) con dos
implementaciones — `HttpApiClient` (axios + JWT con interceptor de refresh
en 401) y `MockApiClient` (datos deterministas en memoria). La selección es
una decisión de arranque controlada por la variable de entorno
`NEXT_PUBLIC_USE_MOCKS` (`src/shared/api/index.ts`). Ambas implementan la
misma superficie y devuelven los mismos tipos generados
(`src/shared/types/generated.ts` desde `openapi.yaml`).

## Consecuencias

**Positivas**
- Desarrollo frontend desacoplado: 100% de pantallas construibles antes de
  que existieran endpoints reales.
- Tests de Vitest/RTL deterministas y sin red (mock adapter inyectado por
  los helpers de render).
- Demo/difusión sin backend (mocks) y evaluación E2E real (`USE_MOCKS=false`).
- Un único contrato tipado compartido por ambas implementaciones.

**Negativas / costos**
- Riesgo de deriva mock ↔ backend real: mitigado por `ci-contract.yml`
  (openapi-typescript diff) y schemathesis contra la API real.
- Doble superficie que mantener: mitigado porque el mock reutiliza los
  tipos generados, no duplica contratos a mano.

## Alternativas consideradas

- **MSW (Mock Service Worker)**: interceptor de red elegante, pero añade
  dependencia y complejidad de setup; el adapter ya existía como requisito
  de arquitectura del TFG y cubre también el modo demo (no solo tests).
- **Storybook con handlers**: útil para visual, no resuelve el modo demo
  completo de la SPA.
