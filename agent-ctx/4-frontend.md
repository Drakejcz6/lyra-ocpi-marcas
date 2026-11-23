# Task 4 - Frontend: Batch + Glossary

## Archivos escritos (alcance completo, sin tocar otros)

1. `src/features/batch/schemas.ts` (CREADO)
   - Constantes `ACCEPTED_EXTENSIONS` (`.pdf .png .jpg .jpeg .webp`), `MAX_BATCH_FILES = 10`.
   - `batchFilesSchema` (zod: array de `File`, min 1 / max 10, mensajes en español).
   - `validateFiles(files)`: valida cantidad y extensiones; devuelve `{ ok, files }` o `{ ok: false, message }`.

2. `src/features/batch/components/batch-page.tsx` (SOBRESCRITO el placeholder)
   - PageHeader "Lotes de documentos" con icono `FileClock`.
   - Sección 1 Selección: label htmlFor="batch-files" como dropzone (drag & drop + click), input file `sr-only` accesible, foco visible (`focus-visible:outline...` + `has-[input:focus-visible]`), lista de archivos con tamaño humanizado (`formatFileSize` local B/KB/MB) y botón X con `aria-label="Quitar {name}"`; contador "N de 10 seleccionado(s)"; botón "Procesar lote" con estado "Encolando…"; valida con `validateFiles` antes de subir (toast.error y aborto si falla); dedupe por nombre+tamaño; al éxito fija `batchId` y limpia la selección.
   - Sección 2 Progreso (solo si `batchId`): Skeletons (barra + 3 filas) / ErrorState con reintentos / cabecera con ToneBadge de estado (PENDING/PROCESSING/COMPLETED/FAILED), "N de M procesado(s)", badge "{failed} con error"; `Progress` con aria-label; tabla shadcn con Documento (truncate), Estado (dot animate-pulse en PROCESSING), Confianza IA (`ScoreBadge`), Expediente generado (botón mono teal -> `navigate('/exams/{examId}')`) y Error (text-xs red, max-w-xs).
   - Toast único al terminar (useRef `notifiedBatchRef` por id de lote): success "Lote completado: X exitoso(s), Y con error." o error "El lote falló..."; invalida `queryKeys.batch.list` via queryClient.
   - Sección 3 Historial: Skeletons h-16 x3 / ErrorState / EmptyState "Sin lotes procesados aún"; lista `max-h-64 overflow-y-auto scrollbar-slim` con id mono, badge, `formatDateTime` (America/Havana), "processed/total · failed error(es)" y botón outline "Ver progreso".
   - Nota final `role="note"` sobre documentos ilegibles.

3. `src/features/glossary/components/glossary-page.tsx` (SOBRESCRITO el placeholder)
   - PageHeader "Glosario Niza" con `BookOpenText`.
   - Input grande (h-11, 44px target) con icono Search y `aria-label="Buscar en el glosario de Niza"`; `useDebounce(query, 400)` + `useNizaGlossary(term)`.
   - Estados: hint (<2 chars, role="status"), EmptyState inicial "Busque un término", Skeletons x4 h-14 (incluye espera de debounce), ErrorState con retry, EmptyState "Sin coincidencias" con `«{term}»`, y grid `md:grid-cols-2 max-h-[480px] overflow-y-auto scrollbar-slim` (tope 30 resultados) de Cards compactas (term + ToneBadge info "Clase N", classDescription, sinónimos).

## Contratos usados (no modificados)
- Hooks: `useBatchUpload/useBatchStatus/useBatches` (@/features/batch/hooks), `useNizaGlossary` (@/features/glossary/hooks), `useDebounce`, `navigate` (@/app/router/router).
- Tipos: `BatchStatus/BatchState/BatchItemState/NizaGlossaryItem` de `@/shared/types`.
- UI: `PageHeader/SectionCard/EmptyState/ErrorState/ToneBadge/ScoreBadge` (@/shared/ui/bits), shadcn Button/Table/Progress/Skeleton/Card/Input, sonner.

## Verificación
- `bunx tsc --noEmit` filtrado (excluyendo examples/skills): SIN errores en `src/features/batch/*` ni `src/features/glossary/*`. Nota: quedó 1 error ajeno a mi alcance en `src/features/admin/model-versions/components/model-versions-page.tsx` (ErrorState no importado; archivo de otro agente, en progreso en paralelo).
- `bun run lint`: 0 errores/warnings en mis 3 archivos (los 3 problemas reportados pertenecen a dashboard-hooks/data-table de otros agentes).

## Pendientes para otros agentes
- `scrollbar-slim` aún no está definida en `globals.css`; mis componentes ya la usan (requiere definición global, fuera de mi alcance).
