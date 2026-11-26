# CHANGELOG — frontend OCPI

Formato: [Hallazgo/épica] — fecha (ISO-8601). Convención: los tipos del
contrato se versionan desde `backend/openapi.yaml` (fuente de verdad) y se
regeneran en `src/shared/types/generated.ts`.

## [1.2.1] — Anexo metodológico del benchmark empírico (documentación + scripts)

### Añadido (carpeta `docs/benchmark/`, sin cambios en el comportamiento de la app)
- `ANEXO_METODOLOGICO.md`: diseño experimental dentro-sujeto pareado con
  justificación literaria y cálculo de potencia verificado numéricamente
  (naive 96.8% vs 25-40% real tras corrección por agrupamiento ICC=0.2-0.3 →
  declaración explícita de estudio piloto con enfoque de estimación),
  selección estratificada por clase Niza × tipo de signo con aleatorización
  mecánica (semilla fija) y gold standard sellado (κ de Cohen ≥ 0.8),
  protocolo de 3 sesiones/examinador con contrabalanceo 2 AB + 1 BA, lavado
  ≥ 22 h, ITT/PP, checklist de validez (interna/externa/constructo/
  conclusión), riesgos con plan B y cronograma de 1 semana.
- `benchmark_analysis.py`: análisis ejecutable de punta a punta (carga con
  validación de esquema, descriptivos con IC de Wilson, Shapiro-Wilk sobre
  diferencias, t pareada/Wilcoxon con d_z bootstrap, McNemar exacto con g de
  Cohen, κ de Fleiss con IC bootstrap, aceptación IA + sobrediencia, matriz
  de confusión desduplicada por expediente, SUS (Bangor 2008), NASA-TLX
  abreviado, sensibilidad excluyendo al examinador menos experimentado,
  tabla de potencia) que exporta 13 tablas CSV+Markdown, 5 figuras PNG
  300 dpi y un informe resumen; `--gold` valida el gold standard el Día 1.
- CSVs de ejemplo ejecutables (`datos_ejemplo.csv` 36 mediciones,
  `sus_ejemplo.csv`, `tlx_ejemplo.csv`, `gold_ejemplo.csv`) y carpeta
  `resultados_demo/` con la evidencia de la corrida validada.
- `plantillas_capitulo.md`: tablas 1-8 en formato APA 7 listas para pegar,
  captions de las 5 figuras y esqueleto del capítulo con narrativa
  condicional (qué escribir según el IC), limitaciones obligatorias y
  checklist de integridad.
- `consentimiento_informado.md` (con cuestionario de caracterización) y
  `guion_examinador.md` (instrucciones literales neutrales, hoja de tiempos
  de control, hoja de respuesta, hoja de incidentes, debriefing).

## [1.2.0] — Suite de tests frontend (Vitest + RTL + jest-axe)

### Añadido (infraestructura y 134 tests)
- `vitest.config.ts`: jsdom + `globals` + alias `@/`; cobertura v8 con
  umbrales 70 % (statements/branches/functions/lines) por carpeta en
  `src/shared/ui`, `src/features/exams`, `src/features/auth` y
  `src/features/dashboard`; exclusiones (`generated.ts`, `src/mocks/`,
  `src/test/`, barriles `index.ts`, `*.test.*`).
- `src/test/setup.ts`: jest-dom para vitest, matcher `toHaveNoViolations`
  (jest-axe), mocks de `matchMedia`/`ResizeObserver`/`scrollIntoView` y de
  `next/navigation`, reloj del sistema fijo en `2025-06-15T14:30:00Z`,
  limpieza de RTL + auth store + tokens tras cada test.
- `src/test/types/jest-axe.d.ts`: tipos de `jest-axe` y aumento de
  `Assertion` de vitest.
- `src/test/helpers/render-with-providers.tsx`: `renderWithProviders`
  (QueryClient nuevo por test con `retry:false`/`gcTime:0`, hash router real,
  auth store sembrado configurable), `buildQueryClient` y `axeCheck`
  (render + axe-core filtrando violaciones serious/critical).
- `src/test/factories/index.ts`: fábricas tipadas del contrato real
  (`buildUser`, `buildLoginResponse`, `buildExamSummary`, `buildExamDetail`,
  `buildInterference`, `buildDraftDictamen`, `buildModelVersion`,
  `buildAuditEvent`, `buildDashboardSummary` y afines) con fecha fija.
- Tests: `score-badge` (umbrales 0/69/70/71/90/91/100 + aria-label por nivel),
  `bits` (ConfidenceBanner por umbral, TrendBadge, EmptyState, ErrorState),
  `data-table` (paginación manual, error, vacío), `normalize-error`
  (passthrough + mapeo status→ApiErrorCode vía interceptor real),
  `mock-client` (24 casos con estado fresco por test y timers falsos:
  auth, filtros/búsqueda/paginación/orden, decisiones + congelado 409,
  borrador, job DONE, retrain/rollback, lote parcial, dashboard coherente),
  `feedback-dialog` (9 casos: mín. 20 caracteres, notas corregidas, pending,
  role=alert), `documents-tab` (coherencia de fechas del poder + bounding
  boxes OCR), `exam-detail-page` (7 pestañas + flujo de análisis IA con
  progreso), `dictamen-tab` (generar/guardar/regenerar/aceptar con
  idempotencia), `exams-list-page` (debounce 400 ms, ordenamiento server,
  paginación manual), `login-page` (validaciones, error del backend,
  redirección por rol, pending), `auth/hooks` (logout siempre limpia, me),
  `exams/hooks` (13: queryKey, retry, polling 2 s con fake timers, stop al
  desmontar, idempotencia UUID v4, useDraft caché, feedback, resetDraft),
  `use-dashboard-summary` (5: shape, error+retry, vacío, staleTime 60 s,
  sin refocus) y `metrics-cards` (skeleton/vacío/error/duraciones).
- `src/test/a11y/accessibility.test.tsx`: axe-core sin violaciones
  serious/critical en Login, cola de exámenes, detalle (Resumen),
  DecisionDialog y dashboard.
- `src/test/README_TESTING.md`: guía completa (cómo correr, convenciones
  AAA, factories, qué se cubre y qué se valida manualmente en la defensa,
  explicación de por qué el sandbox original no incluía la suite).
- Scripts `test`, `test:watch` y `test:coverage` en `package.json`.

### Corregido (hallazgos de la propia suite)
- `src/shared/ui/bits.tsx`: `ToneBadge` ahora reenvía props (`role`,
  `aria-label`) y `ScoreBadge` expone `role="img"` + `aria-label` con la
  lectura del nivel de confianza ("Confianza baja — revisión obligatoria",
  etc.): el % visible por sí solo no comunicaba la política de revisión a
  lectores de pantalla.
- `src/features/exams/list/components/exams-list-page.tsx`: los encabezados
  ordenables nunca ordenaban (columnas de solo display sin `accessorFn` →
  TanStack `getCanSort()=false`); añadidos `accessorFn` a las cinco columnas
  de `SORTABLE_FIELDS`. El test de ordenamiento server-driven lo verifica.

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
