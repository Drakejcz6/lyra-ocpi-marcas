# Task 2-a — Frontend: Dashboard y Lista de Exámenes (OCPI)

**Fecha:** 2025 (sesión actual)
**Agente:** frontend (Task ID: 2-a)

## Archivos escritos

1. `src/features/dashboard/components/dashboard-page.tsx` — SOBRESCRITO
2. `src/features/dashboard/index.ts` — CREADO (barrel: `DashboardPage`, `useDashboardMetrics`)
3. `src/features/exams/list/components/exams-list-page.tsx` — SOBRESCRITO
4. `src/features/exams/list/index.ts` — CREADO (barrel: `ExamsListPage`)

## Resumen de implementación

### DashboardPage (Panel del examinador)
- `PageHeader` "Panel del examinador" con icono LayoutDashboard.
- 4 StatCards (pending / inAnalysis / lowConfidence / avgProcessingTimeDays con sufijo "días") con tones info/warning/danger/success e `isLoading` desde `useDashboardMetrics()`.
- SectionCard "Actividad de la semana": BarChart Recharts (ResponsiveContainer 240px, Bar `completados` #0d9488 y `nuevos` #d97706, Tooltip en español con estilos via CSS vars para dark mode, Legend). Skeleton mientras carga; EmptyState si no hay datos.
- SectionCard "Casos que requieren atención": `useExams({ ordering: '-filedAt', page: 1, pageSize: 8 })` + DataTable (hidePagination, onRowClick -> navigate('/exams/'+id)). Botón outline "Ver toda la cola" -> navigate('/exams').
- SectionCard "Baja confianza — revisión humana obligatoria": `useExams({ confidence: 'low', ordering: '-filedAt', page: 1, pageSize: 5 })` con columnas Expediente/Marca/Clase/Estado/Confianza/Asignado a y EmptyState amable ("Sin casos de baja confianza actualmente").
- `metrics.isError` -> ErrorState con onRetry (refetch). Columnas compactas compartidas vía `buildCompactColumns()` (sin duplicación).
- Si metrics falla, se muestra ErrorState en lugar de stats+gráfico; las tablas siguen visibles.

### ExamsListPage (Cola de exámenes)
- `PageHeader` "Cola de exámenes" con icono FileStack.
- SectionCard "Filtros" con grid `sm:grid-cols-2 lg:grid-cols-6`: búsqueda debounced (`useDebounce` 400ms), Estado (sentinelas 'ALL' por restricción de Radix Select con value=""), Clase Niza 1..45, Confianza IA ('all'|'high'|'medium'|'low'), fecha Desde (date input), botón ghost "Limpiar filtros" (RotateCcw) que resetea todo el estado local.
- DataTable con `manualPagination` + `manualSorting`: estado local `pagination {pageIndex, pageSize: 10}` y `sorting` (inicial `[{ id: 'filedAt', desc: true }]` para que la UI refleje el default `-filedAt`).
- `mapSortingToOrdering()`: sorting vacío/no permitido -> '-filedAt'; solo permite fileNumber, trademarkName, nizaClass, aiConfidence, filedAt.
- Params construidos con useMemo omitiendo filtros vacíos ('' / 'ALL' / 'all').
- `pageCount = Math.ceil(count / pageSize)`, `totalRows = count`; error -> mensaje "No se pudo cargar la cola de exámenes." + onRetry refetch; onRowClick -> navigate('/exams/' + id).
- Encabezados ordenables con componente `SortableHeader` accesible (botón + aria-label + ArrowUp/ArrowDown/ChevronsUpDown).
- Reset a página 1 en cada handler de filtro (NO en useEffect: la regla `react-hooks/set-state-in-effect` del linter lo prohíbe; llamar setState dentro de useEffect genera error de lint en este repo).

## Convenciones cumplidas
- `'use client'` al inicio de componentes; alias `@/`; sin `any`, sin console.log, sin emojis.
- Solo hooks (`useDashboardMetrics`, `useExams`), sin llamadas HTTP directas; navegación con `navigate()` de `@/app/router/router` (no `<a href>`).
- Fechas con `formatDate` de `@/shared/lib/format` (America/Havana).
- Badges de `@/shared/ui/bits` (StatusBadge, ScoreBadge con semáforo 70/90, ToneBadge); Skeleton/EmptyState/ErrorState para los tres estados.
- Sin `min-h-screen` (AppLayout gestiona el footer sticky); textos en español de Cuba; aria-labels en controles; responsive grid-cols-1 -> lg.

## Verificación
- `bunx tsc --noEmit` filtrado a `features/dashboard|features/exams/list`: **sin errores**.
  - Nota: queda 1 error pre-existente fuera de mi alcance en `src/features/admin/retraining/components/retraining-page.tsx` (importa `Skeleton` desde `@/shared/ui/bits`, que no lo exporta — lo debe corregir el agente de esa página o exponer Skeleton en bits).
- `bun run lint` filtrado a mis archivos: **limpio**. Issues restantes fuera de mi alcance: `src/app/AppRoot.tsx` (setState en effect), `retraining-page.tsx` (setState en effect), `exam-detail-page.tsx` (setState en effect), warning en `shared/ui/data-table.tsx` (react-compiler, archivo compartido entregado).

## Notas para otros agentes
- Los barriles `@/features/dashboard` y `@/features/exams/list` ya están disponibles si el router decide importarlos.
- Radix `SelectItem` NO acepta `value=""`: usar centinelas ('ALL').
- En este repo ESLint activa `react-hooks/set-state-in-effect`: no resetear estado derivado dentro de `useEffect`; hacerlo en los handlers.
- `scrollbar-slim` se usa por convención (app-layout/data-table) pero aún no tiene utilidad CSS definida en globals.css; el agente de estilos globales puede añadirla.
