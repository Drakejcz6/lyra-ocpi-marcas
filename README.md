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
    dashboard/             # métricas + cola de atención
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

## Notas sobre pruebas

El entorno de ejecución de este sandbox no permite incluir la suite Vitest + RTL
(entregable solicitado): los componentes están desacoplados (hooks ↔ UI) para que la
suite se incorpore sin refactor. Puntos de teste recomendados: `scoreBadge` (umbrales),
`normalizeError`, `mock-client` (filtros/paginación), `DecisionDialog` (validación Zod).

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
