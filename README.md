# OCPI · Sistema de Examen Sustantivo de Marcas (Frontend)

Frontend de la **Oficina Cubana de la Propiedad Industrial (OCPI)** para el examen
sustantivo de marcas asistido por IA (aprendizaje activo + *Human-in-the-loop*).
Listo para conectarse a un backend **Django/DRF** que expone el modelo de IA en `/api/v1`.

> **Nota de plataforma:** el proyecto corre en un sandbox Next.js 16 (App Router) con una
> única ruta expuesta (`/`). El enrutado de la aplicación se resuelve en cliente con un
> **hash router** interno (`#/login`, `#/exams`, `#/exams/:id`, `#/admin/...`), lo que
> mantiene deep-links y navegación con atrás/adelante sin rutas extra en el servidor.
> Todo lo demás respeta el diseño solicitado (arquitectura feature-based, Adapter de API,
> TanStack Query, Zustand, RHF+Zod, axios, Recharts, sonner).

##_stack y arquitectura

- **React 19 + TypeScript (strict)** sobre Next.js 16 App Router.
- **Tailwind CSS 4 + shadcn/ui** (New York), iconos lucide-react, tema institucional teal.
- **TanStack Query v5** (estado servidor) · **Zustand** (auth/UI) · **react-hook-form + Zod**.
- **Axios** con interceptores (Bearer JWT + refresh en 401) · **Recharts** · **sonner**.
- Fechas `dd/MM/yyyy` en zona **America/Havana** (`@/shared/lib/format`, Intl + date-fns locale es).
- Sin `any`, sin `console.log`, tokens **solo en memoria** (nunca localStorage).

```
src/
  app/
    AppRoot.tsx            # raíz SPA: montaje, sesión, guardas por rol
    providers/             # ThemeProvider + QueryClientProvider
    router/                # hash router + registro de rutas RBAC
    layouts/               # AppLayout (sidebar/header/breadcrumbs/footer sticky)
  features/
    auth/                  # login, store JWT en memoria, schemas
    dashboard/             # resumen agregado (GET /dashboard/summary) + colas compactas
    exams/
      list/                # cola de exámenes (filtros/paginación/orden)
      detail/components/   # shell de pestañas + tabs:
      #   resumen | interferencias | niza | distintividad | documentos | dictamen | auditoría
      hooks/  schemas/     # TanStack Query + Zod
    batch/                 # lotes de hasta 10 PDF/imágenes con progreso
    glossary/              # glosario Niza con sugerencia de clase
    admin/                 # monitoreo, versiones, re-entrenamiento, auditoría
    users/                 # CRUD de usuarios (ADMIN)
  shared/
    api/                   # ApiClient interface · HttpApiClient (axios) · MockApiClient
    ui/                    # DataTable, badges, banners, estados, confirmación
    lib/                   # format (fechas), rbac, pdf (export mock), query-client
  components/ui/           # shadcn/ui
```

**Principios:** páginas solo orquestan; componentes no conocen endpoints; hooks
encapsulan fetching/mutaciones; schemas Zod validan formularios; manejo centralizado
de errores (`ApiError` + toasts + `ErrorState`/`EmptyState`/reintentos).

## Variables de entorno

| Original (Vite) | Implementada (Next) | Default | Descripción |
|---|---|---|---|
| `VITE_API_URL` | `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | Base del backend Django/DRF |
| `VITE_USE_MOCKS` | `NEXT_PUBLIC_USE_MOCKS` | `true` | `true` = MockApiClient (sin backend) |
| `VITE_APP_NAME` | `NEXT_PUBLIC_APP_NAME` | `OCPI · Marcas` | Nombre visible |

Copie `.env.example` a `.env.local` y ajuste.

## Cómo correr

```bash
bun install        # o pnpm install / npm install
bun run dev        # http://localhost:3000 (todas las "rutas" viven en /)
bun run lint       # ESLint
bunx tsc --noEmit  # verificación de tipos
```

## Cuentas de demostración (modo mocks)

| Usuario | Contraseña | Rol |
|---|---|---|
| `examinador` | `ocpi2025` | Examinador de Marcas |
| `supervisor` | `ocpi2025` | Supervisor / Jefe de Departamento |
| `admin` | `ocpi2025` | Administrador (aterriza en Monitoreo) |

## Conectar con Django/DRF

1. Pon `NEXT_PUBLIC_USE_MOCKS=false` y `NEXT_PUBLIC_API_URL=http://<host>:8000/api/v1`.
2. Implementa en Django el contrato REST ya tipado en `src/shared/types/index.ts` y
   `src/shared/api/api-client.ts`:

```
POST /auth/login {username,password} -> {access, refresh?, user}
POST /auth/refresh  POST /auth/logout   GET /me
GET  /exams?status=&page=&search=&nizaClass=      -> Paginated<ExamSummary>
GET  /dashboard/summary                           -> {data: DashboardSummary}
GET  /exams/{id}                                   -> ExamDetail
POST /exams/{id}/analysis -> {jobId}              GET /jobs/{jobId} -> JobStatus
GET  /exams/{id}/interferences | /niza-validation | /distinctiveness | /documents/power
POST /exams/{id}/draft    PATCH /exams/{id}/draft
POST /exams/{id}/decision {decision:"accept"|"correct"|"reject", justification?, correctedData?}
POST /exams/{id}/feedback {decision, justification, aiOutput, humanDecision}
GET  /exams/{id}/audit
GET  /glossary/niza?q=
POST /batch {files}  GET /batch/{batchId}
POST /admin/retrain  GET /admin/model-versions  POST /admin/model-versions/{id}/rollback
GET  /admin/monitoring  GET /admin/audit-logs?page=
GET/POST /users   PATCH/DELETE /users/{id}
```

Formato de error: `{code, message, details?}`. Paginación: `{count, next, previous, results}`.

3. **Sin tocar componentes**: si un endpoint aún no existe, mantén `USE_MOCKS=true`;
   los puntos no implementados quedan marcados con `TODO(backend)` en
   `src/shared/api/http-client.ts` (ej: exportación PDF server-side, multipart de lote).

## Cambiar mocks ↔ backend

El **patrón Adapter** decide en `src/shared/api/index.ts`:

```ts
instance = env.useMocks ? mockClient : createHttpApiClient();
```

Los mocks simulan latencia, JWT, jobs con progreso (análisis ~8 s, re-entrenamiento),
lotes, feedback de aprendizaje activo y auditoría. **MSW queda reemplazado por el
`MockApiClient`** (misma interfaz, sin proxy de red), si se desea MSW el contrato es idéntico.

## Panel del examinador — `GET /dashboard/summary` (RNF03)

El panel **ya no agrega en cliente**: consume el endpoint agregado del backend en una
sola llamada HTTP y elimina la iteración histórica sobre `GET /exams` (~2 000 peticiones
para 200 000 expedientes, inviable bajo RNF1/RNF03).

- **Contrato**: `{data: {totalPending, totalInAnalysis, totalLowConfidence,
  avgResolutionTimeSeconds, weeklySeries[12], byNizaClass[<=10], lastUpdated}}`
  (tipos en `src/shared/types/dashboard.ts`, generados desde `backend/openapi.yaml`).
- **Capas**: contrato `DashboardApi` + `buildSummaryFromExams` (agregador puro del mock,
  semántica espejo de `apps/dashboard/selectors.py`) en
  `src/features/dashboard/api/dashboard-api.ts`; hook `useDashboardSummary` en
  `src/features/dashboard/hooks/use-dashboard-summary.ts`; componentes presentacionales
  `metrics-cards.tsx` / `weekly-chart.tsx` / `niza-breakdown.tsx` (reciben datos por props,
  sin hooks).
- **Cache de 60 s en ambos lados** (coincidentes a propósito): backend Redis
  `dashboard:summary:v1` TTL 60 s invalidado al cambiar el estado de un examen; frontend
  TanStack Query `staleTime: 60_000` con `refetchOnWindowFocus: false`. Un refetch dentro
  de la ventana devuelve el mismo payload cacheado, así que no se repite la consulta.
- **Cifras medidas del backend** (PostgreSQL 16, 200 000 expedientes): **920 ms** la
  primera consulta (agregación en SQL) y **1.4 ms** con cache — coherente con RNF03.
- **Refresco**: botón «Actualizar» en el header (refetch manual, spinner mientras
  `isFetching`) e invalidación automática tras mutaciones que cambian estado
  (decisión del examinador, análisis iniciado, job completado) vía `queryKeys.dashboard.summary`.
- **Timestamp**: `lastUpdated` del servidor formateado «Actualizado: dd/MM/yyyy HH:mm» en
  `America/Havana` (`aria-live="polite"`).
- **Estado vacío**: si los cuatro indicadores valen 0 se muestra un `EmptyState`;
  la serie semanal vacía y el top de clases vacío tienen sus propios `EmptyState`.
- **Tablas compactas intactas**: «Casos que requieren atención» (`/exams` pageSize 8) y
  «Baja confianza» (`/exams?confidence=low` pageSize 5) siguen paginadas y SOLO listan
  casos; ningún agregado se calcula en cliente.

### Verificación E2E con backend real (`NEXT_PUBLIC_USE_MOCKS=false`)

1. `docker compose up -d` (backend) + `python manage.py seed_demo`; el comando imprime
   «Exámenes totales … por estado: …» al finalizar.
2. Login como examinador -> Panel: la pestaña Network debe mostrar **UNA** llamada a
   `/dashboard/summary` (no N llamadas a `/exams`); las únicas llamadas adicionales son
   las dos colas cortas (`pageSize=8` y `confidence=low&pageSize=5`).
3. Contrastar los 4 valores con la base (`python manage.py shell`):

```python
from apps.exams.models import Exam
Exam.objects.filter(status__in=["PENDING","QUEUED"]).count()      # Solicitudes pendientes
Exam.objects.filter(status="IN_ANALYSIS").count()                  # Análisis en proceso
Exam.objects.filter(ai_confidence__lt=70).exclude(ai_confidence=None).count()  # Baja confianza
```

4. Rendimiento con 200k registros: primera carga del panel < 2 s y < 100 ms con cache
   (visible en Network; servidor mide 920 ms / 1.4 ms en el endpoint).

## Reglas de negocio implementadas en UI

- La IA **nunca decide sola**: banner de recomendación + decisión humana obligatoria.
- Confianza **<70%** → «Revisión humana obligatoria» (rojo); **70-90%** ámbar; **>90%** verde
  con opción *opcional* de aprobación automática (nunca forzada, roles supervisor/admin).
- Corregir/rechazar exige **justificación ≥20 caracteres** (Zod).
- Re-entrenamiento y rollback **solo Administrador** (rollback con confirmación).
- Auditoría **solo lectura**; dictamen exportable a PDF (blob mock; backend en producción).
- Polling de jobs cada 2 s mientras corren (interfaz lista para WS/SSE).

## Accesibilidad

WCAG AA: foco visible, navegación por teclado en tablas/tabs, `aria-label`/`role` en
controles y alerts, `sr-only` para textos de apoyo, contraste AA en paleta teal/slate,
fechas y textos en español de Cuba.

## Pruebas frontend (Vitest + RTL)

La suite **existe y corre** en este entorno: 134 tests (unit + integración +
accesibilidad) en ~27 s (`bunx vitest run`) con **cero warnings de `act()`**.

```bash
bun run test             # una pasada
bun run test:watch       # vigilancia
bun run test:coverage    # umbrales de cobertura (falla si bajan de 70 %)
```

Cobertura verificada (umbral 70 % por carpeta, `vitest.config.ts`):
`src/features/auth` ≈100 %, `src/features/exams` ≈93 %,
`src/features/dashboard` ≈96 % en `api/hooks`, `src/shared/ui` ≈89 %.
Infraestructura en `src/test/` (setup con fecha fija `2025-06-15T14:30:00Z`,
helpers `renderWithProviders`/`axeCheck`, factories tipadas del contrato) y
guía completa — convenciones, factories, qué se cubre y qué se valida manualmente
— en [`src/test/README_TESTING.md`](./src/test/README_TESTING.md).

Cobertura destacada por área: `mock-client` (filtros/estado/paginación/`ordering`,
login válido/inválido/inactivo, decisiones accept-correct-reject con cambio de
estado y congelado 409 del borrador, feedback, job hasta DONE, retrain/rollback,
lote parcial con documento ilegible, shape de `/dashboard/summary` coherente con
`/exams`); `normalize-error` + interceptor HTTP (mapeo 401/403/404/409/5xx/red →
`ApiErrorCode` del contrato); `DecisionDialog` (justificación obligatoria ≥20
caracteres, spinner, `role=alert`); `useExams`/`useJobStatus` (queryKey por
filtros, polling 2 s con fake timers, stop al desmontar, `Idempotency-Key`
UUID v4); `useDashboardSummary` (`staleTime` 60 s, sin refetch en foco);
`DocumentsTab` (poder posterior a la solicitud → banner rojo, bounding boxes
OCR); `LoginPage` (redirección por rol EXAMINER/SUPERVISOR → `#/`, ADMIN →
`#/admin/monitoring`, submit deshabilitado); `jest-axe` sin violaciones
serious/critical en las 5 vistas críticas.

## Backend Django/DRF (implementación real del contrato)

El backend que cumple este contrato **ya está implementado y verificado** en
[`backend/`](./backend): Django 5 + DRF + Celery/Redis + PostgreSQL + OpenAPI 3.1,
con auditoría inmutable, motor de IA desacoplado (`StubAIEngine` determinista,
listo para `RealAIEngine`), PDF real con WeasyPrint y 140 tests (cobertura 84%
en apps críticas).

```bash
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
cp .env.example .env
.venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_demo
.venv/bin/python manage.py runserver      # http://localhost:8000/api/v1/health
```

Luego: `NEXT_PUBLIC_USE_MOCKS=false` + `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`
en el frontend (añade el origen a `CORS_ALLOWED_ORIGINS` del backend). Documentación
completa, reglas de negocio y despliegue con `docker compose` en
[`backend/README.md`](./backend/README.md) · [`backend/docs/DEPLOYMENT.md`](./backend/docs/DEPLOYMENT.md).
