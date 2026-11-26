# CHANGELOG — frontend OCPI

Formato: [Hallazgo/épica] — fecha (ISO-8601). Convención: los tipos del
contrato se versionan desde `backend/openapi.yaml` (fuente de verdad) y se
regeneran en `src/shared/types/generated.ts`.

## [1.1.0] — 2026-11-25 — Migración del panel a `GET /dashboard/summary` (cierre RNF03 en el sistema completo)

### Cambiado (eliminada la agregación en cliente sobre `/exams`)
- `src/features/dashboard/api/dashboard-api.ts` (nuevo): contrato `DashboardApi`
  (`getSummary()`), fábrica `createHttpDashboardApi(http)` (GET
  `/dashboard/summary` desenvolviendo el sobre `{data}`) y agregador puro
  `buildSummaryFromExams` con la semántica espejo de
  `apps/dashboard/selectors.py` (umbral <70, 12 semanas ISO rellenas, top 10
  clases con desempate clase asc, promedio solo sobre resueltos).
- `src/shared/api/api-client.ts`: `dashboard: DashboardApi` (import type desde
  el feature, sin dependencia de ejecución).
- `src/shared/api/http-client.ts`: sustituida la agregación histórica sobre
  `/exams?page=1&pageSize=200` por `createHttpDashboardApi(http)` — el panel
  emite UNA llamada HTTP (RNF03).
- `src/shared/api/mock-client.ts`: `dashboard.getSummary()` (~300 ms) delega
  en `buildSummaryFromExams` sobre el estado del mock; eliminado el tipo
  muerto `DashboardMetricsData`.
- `src/features/dashboard/hooks/use-dashboard-summary.ts` (nuevo; sustituye a
  `hooks.ts`): queryKey `["dashboard","summary"]`, `staleTime: 60_000`
  (coincide con el TTL Redis del backend) y `refetchOnWindowFocus: false`.
- `src/features/dashboard/components/`: `dashboard-page.tsx` reescrito
  (botón «Actualizar», «Actualizado: dd/MM/yyyy HH:mm» en America/Havana) y
  tres presentacionales nuevos: `metrics-cards.tsx` (skeleton/empty/error),
  `weekly-chart.tsx` (12 semanas, «sem 1…sem 12», tooltip en español) y
  `niza-breakdown.tsx` (barras proporcionales, vacío «Sin datos de
  clasificación»).
- `src/shared/api/query-keys.ts`: `dashboard.metrics` → `dashboard.summary`;
  invalidaciones conectadas en `features/exams/hooks.ts` (`useDecision` vía
  `invalidateExam`, `useStartAnalysis`) y `exam-detail-page.tsx` (job DONE).

### Eliminado (código muerto)
- `ApiClient.dashboard.metrics()` (interfaz y ambas implementaciones), tipo
  `DashboardMetrics` de `src/shared/types/index.ts`, hook `useDashboardMetrics`
  y `hooks.ts`; `src/shared/types/index.ts` ahora re-exporta los tipos del
  contrato desde `./dashboard`.

### Documentación
- `README.md`: nueva sección «Panel del examinador — GET /dashboard/summary
  (RNF03)» con cache 60 s dual (Redis backend + staleTime frontend), cifras
  medidas (920 ms primera / 1.4 ms cache, 200k registros) y guía de
  verificación E2E contra `seed_demo` con los comandos de contraste SQL.
