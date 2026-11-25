# OCPI Backend — Sistema de Examen Sustantivo de Marcas

Backend Django 5 + DRF para la Oficina Cubana de la Propiedad Industrial (OCPI).
Implementa **1:1 el contrato REST** ya tipado en el frontend Next.js
(`src/shared/types/index.ts` y `src/shared/api/api-client.ts`) y expone un
motor de IA desacoplado (aprendizaje activo, Human-in-the-loop) con Celery +
Redis, auditoría inmutable y OpenAPI 3.1 como fuente de verdad.

- Contrato: `/api/v1` (JSON, camelCase automático), errores `{code, message, details?}`,
  paginación `{count, next, previous, results}` con `page`/`pageSize`.
- Docs interactivas: `http://localhost:8000/api/docs` · Schema: `/api/schema.yaml` · Health: `/api/v1/health`.

---

## 1. Arquitectura

Monolito modular (Service Layer + Selectors), 17 apps con responsabilidad única:

| App | Responsabilidad |
|---|---|
| `common` | Modelos base, PII cifrada (AES-256-GCM), errores, permisos por rol, paginación, jobs (polling), health |
| `accounts` | `User` (roles `EXAMINER/SUPERVISOR/ADMIN`), JWT (login/refresh/logout/me), CRUD `/users` |
| `audit` | `AuditEvent` con **cadena de hash SHA-256** verificable + bitácora global |
| `ai_engine` | Interfaz `AIEngine` + `StubAIEngine` determinista + registry (patrón Adapter) |
| `exams` | `Exam/Applicant/Representative/ExamProduct`, lista con filtros, detalle, análisis IA (job Celery) |
| `trademarks` | Registro de marcas de referencia (corpus para el motor real) |
| `interference` | Interferencias visuales/fonéticas/semánticas/conceptuales (ordenadas por score) |
| `niza` | Validación de productos/servicios contra la Clasificación de Niza |
| `distinctiveness` | Distintividad/descriptividad/genéricidad + normativa citada |
| `documents` | Validación de Poder (OCR + bounding boxes + regla de fechas) |
| `dictamen` | Borrador de dictamen (IA/humano, versiones) + **exportación PDF real (WeasyPrint)** |
| `decisions` | Human-in-the-loop: accept/correct/reject con reglas de negocio |
| `feedback` | Retroalimentación para re-entrenamiento + conteo pendiente + cron de 100 feedback |
| `admin_ops` | Re-entrenamiento manual/automático + monitoreo (métricas y deriva) |
| `model_registry` | Versiones del modelo + rollback con guardia de F1 (>5%) |
| `batch` | Procesamiento por lotes (multipart o JSON, ≤10 archivos) |
| `glossary` | Glosario Niza con búsqueda `?q=` |
| `dashboard` | **Agregación server-side del panel** (GET /dashboard/summary, cache Redis 60 s) |

**Principios:** las vistas solo orquestan HTTP; la lógica vive en `services.py`;
las consultas complejas en `selectors.py`; los serializers solo validan/serializan;
toda acción relevante genera `AuditEvent` en transacción atómica.

```
backend/
├── config/            # settings (base/dev/prod/test), urls, celery, wsgi/asgi
├── apps/              # 17 apps feature-based (models/serializers/views/urls/
│                      #   permissions/services/selectors/tasks/admin/tests)
├── scripts/           # run_schemathesis.sh · check_ts_contract.sh (contrato)
├── docs/              # REAL_AI_ENGINE.md · DEPLOYMENT.md
├── openapi.yaml/.json # OpenAPI 3.1 generado (fuente de verdad)
├── docker-compose.yml # db + redis + web + worker + beat (+ nginx opcional)
└── nginx/             # proxy inverso de ejemplo
```

## 2. Stack

Python 3.12 · Django 5.2 · DRF 3.16 · simplejwt (rotación + blacklist) ·
celery 5 + redis 7 · drf-spectacular (OpenAPI 3.1) · djangorestframework-camel-case ·
django-filter · PostgreSQL 16 (SQLite solo para pruebas) · WeasyPrint (PDF) ·
python-magic/libmagic (magic bytes de uploads) ·
argon2 · cryptography (AES-256-GCM) · pytest + factory_boy + freezegun ·
ruff + black + mypy. Gestor canónico: **uv** (alternativa pip documentada).

## 3. Puesta en marcha (local)

```bash
cd backend
# Opción uv (recomendada)
uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
# Opción pip
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

cp .env.example .env          # ajustar SECRET_KEY / DATABASE_URL / PII_ENCRYPTION_KEY
source .venv/bin/activate
python manage.py migrate
python manage.py seed_demo    # datos demo (usuarios, 20+ exámenes, versiones, glosario)
python manage.py runserver    # http://localhost:8000/api/v1/health
```

### Variables de entorno (`.env`, ver `.env.example`)

| Variable | Descripción |
|---|---|
| `SECRET_KEY` | Clave Django (obligatoria en prod). `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `DEBUG` | `true` solo desarrollo |
| `DATABASE_URL` | `postgres://ocpi:ocpi@localhost:5432/ocpi` (prod) · SQLite solo pruebas |
| `REDIS_URL` | Broker Celery y cache; vacío → LocMem + broker en memoria |
| `CELERY_TASK_ALWAYS_EAGER` | `true`: tareas inline (desarrollo sin worker) |
| `CORS_ALLOWED_ORIGINS` | Orígenes del frontend Next.js |
| `AI_ENGINE_CLASS` | Clase que implementa `AIEngine` (default: stub). **Solo se aceptan rutas en `AI_ENGINE_ALLOWLIST`** (allowlist anti-RCE, ver §11.1) |
| `AI_ENGINE_ALLOWLIST_OVERRIDE` | Override coma-separada de la allowlist del motor de IA — **solo desarrollo/pruebas** (se honra únicamente con `DEBUG=true`; en prod se ignora con warning). Ver §11.1 |
| `AI_STUB_LATENCY` | Latencia simulada del stub (segundos) |
| `NUM_PROXIES` | Proxies inversos entre cliente y Django (default 1 = nginx). Determina la identidad del throttling: con 1, DRF toma la ÚLTIMA entrada de `X-Forwarded-For` (la IP real que nginx observó, no spoofable). Si gunicorn se expone directo sin proxy, fijar `0` |
| `UPLOAD_MAX_MB` | Máximo de negocio por archivo subido (default 10). La lista blanca de formatos es fija: PDF/PNG/JPEG por magic bytes (§16.2) |
| `HEALTH_INTERNAL_TOKEN` | Token compartido para `GET /health/full` desde la red interna (nginx lo inyecta como `X-Internal-Health-Token` a los scrapers de monitoreo). Vacío = solo ADMIN. Ver §16.3 |
| `PII_ENCRYPTION_KEY` | Clave AES-256 (32 bytes b64) para PII en reposo (generación v1 / compatibilidad). `python -c "import os,base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"` |
| `PII_ENCRYPTION_KEY_CURRENT` / `PII_ENCRYPTION_KEY_PREVIOUS` / `PII_KEY_VERSION_CURRENT` | Keyring multi-versión de PII (hallazgo 5): clave vigente, clave anterior (N-1, solo convivencia) y generación vigente N. Procedimiento de rotación: DEPLOYMENT §4.4 |
| `APP_VERSION` / `ALLOWED_HOSTS` / `ADMIN_ALERT_EMAIL` | Metadatos y alertas |

> Nota: si `DATABASE_URL` ya existe en el shell (p. ej. sandbox con Prisma),
> prevalece sobre `.env`; sobrescríbala al invocar `manage.py`.

## 4. Docker (intranet OCPI)

```bash
cp .env.example .env               # en prod: SECRET_KEY, PII_ENCRYPTION_KEY, ALLOWED_HOSTS reales
docker compose up -d               # db + redis + web + worker + beat (healthcheck /api/v1/health)
docker compose --profile nginx up -d   # añade proxy nginx (puerto 80) con estáticos/media
docker compose exec web python manage.py seed_demo
```

`docker/entrypoint.sh` aplica migraciones y recopila estáticos en cada arranque.
TLS 1.3 se termina en el edge (nginx/traefik); Django refuerza HSTS/cookies/SSL redirect
(ver `config/settings/prod.py` y `docs/DEPLOYMENT.md`).

## 5. Tests y calidad

```bash
python -m pytest -q                                   # suite completa sobre PostgreSQL 16 REAL (pgserver embebido; 259 tests)
python -m pytest -q -m "not slow"                      # sin el test de rendimiento 200k
OCPI_TEST_SQLITE=1 python -m pytest -q                 # carril SQLite rápido (5 postgres_only se saltan; guardas de portabilidad activas)
TEST_DATABASE_URL=postgres://ocpi:ocpi@localhost:5432/ocpi python -m pytest -q   # PostgreSQL externa (docker compose up -d db)
python -m pytest -q -m postgres_only                   # solo pruebas vendor PostgreSQL (triggers append-only, ver §8)
python -m pytest -q apps/common/tests/test_db_portability.py   # guardas de portabilidad (corren en TODOS los carriles)
python -m pytest -q --cov=apps.accounts --cov=apps.exams --cov=apps.decisions \
  --cov=apps.feedback --cov=apps.admin_ops --cov=apps.model_registry \
  --cov=apps.audit --cov=apps.dashboard --cov-report=term-missing \
  --cov-fail-under=80   # gate ≥80% (CI, sobre PostgreSQL)
ruff check . && black --check . && mypy                # estilo + tipos
python manage.py spectacular --validate               # schema sin errores
```

Cobertura actual de las apps críticas: **85.3%** (gate 80%); la app `dashboard`
está al **100%**. Cada regla de negocio tiene su test (`business_rule` marker en
los casos clave). El test de rendimiento del dashboard corre dentro de la suite
marcado `@pytest.mark.slow` (200 000 registros: primera llamada <2 s, cache <100 ms;
excluido en CI por estabilidad de tiempos, igual que en los hallazgos previos).

### 5.1 Base de datos en tests (decisión del hallazgo 4)

**Los tests corren sobre la MISMA base de datos que producción.** El informe de
auditoría (docs/APPS_AUDIT_DB_COMPAT.md) certificó que el esquema es 100%
portable (0 ArrayField/HStoreField/GinIndex/contrib.postgres; 16 JSONField usados
solo como almacenamiento), así que no había nada que migrar: el riesgo real era
que SQLite valide MENOS que PostgreSQL (triggers append-only ausentes,
`select_for_update` no-op, collation distinta). Por eso:

| Carril | Comando | Qué valida |
|---|---|---|
| **PostgreSQL 16 real** (autoritativo, por defecto) | `pytest` | Suite completa + triggers del hallazgo 3 + locks de fila del hallazgo 2. Sin docker: pgserver embebido (pgdata `/tmp/ocpi-pgtest`) se arranca/reutiliza automáticamente |
| PostgreSQL externa (CI / intranet) | `TEST_DATABASE_URL=... pytest` | Idem, contra el service container `postgres:16` de CI o la BD de la intranet |
| SQLite rápido (explícito) | `OCPI_TEST_SQLITE=1 pytest` | Portabilidad del modelo; los tests `postgres_only` se saltan con justificación |

- La resolución del vendor vive en `config/__init__.py` (se ejecuta siempre
  antes de `config.settings.*`; sin efectos fuera de pytest: mypy y manage.py
  no arrancan PostgreSQL).
- Guardas de portabilidad ejecutables (`apps/common/tests/test_db_portability.py`):
  fallan si alguien reintroduce campos/índices de `django.contrib.postgres`,
  lookups JSON divergentes (`payload__contains`), o si la suite por defecto
  dejara de correr sobre PostgreSQL.
- Los tests que simulan al atacante de máximos privilegios (`test_audit_chain.py`)
  usan `session_replication_role = replica` (solo superusuario PG) y corren
  sobre PostgreSQL real en cada corrida.
- Limitaciones declaradas del carril SQLite (residuales, aceptadas): collation
  de LIKE/ORDER BY solo pliega ASCII, `select_for_update` no-op, triggers
  plpgsql no aplican. La suite PostgreSQL es la fuente de verdad; SQLite nunca.

## 6. Dashboard (agregación server-side, hallazgo de revisión cerrado)

El frontend declaraba "4 métricas, gráfico semanal, casos de atención y de baja
confianza", pero `GET /exams` devuelve `Paginated<ExamSummary>`: computar el
panel en el cliente sobre 200 000 expedientes exigiría ~2 000 llamadas HTTP
(violación de RNF1 y RNF03). El hallazgo se cerró con un endpoint agregado:

```
GET /api/v1/dashboard/summary        (IsAuthenticated + IsExaminerOrAbove)
→ {"data": {totalPending, totalInAnalysis, totalLowConfidence,
            avgResolutionTimeSeconds, weeklySeries[12], byNizaClass[≤10],
            lastUpdated}}
```

- **Todo en SQL** (`annotate/values/aggregate`): cero filas de examen llegan a
  Python; solo los cubos agregados (≤ 12 + 10 filas). 4 consultas en total.
- **Cache Redis 60 s** con key `dashboard:summary:v1`; invalidación por señal
  `post_save` de `Exam` + invalidación explícita al terminar `run_analysis`.
- **Rendimiento medido** (test `dashboard_performance_200k`, SQLite en memoria):
  primera llamada **920 ms**, segunda **1.4 ms** con cache (límites: 2 s / 100 ms).
- Definiciones de cada métrica y el sobre `{data: ...}` quedan en
  `openapi.yaml` (componentes `DashboardSummary`, `DashboardWeeklyPoint`,
  `DashboardNizaClassPoint`) y en el tipo TS `src/shared/types/dashboard.ts`
  del frontend (listo para el hook `useDashboardSummary`).

## 7. Concurrencia e idempotencia (hallazgo de revisión cerrado)

Reintentos de red y doble submit no duplican operaciones ni pierden decisiones:
cada endpoint crítico combina un mecanismo de base de datos (bloqueo pesimista
de fila) con un mecanismo de Redis (Idempotency-Key / candados SETNX), y toda
transición relevante audita en la misma transacción atómica.

| Endpoint | Mecanismo de concurrencia | Mecanismo de idempotencia | Errores esperados |
|---|---|---|---|
| `POST /exams/{id}/decision` | `transaction.atomic` + `select_for_update` sobre `Exam` + `UniqueConstraint unique_decision_per_exam` | Header **obligatorio** (`required=True`) | 400 `IDEMPOTENCY_KEY_REQUIRED`; 409 `IDEMPOTENCY_CONFLICT`; 409 `DECISION_ALREADY_TAKEN` |
| `POST /exams/{id}/feedback` | `transaction.atomic` + `select_for_update` sobre `Exam` | Header **obligatorio** | 400 `IDEMPOTENCY_KEY_REQUIRED`; 409 `IDEMPOTENCY_CONFLICT` |
| `POST /exams/{id}/analysis` | Candado SETNX `analysis:{exam_id}` (TTL 600 s) + `select_for_update` y re-chequeo de estado bajo lock | Header opcional (se honra si viaja) | 409 `ANALYSIS_IN_PROGRESS` |
| `POST /batch` | Worker reclama el lote con `select_for_update` (transición PROCESSING) | Header **obligatorio** | 400 `IDEMPOTENCY_KEY_REQUIRED`; 409 `IDEMPOTENCY_CONFLICT` |
| `POST /admin/model-versions/{id}/rollback` | `select_for_update` sobre versión objetivo + ACTIVE (orden fijo anti-deadlock) + restricción parcial `unique_active_model_version` | Header opcional | 409 `ALREADY_ACTIVE`; 409 `F1_DEGRADATION`; 409 `ROLLBACK_IN_PROGRESS` |
| `POST /admin/retrain` | Candado SETNX global `retrain` (TTL 2 h) + restricción parcial `unique_retrainjob_single_running` | Header opcional | 409 `RETRAIN_IN_PROGRESS` |

Cómo funciona la capa de idempotencia (`apps/common/idempotency.py`):

- El frontend genera un **UUID v4 por envío** (no por reintento de red) y lo
  manda en el header `Idempotency-Key` (`crypto.randomUUID()`; fallback RFC
  4122 para navegadores viejos). Los reintentos del transport reutilizan la
  misma clave.
- El backend guarda SHA-256 de `(scope, user_id, cuerpo canónico)` + la
  respuesta 2xx en Redis bajo `idempotency:{scope}:{key}` durante
  `IDEMPOTENCY_TTL_SECONDS` (default 86400).
- Misma clave + mismo cuerpo → **replay** de la respuesta original con el
  header `X-Idempotent-Replay: true` (sin re-ejecutar negocio).
- Misma clave + cuerpo distinto (o clave de otro usuario) → 409
  `IDEMPOTENCY_CONFLICT`.
- Clave ausente en los tres endpoints que la exigen → 400
  `IDEMPOTENCY_KEY_REQUIRED`.
- Redis caído → la operación se ejecuta sin idempotencia y se registra un
  warning (degradación controlada; nunca un 500 al cliente).
- Interruptor de emergencia: `IDEMPOTENCY_ENABLED=false` (env).

Los candados (`apps/common/locks.py`) son SETNX con TTL vía `cache.add`; si el
proceso dueño muere, el TTL libera el candado sin intervención manual. La suite
de concurrencia (threads + barrier, 22 tests en 5 archivos) corre verde de
forma estable (≥55 ejecuciones consecutivas en el entorno de pruebas).

## 8. Inmutabilidad de auditoría (hallazgo de revisión cerrado)

El `hash_chain` SHA-256 **detecta** manipulación, pero un admin de BD con acceso
directo podría `DELETE` + recomputar la cadena. La auditoría es ahora
**append-only en 4 capas** (defensa en profundidad; cada capa acota al atacante
o al accidente que la anterior no cubre):

| Capa | Mecanismo | Qué bloquea/detecta |
|---|---|---|
| 1. Datos | `hash_chain` SHA-256 encadenado + `verify_audit_chain` | CUALQUIER modificación de datos, incluso SQL crudo como superusuario |
| 2. ORM | `AuditEvent.save()` (pk existente) y `.delete()` lanzan `NotImplementedError` ANTES de tocar la BD | Accidentes de código Django (admin, fixtures, código futuro) en cualquier vendor |
| 3. BD | Triggers PostgreSQL `audit_event_no_update` / `audit_event_no_delete` (migración `0002_audit_append_only`) | UPDATE/DELETE directos con el rol de la app; error `audit_event is append-only (operation: ...)` |
| 4. Permisos | `REVOKE UPDATE, DELETE ON audit_auditevent FROM ocpi_app;` (DEPLOYMENT §4.2) | La capa definitiva si alguien dropeara los triggers |

- Migración **reversible** (`0002_audit_append_only`): el DDL del hallazgo
  (`prevent_audit_modification` + 2 triggers `BEFORE UPDATE/DELETE`) corre vía
  `RunPython` con vendor guard — en la suite SQLite es no-op y contra
  PostgreSQL emite exactamente el SQL especificado (`CREATE OR REPLACE
  TRIGGER` requiere PostgreSQL ≥ 14; prod usa 16).
- El FK `actor` pasó de `SET_NULL` a `PROTECT`: con triggers activos, un
  borrado físico de usuario dispararía un UPDATE sobre audit (cascada `SET
  NULL`) y moriría con el error del trigger; `PROTECT` lo impide a nivel ORM
  con el error correcto. El flujo soportado sigue siendo soft-delete
  (`accounts.services.deactivate_user`).
- `verify_audit_chain` (cron de integridad) ahora verifica TAMBIÉN los
  triggers vía `information_schema.triggers`:
  **exit 0** OK · **exit 1** cadena rota · **exit 2** triggers ausentes
  (manipulación del schema o migración sin aplicar).
- El FK protegido implica: ningún flujo de la app elimina usuarios
  físicamente; el borrado es lógico (`is_active=False`) y el admin de Django
  ya no puede eliminar un usuario con eventos de auditoría.

Verificación (la suite COMPLETA corre sobre PostgreSQL 16 real desde el
hallazgo 4 — pgserver embebido, sin servicios):

```bash
python -m pytest apps/audit -q    # 19/19 verdes sobre PG real (suite completa: 185)
```

Las pruebas de triggers llevan `@pytest.mark.postgres_only` y corren SIEMPRE
en la corrida por defecto (PostgreSQL real); solo el carril explícito
`OCPI_TEST_SQLITE=1` las salta (hook en `conftest.py`, decisión del hallazgo
4 en README §5.1). En PG real, los tests de manipulación de
`test_audit_chain.py` ejecutan el UPDATE con
`session_replication_role = replica` (solo superusuario): modelan al atacante
de máximos privilegios contra quien sigue protegiendo la capa 1 (hash chain).

## 9. Conexión con el frontend (Next.js ya construido)

El frontend tiene el mismo contrato; para pasar de mocks a Django real **sin tocar
componentes**:

```bash
# .env.local del frontend
NEXT_PUBLIC_USE_MOCKS=false
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

- CORS: añade el origen del frontend a `CORS_ALLOWED_ORIGINS` del backend.
- Login de demo (seed): `examinador1 / OcpiExamen#2025`, `supervisor1 / OcpiSupervisor#2025`,
  `admin1 / OcpiAdmin#2025`.
- Flujo verificado E2E: login por rol → cola de exámenes → análisis (job con progreso) →
  pestañas Interferencias/Niza/Distintividad/Documentación → dictamen (generar/editar/PDF) →
  decisión accept/correct/reject con justificación → feedback → auditoría →
  re-entrenamiento/rollback (admin) → lote → glosario.
- El dashboard del frontend conserva su comportamiento anterior (agrega desde
  `GET /exams`); el contrato del nuevo endpoint ya está listo en
  `shared/types/dashboard.ts` — migrarlo es solo añadir `useDashboardSummary`
  y apuntar `dashboard.metrics()` a `GET /dashboard/summary` (sin tocar componentes).

## 10. Reglas de negocio (backend, no solo UI)

| # | Regla | Implementación | Tests |
|---|---|---|---|
| 1 | Confianza <70% ⇒ revisión humana obligatoria; >90% opción opcional sin forzar | `exams/tasks.run_analysis` (flag `requires_human_review`), UI decide | `test_exams_analysis` |
| 2 | Corrección/rechazo exigen justificación ≥20 | `Decision` CheckConstraint + serializers | `test_decisions` |
| 3 | Re-entrenamiento automático cada 100 feedback; manual solo ADMIN | `feedback/tasks.check_pending_feedback` (beat) + `admin_ops` | `test_feedback`, `test_admin_ops` |
| 4 | Rollback/despliegue aborta si F1 cae >5% | `model_registry.services` + `admin_ops.tasks` | `test_admin_ops` |
| 5 | Poder anterior a la presentación; si no, inválido | `ai_engine/stub.ocr_power` + `documents` | `test_stub`, `test_dictamen` |
| 6 | Auditoría inmutable con hash_chain SHA-256 | `audit/services` + `verify_audit_chain` + triggers append-only (0002) | `test_audit_chain`, `test_audit_append_only` |
| 7 | Solo feedback `used_in_training=False` entra al batch; se marcan al completar | `admin_ops/tasks.retrain_model` | `test_feedback` |
| 8 | Aprendizaje activo: feedback negativo pesa 3x | `ai_engine/stub.sampling_weight` (placeholder documentado) | `test_stub` |
| 9 | Sin decisión si el análisis no está completo (409 `ANALYSIS_INCOMPLETE`) | `decisions.services` | `test_decisions` |
| 10 | Sin dictamen aprobatorio si el poder es inválido (409 `POWER_INVALID`) | `decisions.services` + `dictamen.services.export_pdf` | `test_decisions`, `test_dictamen` |

## 11. Integrar el modelo de IA real

`AI_ENGINE_CLASS` apunta a cualquier clase que implemente
`apps.ai_engine.interfaces.AIEngine` (5 métodos + DTOs). Guía completa para el
equipo de ML: **docs/REAL_AI_ENGINE.md**. No se toca DRF.

### 11.1 Seguridad de `AI_ENGINE_CLASS` (allowlist anti-RCE)

`get_ai_engine()` instancia la clase por `import_string`, y **importar una ruta
ejecuta su código de módulo**: sin control, un `.env` comprometido podría apuntar
`AI_ENGINE_CLASS=os.system` y ejecutar código arbitrario en el worker Celery o
en gunicorn. Mitigación en 4 capas (`apps/ai_engine/registry.py`):

| Capa | Mecanismo | Qué bloquea |
|---|---|---|
| 1. Allowlist antes del import | `AI_ENGINE_ALLOWLIST = frozenset({"apps.ai_engine.stub.StubAIEngine", "apps.ai_engine.real.RealAIEngine"})` | `get_ai_engine()` valida la ruta **ANTES** de `import_string`: una ruta no registrada **jamás se importa** (error `ImproperlyConfigured` con la lista permitida) |
| 2. Override solo en dev/pruebas | `AI_ENGINE_ALLOWLIST_OVERRIDE` (env, coma-separada) se suma a la allowlist **solo con `DEBUG=true`** | En prod (`DEBUG` es `False` hardcodeado en `config/settings/prod.py`) el override se **ignora con warning**: quien comprometa el `.env` no puede abrirse una segunda puerta por env var |
| 3. Fail-fast de producción | `config/settings/prod.py` valida al cargar settings | Un `.env` manipulado no arranca el worker/gunicorn: el despliegue falla en el boot, no en el primer análisis |
| 4. Validación de interfaz | `isinstance(engine, AIEngine)` tras el import | Rutas permitidas que no implementen la ABC (defensa en profundidad) |

- **Para producción la extensión es por código, no por entorno**: el PR de
  integración del motor real registra la clase en `AI_ENGINE_ALLOWLIST`
  (paso previo documentado en `docs/REAL_AI_ENGINE.md` §2).
- `AI_ENGINE_ALLOWLIST_OVERRIDE` existe **solo para dobles del motor en la
  suite de pruebas y prototipos locales** (`DEBUG=true`): nunca usarla como
  mecanismo de despliegue.
- Los permisos del `.env` (lectura 600, dueño root) son la capa preventiva
  complementaria: ver `docs/DEPLOYMENT.md` §4.5 y el warning del
  `docker/entrypoint.sh` cuando en prod el archivo tiene permisos laxos.

## 12. OpenAPI y verificación de contrato (frontend↔backend)

```bash
python manage.py spectacular --validate               # gate CI (SINTAXIS del schema)
python manage.py spectacular --file openapi.yaml      # regenerar (commit al repo)
python manage.py spectacular --format openapi-json --file openapi.json
npx @redocly/cli lint openapi.yaml                    # opcional
```

`openapi.yaml` (OAS **3.1.0**, seguridad `jwtAuth`) está versionado en el repo
como fuente de verdad del contrato compartido con el frontend.

### 12.1 Contrato frontend↔backend: openapi.yaml es la fuente de verdad

`--validate` comprueba sintaxis, no comportamiento. El hueco de "contrato
divergente" se cierra con tres verificaciones que el CI ejecuta en cada
push/PR y en el nightly (job `schemathesis`):

```
serializers/views/urls ──(spectacular)──► openapi.yaml (fuente de verdad)
                                             │
        ┌────────────────────────────────────┼─────────────────────────────┐
        ▼                                    ▼                             ▼
test_openapi_is_up_to_date          schemathesis (API real)       openapi-typescript
(pytest: regenerado == committed;   (fuzzing 5xx/4xx/headers/     → src/shared/types/
 el meta-test falla si alguien       schema/auth; --stateful=links  generated.ts (diff
 edita el contrato sin regenerar)    encadena flujos con recursos   vs committed)
                                     reales; exclusión login/batch)
```

**Flujo al cambiar un endpoint** (CI bloquea el merge si un paso falta):

1. Cambia `serializers.py`/`views.py`/`urls.py` → regenera el schema:
   `python manage.py spectacular --settings config.settings.test --file openapi.yaml`
   (el meta-test `test_openapi_is_up_to_date` lo exige).
2. Regenera los tipos TS del frontend:
   `sh backend/scripts/check_ts_contract.sh --update` (diff CI: exit 1 con
   "contrato desincronizado; regenera y commitea" si difiere del committed).
3. Corre el contract testing local (reproducible, sin docker):
   `sh backend/scripts/run_schemathesis.sh` — levanta un servidor efímero con
   `DEBUG=false`, migra + `seed_demo`, obtiene un JWT de un usuario seed y
   fuzzing la API real contra `openapi.yaml` (schemathesis `--checks all`,
   `--stateful=links`, exclusión de `/auth/login` y `/batch`; JUnit en
   `reports/`, exit 1 ante 5xx o violación de schema).

Qué verificó schemathesis al cerrar este hallazgo (bugs reales corregidos a
partir de sus fallos): el schema documentaba propiedades snake_case mientras la
API responde camelCase (hook `postprocess_camel_case_properties`), el envelope
de error global no estaba plasmado (`ContractAutoSchema`: 400/401/403/404/429 →
componente `ApiError`; 409 por endpoint), `POST /draft` devolvía 201 sin
documentarlo, el `message` de los 401 de refresh era un objeto en vez de
string, los 404 del resolver de URLs salían en HTML (handlers JSON en
`config/urls.py`) y el segundo re-entrenamiento tras un despliegue abortado
provocaba un 500 por colisión de semver.

## 13. Comandos de gestión

| Comando | Uso |
|---|---|
| `seed_demo` | Datos demo completos (idempotente; `--force` recrea) |
| `verify_audit_chain` | Verifica la auditoría (exit 0 OK; exit 1 cadena rota; exit 2 triggers append-only ausentes; útil para cron) |
| `rotate_pii_key` | Rotación segura de la clave PII (`--new-key` b64 32B, `--dry-run`, `--batch-size`): re-cifra todas las columnas cifradas por batches atómicos, keyring multi-versión; NO toca el `.env` (procedimiento en DEPLOYMENT §4.4) |

## 14. TODO(backend) documentados

- `apps/ai_engine/stub.py`: placeholder determinista del fine-tuning (el equipo ML lo reemplaza).
- `apps/trademarks`: registro de referencia sin endpoints (contrato del frontend no lo exige).
- PDF: si WeasyPrint no está instalado en el host, `GET /exams/{id}/draft/pdf` responde 501 con
  mensaje claro (en Docker sí está incluido).

## 15. Criterios de aceptación

- [x] `pytest` verde sobre **PostgreSQL 16 real** por defecto (259 tests = 202 + 12 de throttling + 17 de magic bytes + 15 de health checks + migración del validador, incluidos los 5 `postgres_only`) y carril SQLite rápido explícito (`OCPI_TEST_SQLITE=1`); cobertura ≥80% en apps críticas.
- [x] Verificación de contrato (§12.1): `schemathesis run` verde (48 passed: 0 5xx, 0 códigos/contenidos no documentados, 0 auth ignorada) contra la API real con `--stateful=links`; meta-test `test_openapi_is_up_to_date` verde; `check_ts_contract.sh` verde con `src/shared/types/generated.ts` committeado; CI job `schemathesis` (PostgreSQL 16 + Redis 7 reales) en cada push/PR y nightly.
- [x] Allowlist anti-RCE para `AI_ENGINE_CLASS` (§11.1): ruta fuera de `AI_ENGINE_ALLOWLIST` → `ImproperlyConfigured` SIN importar (5 tests, incluido el override ignorado en prod-like); fail-fast verificado en `config.settings.prod` (os.system no arranca; stub sí).
- [x] Rate limiting documentado y testado (§16.1): límites con justificación por scope, scopes aplicados a login/refresh/batch/retrain/rollback + carve-outs `jobs` y GET /batch; 12 tests (429 a partir del límite, 429 no crea jobs, 403 no consume cuota, polling sin agotar `user`).
- [x] Uploads con magic bytes (§16.2): EXE disfrazado de PDF, PNG renombrado, MIME mentiroso, corrupto, vacío y oversize rechazados (17 tests); `400 INVALID_FILE_TYPE` plasmado en openapi.yaml y `ApiErrorCode` del frontend (aditivo).
- [x] Health checks profundos (§16.3): `/health/db`, `/health/redis`, `/health/celery` responden 200/503 con latencia y detalle; `/health/full` agrega (503 honesto si Redis no está configurado) y exige ADMIN o token interno; healthchecks del compose: web→/health/db, worker→`celery inspect ping`, beat→PID file (15 tests).
- [x] Hallazgo 4 cerrado: informe docs/APPS_AUDIT_DB_COMPAT.md (0 features PG no portables), guardas de portabilidad ejecutables, CI con service container PostgreSQL 16 (job autoritativo) + carril SQLite.
- [x] Hallazgo 5 cerrado: rotación de clave PII verificada (6 tests obligatorios + legacy/backfill/descubrimiento; `rotate_pii_key --dry-run` y `--new-key` verdes en ambos carriles; procedimiento operativo en DEPLOYMENT §4.4; evento `PII_KEY_ROTATED` en auditoría).
- [x] Triggers append-only creados en migración reversible; UPDATE/DELETE sobre audit devuelven `DatabaseError` en PG real (verificado con pgserver).
- [x] `verify_audit_chain` retorna exit 2 si faltan triggers (test sobre PG real).
- [x] `GET /api/v1/dashboard/summary` responde 200 con el shape exacto y 401 anónimo (verificado en vivo).
- [x] `dashboard_performance_200k`: primera llamada <2 s (920 ms), cache <100 ms (1.4 ms).
- [x] `spectacular --validate` sin errores/advertencias (OAS 3.1.0).
- [x] Reglas de negocio 1-10 cubiertas por tests.
- [x] Sin `print`, sin secretos en código, sin `any`-equivalente (type hints + mypy config).
- [x] `docker compose up` levanta db/redis/web/worker/beat con healthcheck.
- [x] Frontend con `NEXT_PUBLIC_USE_MOCKS=false` opera el flujo completo sin cambios de componentes.
- [x] Motor de IA desacoplado: cambiar `AI_ENGINE_CLASS` basta para el modelo real.

## 16. Seguridad y observabilidad operacional (hallazgos P2 cerrados)

### 16.1 Rate limiting con límites documentados (P2.1)

El throttling deja de ser una lista de valores sin fundamento: cada scope
tiene su justificación operativa y su test. Scopes `login`/`refresh` por vista
(`ScopedRateThrottle`, ya existente), `batch`/`retrain`/`rollback` añadidos a
las vistas críticas y dos scopes nuevos de soporte (`jobs`, y el carve-out del
GET de `/batch` vía `MethodScopedRateThrottle` en `apps/common/throttling.py`).

| Scope | Límite | Justificación |
|---|---|---|
| `login` | 5/min | Brute-force de credenciales: 5 intentos/min por cliente bastan para un humano con dedos fríos y mata los diccionarios online; Argon2 (100 ms) ya encarece cada intento |
| `refresh` | 10/min | La rotación + blacklist escribe en BD por refresh; 10/min cubre múltiples pestañas y reintentos legítimos del transport |
| `anon` | 30/min | Superficie anónima real: healthchecks (3-8/min) y sondas de monitoreo; el resto de la API exige JWT |
| `user` | 200/hour | Tráfico de negocio normal de un examinador (listados/detalle/pestañas). El polling de jobs NO pasa por aquí (scope propio) — sin eso, 30 req/min de polling agotarían 200/h en 7 minutos |
| `batch` | 5/hour | Cada lote dispara el pipeline completo (hasta 10 exámenes + análisis IA): 5/h por cliente satura un worker de forma intencional solo si hay abuso |
| `retrain` | 2/hour | El re-entrenamiento ocupa el worker y bloquea el flujo de feedback; el candado SETNX ya lo serializa — el throttle acota el disparo errático/repetido |
| `rollback` | 5/hour | Cambia el modelo de inferencia en caliente; el guard de F1 y el candado de fila protegen la corrección, el throttle la frecuencia |
| `jobs` | 300/min | Scope del polling `GET /jobs/{id}` (cada 2 s por examen en curso ≈ 30 req/min): aísla el tráfico legítimo de la cuota global `user` y mantiene el progreso visible |

- **Identidad del cliente**: `NUM_PROXIES=1` (env, default) — detrás del nginx
  del compose, DRF toma la ÚLTIMA entrada de `X-Forwarded-For` (la IP real que
  nginx observó; `proxy_add_x_forwarded_for` la añade al final y no es
  spoofable). Sin esto, todos los examinadores compartirían UNA cuota. Si
  gunicorn se expone directo (sin proxy), fijar `NUM_PROXIES=0` (el XFF del
  cliente sería manipulable y permitiría rotar identidad).
- Los 429 usan el envelope del contrato (`{code, message}` con el mensaje
  "Demasiadas solicitudes...") y NO generan `AuditEvent` (evita flooding del
  registro de auditoría con peticiones rechazadas en la puerta).
- El throttling corre en `dispatch()` (antes del handler): un 429 nunca crea
  `BatchJob`/`RetrainJob` y un 403 de permisos no consume cuota.
- Tests: `test_login_throttled_after_5_attempts` (freezegun),
  `test_refresh_throttled_after_10_attempts`, `test_batch_throttled`,
  `test_batch_get_no_consume_cuota_de_subida`, `test_retrain_admin_throttled`,
  `test_rollback_admin_throttled`, `test_jobs_polling_no_agota_cuota_user`,
  entre otros (12 en total; `apps/common/tests/throttle_helpers.py` parchea
  `SimpleRateThrottle.THROTTLE_RATES` porque DRF 3.16 lo liga como atributo de
  clase en el import y `override_settings` no lo afecta).

### 16.2 Validación de uploads por magic bytes (P2.3)

El Content-Type multipart es **auto-declarado por el cliente** y la extensión
es una propiedad del nombre: ninguna de las dos prueba el contenido. La
validación se hace por firma real con libmagic (`python-magic`; `libmagic1`
instalado en la imagen Docker) en `apps/common/validators.py`:

| Verificación | Regla | Rechazo |
|---|---|---|
| Tamaño | `> UPLOAD_MAX_MB` (env, default 10 MB) | 400 `VALIDATION` |
| Vacío | `size == 0` o stream sin contenido | 400 `INVALID_FILE_TYPE` |
| Lista blanca por contenido | MIME detectado ∉ {`application/pdf`, `image/png`, `image/jpeg`} | 400 `INVALID_FILE_TYPE` |
| Coherencia extensión | extensión ∉ extensiones del MIME detectado (un PNG renombrado a `.pdf` no pasa) | 400 `INVALID_FILE_TYPE` |
| Coherencia MIME declarado | Content-Type del cliente ≠ detectado (salvo genéricos `application/octet-stream`) | 400 `INVALID_FILE_TYPE` |

- Integraciones: `BatchUploadSerializer` (vía multipart de `POST /batch` — la
  vía JSON `{files: [names]}` del pipeline stub no transporta bytes y conserva
  su lista blanca de extensiones) y el FileField `document` de
  `documents.PowerValidation` (admin de Django y cualquier vía futura que pase
  por `full_clean`; migración `0002_alter_powervalidation_document`).
- El stream queda en posición 0 tras validar (el proceso posterior re-lee).
- `INVALID_FILE_TYPE` es un código NUEVO del contrato, añadido aditivamente a
  `ApiErrorCode` del frontend y documentado en `openapi.yaml` (respuesta 400
  de `POST /batch`); el resto del envelope no cambia.
- Sin libmagic (entorno mínimo sin la lib del sistema), `detect_mime` cae a
  una tabla de firmas mínimas documentada con la misma semántica para los 3
  formatos; la imagen del proyecto SIEMPRE incluye `libmagic1`.
- **Extensión antivirus (opcional, documentada, NO activa)**: si la
  institución dispone de ClamAV, un hook post-magic vía clamd
  (`clamd.InetStreamSocket(host, 3310).instream(file)` y rechazo con el mismo
  código ante `FOUND`) se añade en `validate_upload_file` sin tocar los
  endpoints; decisión y puntos de enganche en DEPLOYMENT §3.
- Tests: 17 (unitarios + HTTP): PDF/PNG/JPEG válidos, EXE disfrazado de PDF
  (`test_upload_exe_disguised_as_pdf_rejected`), PNG renombrado, MIME
  mentiroso, corrupto, vacío, oversize, posición 0 del stream, fallback sin
  libmagic y vía JSON intacta.

### 16.3 Health checks profundos (P2.10)

Del healthcheck shallow único a un conjunto de sondas por componente con
latencia y detalle — la diferencia entre "la web no responde" y "sé QUE caído
está" cuando se opera en una intranet sin acceso directo a los contenedores:

| Endpoint | Sonda | Auth | 200 / 503 |
|---|---|---|---|
| `GET /api/v1/health` | Proceso vivo (shallow, sin dependencias) | ninguna | liveness (Docker/nginx) |
| `GET /api/v1/health/db` | `SELECT 1` por el pool real de la app | ninguna | readiness |
| `GET /api/v1/health/redis` | `PING` (timeout 2 s) al broker/cache/idempotencia | ninguna | alerta temprana (§4.1 de DEPLOYMENT) |
| `GET /api/v1/health/celery` | `control.inspect().ping()` timeout 2 s | ninguna | workers vivos (`ok` declarativo en modo EAGER de dev) |
| `GET /api/v1/health/full` | Agregado: 200 SOLO si los 3 responden | ADMIN o `X-Internal-Health-Token` | sondeo institucional y diagnóstico |

- Cada respuesta de sonda: `{name, status: ok|down, latencyMs, detail}` — el
  detalle es un mensaje acotado (200 chars, sin stacktrace ni DSN): permite
  diagnosticar desde el panel de monitoreo sin entrar al contenedor.
- `/health/full` agrega el estado completo de la infraestructura y por eso
  queda restringido: ADMIN autenticado o nodo de monitoreo con el header
  `X-Internal-Health-Token` (nginx lo inyecta; token `HEALTH_INTERNAL_TOKEN`
  comparado en tiempo constante con `hmac.compare_digest`). Bloque nginx de
  ejemplo comentado en `nginx/default.conf` (con `allow <red-interna>`).
- Healthchecks del compose actualizados: `web` → `/health/db` (readiness
  real), `worker` → `celery -A config inspect ping` (el worker no sirve HTTP:
  sonda equivalente vía broker) y `beat` → PID file (corrige el `unhealthy`
  heredado del HEALTHCHECK de imagen). Uso con Prometheus/Zabbix/Loki y reglas
  de alerta sugeridas: DEPLOYMENT §5.1.
- Tests: 15 (`apps/common/tests/test_health.py`) — ok/down de cada componente
  con dobles a nivel primitivo (cursor de BD, cliente Redis, app Celery),
  agregados ok/degradado y la matriz de autorización de `/health/full`
  (anónimo 401 · examiner/supervisor 403 · admin 200 · token válido/inválido).
