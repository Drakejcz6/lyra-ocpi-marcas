# Task 3-a: Tabs de Detalle de Examen (OCPI)

## Resumen
Implementación de los 5 tabs del detalle de examen para la app OCPI (Next.js 16 + TS strict + Tailwind 4 + shadcn/ui + TanStack Query v5). Se sobrescribieron los placeholders manteniendo exactamente las firmas consumidas por el shell `exam-detail-page.tsx` (no modificado).

## Archivos escritos (todos en `src/features/exams/detail/components/tabs/`)
1. `resumen-tab.tsx` — `ResumenTab({ exam })`: vista dividida `grid gap-6 lg:grid-cols-2`. Izquierda: Datos de la solicitud (`<dl>` + InfoRow: expediente mono, fecha, tipo de signo con ToneBadge, signo con img data-URI max-h-40, descripción, titular con líneas secundarias, representante o mensaje si no declara), Productos y servicios (ul max-h-48 scrollbar-slim con ToneBadge "Clase N"), Historial (ol timeline max-h-56, puntos bg-primary, EXAM_STATUS_LABELS + actor/note + formatDateTime). Derecha: SectionCard Recomendación de la IA (ConfidenceBanner con `roleCanAutoApprove` desde `useAuthStore`, fila Score global + StatusBadge + último análisis), grid sm:grid-cols-3 con mini-cards Interferencias/Niza/Distintividad (hooks `enabled: aiConfidence !== null`, Skeleton size-24, tonos danger/warning/success por umbrales 75/55 y niveles), notas del expediente, y EmptyState BrainCircuit si no hay análisis.
2. `interferences-tab.tsx` — `InterferencesTab({ examId, hasAnalysis })`: EmptyState si no hay análisis; 2 Skeletons h-40 en carga; ErrorState con refetch; header con ToneBadge "N resultados" + hint de umbral 75%; cards con nombre/titular/registro mono, badges Nacional/Internacional, ScoreBadge, etiqueta de riesgo (role="status", umbrales >=75/>=55), SIMILARITY_LABELS, explanation, y SectionCard interna de comparación visual (img con alt por marca registrada); EmptyState success CheckCircle2 si 0 resultados. Fallback EmptyState si ApiError NOT_FOUND.
3. `niza-tab.tsx` — `NizaTab({ examId, hasAnalysis })`: SectionCard resumen con summary + ScoreBadge overallConfidence + Alert default/destructive según allValid (role status/alert); tabla shadcn en div rounded-lg border overflow-x-auto scrollbar-slim (columnas Término, Clase actual, Clase sugerida warning+«revisar» si difiere, Confianza, Estado CheckCircle2/CircleAlert + sr-only, Observación max-w-md); filas reclasificadas con bg-amber-50/60 dark:bg-amber-950/30; nota al pie de la 10.ª edición de Niza.
4. `distinctiveness-tab.tsx` — `DistinctivenessTab({ examId, hasAnalysis })`: grid lg:grid-cols-3 (Nivel de distintividad con ToneBadge por nivel + ScoreBadge, Es genérica, Es descriptiva con CircleAlert rojo/CheckCircle2 verde); Alert destructive si isLackingDistinctiveness (role="alert"); SectionCards Evaluación del signo, Normativa aplicable (bloque muted font-medium) y Sugerencias del sistema (lista con CheckCircle2).
5. `documents-tab.tsx` — `DocumentsTab({ examId, exam })`: `usePowerValidation` siempre habilitado; grid lg:grid-cols-5 (3+2). Izquierda: SectionCard "Documento de poder — {documentName}" con Switch "Resaltar campos OCR" (default true, aria-label + Label asociado) + ScoreBadge ocrConfidence; contenedor relative con img documentUrl y bounding boxes absolutos en % (border dashed teal, etiqueta bg-teal-700, title + role="img" aria-label con confianza). Derecha: Campos detectados por OCR (InfoRow + formatDate, vigencia "No detectada"), Texto reconocido (pre max-h-48 scrollbar-slim), Validaciones (Alert verde "Documentación válida" role="status" si 0 issues; Alert destructive/ámbar por severidad role="alert") y nota UI adicional si powerDate > filedAt (Alert destructive "Coherencia de fechas" con formatDate(exam.filedAt)).

## Convenciones cumplidas
- `'use client'` + JSDoc en cada archivo; sin `any`, sin `console.log`, sin emojis; textos en español de Cuba.
- Solo hooks de `@/features/exams/hooks` (sin Axios); ApiError importado de `@/shared/api/api-error` con `instanceof` (sin cast a any) para detectar NOT_FOUND.
- Formatos con formatDate/formatDateTime de `@/shared/lib/format`.
- Loading=Skeleton, error=ErrorState, vacío=EmptyState de `@/shared/ui/bits`; listas largas con max-h + overflow-y-auto + scrollbar-slim; cards p-4/p-6, gap-4/6; grid-cols-1 móvil + lg:grid-cols-X desktop; sin min-h-screen ni headers de página.
- Accesibilidad: aria-label/aria-busy, alt en todas las img, role="alert"/"status" en avisos, sr-only en estados de tabla, foco visible por componentes shadcn.
- Sin indigo/blue (paleta teal/green/amber/red/purple existente).

## Verificación
- `bunx tsc --noEmit 2>&1 | rg -v "examples/|skills/"` → vacío (sin errores de tipos en todo el alcance).
- `bun run lint` → 0 errores/advertencias en los 5 archivos de este task (los errores reportados son preexistentes en `app/AppRoot.tsx`, `features/admin/retraining/.../retraining-page.tsx` y `features/exams/detail/components/exam-detail-page.tsx`, fuera de mi alcance; warning preexistente en `shared/ui/data-table.tsx`).

## Notas para siguientes agentes
- El shell `exam-detail-page.tsx` tiene un error lint preexistente (`react-hooks/set-state-in-effect` en el useEffect del job); si te toca corregirlo, la llamada a `setActiveJobId(null)` dentro del effect es la causa.
- La clase `scrollbar-slim` se usa en app-layout/data-table pero no está definida aún en `globals.css`; quien toque estilos globales debería añadirla.
- Firmas exportadas intactas: ResumenTab, InterferencesTab, NizaTab, DistinctivenessTab, DocumentsTab.
