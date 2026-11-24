# Task 2-b — Frontend: Admin (Monitoreo, Versiones, Re-entrenamiento, Auditoría) y Usuarios (OCPI)

**Fecha:** 2025 (sesión actual)
**Agente:** frontend (Task ID: 2-b)

## Archivos escritos

1. `src/features/admin/schemas.ts` — CREADO (`retrainSchema` + `RetrainFormValues`)
2. `src/features/users/schemas.ts` — CREADO (`userFormSchema` + `UserFormValues`)
3. `src/features/admin/monitoring/components/monitoring-page.tsx` — SOBRESCRITO
4. `src/features/admin/model-versions/components/model-versions-page.tsx` — SOBRESCRITO
5. `src/features/admin/retraining/components/retraining-page.tsx` — SOBRESCRITO
6. `src/features/admin/audit/components/audit-logs-page.tsx` — SOBRESCRITO
7. `src/features/users/components/users-page.tsx` — SOBRESCRITO

No se tocaron otros archivos. No se instalaron dependencias.

## Resumen de implementación

### MonitoringPage (solo ADMIN, rol controlado por el router)
- `PageHeader` "Monitoreo del modelo" + icono Activity; acción derecha `text-xs muted` "Actualizado: {formatDateTime(generatedAt)}" solo si hay datos.
- Grid `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4` con 4 StatCards (`isLoading` del hook): Casos de baja confianza (ShieldAlert, danger, hint "<70%: exigen revisión humana"), Tiempo promedio (Clock, info, "X días"), Interferencias por examen (GitCompareArrows, warning), Tasa de aceptación (TrendingUp, success) — mes calculado dinámicamente de la última entrada de `acceptanceRate` con `Intl.DateTimeFormat('es-CU', { month: 'short' })` → "Tasa de aceptación (jun.)".
- SectionCard "Métricas por versión del modelo": LineChart Recharts (ResponsiveContainer 260) con Líneas Precisión #0d9488 / Sensibilidad (recall) #16a34a / F1 #d97706, CartesianGrid, XAxis version, YAxis domain [0.7,1] con tickFormatter %, Tooltip en % y Legend. Skeleton en carga; EmptyState si vacío.
- SectionCard "Tasa de aceptación de recomendaciones IA": BarChart (220) con Bar fill #0d9488 radius [4,4,0,0], XAxis `formatMonth`, YAxis domain [0,1] %.
- SectionCard "Indicadores de deriva (drift)": filas `rounded-lg border p-3` responsive sm:flex-row con métrica, `Valor: {v} {unit} · Umbral: {t} {unit}` y ToneBadge danger "Deriva detectada" / success "Estable" envueltos en `span role="status"` (ToneBadge no acepta props extra). Si hay flagged → Alert destructive `role="alert"` con el conteo y sugerencia de re-entrenamiento.
- Error global → ErrorState con onRetry (refetch).

### ModelVersionsPage
- DataTable modo cliente, datos ordenados `trainedAt` desc (useMemo), `hidePagination` si <= 10 filas, sin manualPagination.
- Columnas: Versión (font-mono font-medium), Entrenada (formatDate), Entrenada por, Precisión/Recall/F1 (ToneBadge info tabular-nums %), Estado (ToneBadge success/warning/neutral con MODEL_VERSION_LABELS), Notas (max-w-xs truncate + title), Acciones.
- Acciones: si status !== 'ACTIVE' → Button outline "Activar" (aria-label "Activar la versión {version}") que abre ConfirmDialog tone default con el texto de rollback exacto y `confirmLabel "Activar versión"` → `rollback.mutate(id, { onSettled: () => clear })`, `isPending` en diálogo. Si ACTIVE → span muted "En producción".
- Nota `role="note"` bajo la tabla sobre rollback/auditoría/solo Administrador.

### RetrainingPage
- Alert default `role="note"` (Info) con el texto de producción/aprendizaje activo.
- SectionCard "Iniciar re-entrenamiento": RHF + zodResolver(`retrainSchema`), Textarea "Motivo (opcional)" rows 3 placeholder "Ej: deriva detectada en clase 33", Button submit "Iniciar re-entrenamiento" (Play) deshabilitado con job activo o mutación pendiente. El submit valida (handleSubmit) y abre ConfirmDialog "¿Iniciar el re-entrenamiento?" (confirmLabel "Iniciar"); al confirmar muta `retrain.mutate(reason.trim() || undefined)` y `onSuccess` guarda `result.jobId` y cierra.
- SectionCard "Progreso del re-entrenamiento" (solo con jobId): Progress + ToneBadge En curso (warning)/Completado (success)/Fallido (danger), stage text-sm y porcentaje tabular-nums. Skeleton/ErrorState para los estados del query `useRetrainJob` (polling 2s del hook).
- useEffect de finalización: DONE → toast.success, `queryClient.invalidateQueries({ queryKey: ['admin','model-versions'] })`, reset del form y `setJobId(null)`; FAILED → toast.error(job.error) y `setJobId(null)`. El `setJobId` se difiere con `setTimeout(0)` + cleanup porque la regla `react-hooks/set-state-in-effect` del linter prohíbe setState síncrono en el cuerpo del efecto (mismo hallazgo que Task 2-a).
- SectionCard "Últimas versiones entrenadas": lista compacta `max-h-56 overflow-y-auto scrollbar-slim`, ordenada trainedAt desc, cada fila con version font-mono, ToneBadge de estado, formatDate y `P x% · R y% · F1 z%`.

### AuditLogsPage
- PageHeader "Auditoría del sistema" + icono ScrollText + ToneBadge neutral "Solo lectura" en acciones.
- Filtro por acción: Select accesible (Label htmlFor + aria-label) con "Todas las acciones" + las 16 opciones de `AUDIT_ACTION_LABELS`; al cambiar → `setPageIndex(0)` en el handler (sin useEffect) y `action` condicional a `useAuditLogs({ page: pageIndex+1, pageSize: 10, action })`.
- DataTable `manualPagination`: `pagination {pageIndex, pageSize: 10}`, `pageCount = Math.max(1, Math.ceil(count/10))`, `totalRows = count`, `placeholderData` previo del hook evita parpadeos.
- Columnas: Fecha (formatDateTime tabular-nums), Actor, Rol (ROLE_SHORT_LABELS ToneBadge neutral), Acción (label + ToneBadge: FEEDBACK_ACCEPTED/MODEL_ACTIVATED success, FEEDBACK_REJECTED/MODEL_ROLLBACK danger, FEEDBACK_CORRECTED warning, resto info), Expediente/Objetivo (font-mono text-xs), Detalles (max-w-sm truncate + title, "—" si vacío).
- emptyTitle "Sin eventos" / emptyDescription "Aún no hay acciones registradas con este filtro."

### UsersPage + schemas
- `userFormSchema` (zod): username min 3 + regex `^[a-zA-Z0-9._-]+$`, firstName/lastName min 2, email, role enum, password min 8 `.optional().or(z.literal(''))`, isActive boolean.
- PageHeader "Usuarios y roles" + icono UsersRound; Button "Nuevo usuario" (UserPlus, aria-label) abre Dialog.
- Búsqueda: Input type=search con icono Search (aria-label "Buscar usuarios") + `useDebounce(400)` → `useUsers(debounced)` ( devuelve `Paginated<User>`, se usa `data.results`).
- DataTable modo cliente. Columnas: Usuario (username font-mono + fullName font-medium), Correo, Rol (ADMIN violet / SUPERVISOR warning / EXAMINER info con ROLE_SHORT_LABELS), Activo (Switch que muta `update.mutate({id, isActive})`, aria-label por usuario, disabled si isSelf o isPending), Último acceso (formatDate | "Nunca"), Acciones (Pencil ghost icon → dialog edición; Trash2 ghost icon text-red-600 → ConfirmDialog danger "¿Eliminar el usuario {username}?" con texto de auditoría → `remove.mutate(id, { onSettled: clear })`).
- Autoprotección: `authUser = useAuthStore(s => s.user)`; si `u.id === authUser?.id` los botones quedan visibles pero `disabled` + `aria-disabled` + title "No puede modificar su propio usuario".
- UserFormDialog interno ({open, onOpenChange, user?}): RHF + zodResolver, reset en open vía useEffect (sin setState de React ahí, `form.reset` no dispara la regla); username disabled en edición; role Select (Examinador/Supervisor/Administrador); password type=password con placeholder "Dejar vacío para no cambiar" en edición; Switch "Cuenta activa" con FormDescription; submit `create.mutate({...values, password: values.password || undefined})` o `update.mutate({id, ...values, password}, { onSuccess: () => onOpenChange(false) })`; botón "Guardando…" con isPending; footer Cancelar/Guardar.
- Estados: isLoading → skeletons de DataTable; isError → ErrorState con onRetry; vacío → "Sin usuarios" / "Ajuste la búsqueda o cree el primer usuario."

## Convenciones cumplidas
- `'use client'` al inicio de todos los componentes; alias `@/`; TypeScript estricto sin `any`, sin `console.log`, sin emojis.
- Solo hooks de dominio (`useMonitoring`, `useModelVersions`, `useRollbackVersion`, `useRetrain`, `useRetrainJob`, `useAuditLogs`, `useUsers`, `useCreateUser/Update/Delete`); sin Axios ni endpoints directos.
- Fechas con `formatDate`/`formatDateTime`/`formatMonth` de `@/shared/lib/format` (America/Havana); textos en español de Cuba.
- Loading: Skeleton / skeletons de DataTable; error: ErrorState + onRetry; vacío: EmptyState. Badges solo con ToneBadge/ScoreBadge (sin indigo/blue).
- Listas largas con max-h + overflow-y-auto + `scrollbar-slim`; Cards p-4/p-6 y gap-4/6; grids responsive `grid-cols-1 → sm → lg`.
- Accesibilidad: aria-label en botones icónicos, role="alert"/"note"/"status" donde corresponde, labels/aria-labels en Selects e inputs, Switch con aria-label.
- Sin `min-h-screen` (AppLayout gestiona el layout/footer).

## Verificación
- `bunx tsc --noEmit` (filtrando examples/ y skills/): vacío, sin errores.
- `bunx eslint` sobre los 7 archivos del alcance: sin errores ni warnings. El `bun run lint` global aún reporta errores en archivos de OTROS agentes (src/app/AppRoot.tsx, src/features/exams/detail/components/exam-detail-page.tsx) y un warning de librería incompatible en src/shared/ui/data-table.tsx (fuera de mi alcance).

## Notas para otros agentes
- `scrollbar-slim` todavía NO está definida en `src/app/globals.css` (la usan DataTable y mis listas). Quien posea globals.css debe añadirla.
- `useUsers` retorna `Paginated<User>` (no `User[]`), usar `data.results`.
- Si el router necesita props, las páginas admin/users no las usan (query/estado interno).
