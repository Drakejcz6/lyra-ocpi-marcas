# CHANGELOG — backend OCPI

Formato: [Hallazgo/épica] — fecha (ISO-8601). Convención de versiones: el
contrato se versiona en `openapi.yaml` (`info.version`, APP_VERSION).

## [1.3.0] — 2026-11-24 — Inmutabilidad append-only de auditoría (hallazgo 3 de revisión senior)

### Añadido
- Migración `apps/audit/migrations/0002_audit_append_only.py` (**reversible**):
  `CREATE OR REPLACE FUNCTION prevent_audit_modification()` +
  triggers `audit_event_no_update` (`BEFORE UPDATE`) y `audit_event_no_delete`
  (`BEFORE DELETE`) sobre `audit_auditevent`; el DDL es el especificado por el
  hallazgo (los nombres de triggers/función viven en `apps/audit/constants.py`,
  única fuente de verdad compartida con el comando de verificación). Ejecución
  vía `RunPython` con vendor guard: no-op en SQLite (suite de pruebas) y SQL
  exacto contra PostgreSQL (≥14; prod 16).
- `apps/audit/services.missing_audit_triggers()`: introspección de
  `information_schema.triggers`; `None` fuera de PostgreSQL.
- `verify_audit_chain` v2: verifica triggers ANTES de la cadena; **exit 0** OK,
  **exit 1** cadena rota, **exit 2** triggers ausentes (manipulación del
  schema/migración sin aplicar); warning explícito en SQLite.
- Guardas ORM en `AuditEvent` (capa 2, vendor-agnósticas): `save()` sobre pk
  existente y `delete()` lanzan `NotImplementedError` ANTES de emitir SQL;
  docstring del modelo documenta las 4 capas de defensa.
- `config/settings/pgtest.py` + `scripts/pgtest_server.py` (pgserver, PG16
  embebido) + `pgserver` en dev-deps: corrida de `-m postgres_only` contra
  PostgreSQL REAL (`uv run python scripts/pgtest_server.py apps/audit`).
- Tests (7): `test_audit_append_only.py` — guardas ORM (2, cualquier vendor) +
  5 `@pytest.mark.postgres_only` (`test_audit_event_update_raises`,
  `test_audit_event_delete_raises`, `test_triggers_exist`,
  `test_verify_audit_chain_detects_missing_trigger`,
  `test_command_ok_on_postgres_reports_triggers`), TODOS verificados sobre
  PostgreSQL 16 real. Marker `postgres_only` + hook de skip condicional en
  `conftest.py`. Suite: 172 → 179.

### Cambiado
- `AuditEvent.actor`: `SET_NULL` → `PROTECT` (mismo `0002`). Con triggers
  activos, un borrado físico de usuario dispararía un UPDATE sobre audit vía
  cascada y moriría con el error del trigger; `PROTECT` lo impide a nivel ORM.
  El flujo soportado sigue siendo soft-delete (`deactivate_user`).
- `test_audit_chain.py`: la simulación de manipulación es vendor-aware — en
  PostgreSQL usa `SET LOCAL session_replication_role = 'replica'` (solo
  superusuario; modela al atacante de máximos privilegios contra quien queda
  la capa 1). Sin esto, los triggers bloquearían correctamente la simulación.
- `pyproject.toml`: marker `postgres_only`; `requirements-dev.txt`: `pgserver`.
- `README.md` (§5 tests PG, nueva §8 Inmutabilidad de auditoría, §10 regla 6,
  §13 exit codes, §15 criterios), `docs/DEPLOYMENT.md` (§3 checklist, §4.2
  permisos del rol de app con `REVOKE UPDATE, DELETE`, §5 monitoreo).
- `openapi.yaml`/`openapi.json`: SIN cambios (ningún endpoint, parámetro o
  respuesta del contrato se modifica; la inmutabilidad es transparente al
  frontend).

### Notas de diseño (anexo de tesis)
- Defensa en profundidad para auditabilidad: ninguna capa basta sola. El hash
  chain detecta datos alterados pero es recomputable por quien controla la BD;
  los triggers de BD bloquean UPDATE/DELETE con el rol de la app pero son
  dropeables por un superusuario; el REVOKE del rol de app sigue protegiendo
  si los triggers desaparecen; y contra el superusuario (DBA) queda la cadena
  verificable externamente (el hash del último evento puede publicarse fuera
  del sistema, p. ej. en un acta diaria, para detectar re-encadenamiento
  completo). El FK `PROTECT` cierra el hueco de cascada (SET_NULL ≡ UPDATE
  oculto) que habría convertido el borrado de usuarios en un fallo críptico.

## [1.2.0] — 2026-11-24 — Concurrencia e idempotencia (hallazgo 2 de revisión senior)

### Añadido
- `apps/common/idempotency.py`: decorador `@idempotent(scope, required)` para
  APIViews. Header `Idempotency-Key` (UUID v4): obligatorio en
  `POST /decision`, `/feedback` y `/batch` (400 `IDEMPOTENCY_KEY_REQUIRED`);
  opcional y honrado en `/analysis`, `/admin/retrain` y
  `/admin/model-versions/{id}/rollback`. Hash SHA-256 de
  `(scope, user_id, cuerpo canónico)`; respuesta 2xx cacheada en Redis bajo
  `idempotency:{scope}:{key}` durante `IDEMPOTENCY_TTL_SECONDS` (24 h).
  Reintento idéntico → replay con `X-Idempotent-Replay: true`; misma clave con
  cuerpo distinto → 409 `IDEMPOTENCY_CONFLICT`. Redis caído → ejecución sin
  idempotencia + warning (degradación controlada). Interruptor
  `IDEMPOTENCY_ENABLED`.
- `apps/common/locks.py`: candados lógicos SETNX con TTL (`cache.add`) y
  liberación verificando el token del dueño; TTL como red de seguridad ante
  procesos muertos.
- Migraciones: `decisions.0002` (`unique_decision_per_exam`) y
  `admin_ops.0002` (`unique_retrainjob_single_running`, parcial sobre
  status=RUNNING): invariantes duros de negocio a nivel de base de datos.
- OpenAPI: header `Idempotency-Key` (format uuid) documentado en los 6
  endpoints y `X-Idempotent-Replay` en sus respuestas; contrato regenerado con
  drf-spectacular (`--validate` sin warnings) y versión `1.2.0`.
- Frontend: `src/shared/api/idempotency.ts` (`newIdempotencyKey()`,
  `crypto.randomUUID()` + fallback RFC 4122), header enviado por el
  `HttpApiClient` en decision/feedback/upload; hooks `useDecision`,
  `useFeedback` y `useBatchUpload` generan la clave POR submit. Tipo
  `IdempotencyOptions` en el contrato `ApiClient` (mock incluido).
- Tests nuevos (22): idempotencia (replay, conflicto, clave ausente, clave de
  otro usuario, multipart canónico, desactivable, fallback Redis caído),
  concurrencia con threads+barrier (decisions sin lost update, análisis con
  candado, rollback/retrain simultáneos) y batch duplicado. Suite: 150 → 172.

### Cambiado
- `decisions/services.py`: `submit_decision` en transacción atómica con
  `select_for_update` sobre `Exam`; segunda decisión → 409
  `DECISION_ALREADY_TAKEN` (pre-chequeo bajo lock + IntegrityError → 409).
- `feedback/services.py`: `submit_feedback` con `select_for_update` sobre
  `Exam` (lectura de última decisión y creación consistentes).
- `exams/services.py`: `start_analysis` adquiere el candado
  `analysis:{exam_id}` (SETNX TTL 600 s) y corre `select_for_update` con
  re-chequeo de estado (anti-TOCTOU); `exams/tasks.py`: `run_analysis` recibe
  el token del candado (transferencia de propiedad web→worker) y lo libera en
  `finally`; invocaciones directas duplicadas se omiten sin ejecutar.
- `batch/tasks.py`: `process_batch` reclama el lote con `select_for_update` +
  transición PROCESSING (doble enqueue no duplica procesamiento).
- `admin_ops/services.py`: `create_retrain_job` devuelve `(job, token)` con
  candado global `retrain` (TTL 2 h) y chequeo RUNNING bajo atomic;
  `admin_ops/tasks.py`: `retrain_model` libera el candado en `finally` y la
  transición a RUNNING usa backstop de BD (dos RUNNING imposible).
- `model_registry/services.py`: `activate_version`/`rollback_to_version` con
  `select_for_update` (objetivo→activa, orden fijo anti-deadlock), re-chequeos
  bajo lock e `IntegrityError` → 409 `ROLLBACK_IN_PROGRESS`.
- Tests existentes de decision/feedback/batch actualizados para enviar
  `Idempotency-Key` (header obligatorio); `conftest.py` añade fixture
  autouse `_isolate_cache` (aisla candados/idempotencia entre tests) y
  `idempotency_key`.
- `README.md` (§7 Concurrencia e idempotencia con tabla endpoint→mecanismo→error),
  `docs/DEPLOYMENT.md` (§4.1 Redis AOF + contingencia), `openapi.yaml`/`json`.

### Notas de diseño (anexo de tesis)
- Bloqueo pesimista (`select_for_update`) elegido sobre locking optimista
  (version field): las colisiones reales (dos examinadores sobre el mismo
  expediente) son raras y de ventana corta; el pesimista las resuelve SIN
  reintentos de aplicación y con UNA sola ida a la BD, mientras el optimista
  delega el conflicto al 409 + retry del cliente (mejor UX el pesimista bajo
  carga baja y reglas contables estrictas). La restricción UNIQUE añade el
  invariante a nivel de BD, válido incluso sin Redis.
- En pruebas (SQLite) `FOR UPDATE` es no-op: los tests de hilos evidencian que
  el invariante se mantiene vía UNIQUE + traducción de `IntegrityError`; en
  producción (PostgreSQL 16) los locks de fila serializan y el perdedor
  recibe el 409 del pre-chequeo bajo lock.

## [1.1.0] — 2026-11-24 — Dashboard agregado server-side (hallazgo 1 de revisión senior)

### Añadido
- App `apps/dashboard` (18ª): `GET /api/v1/dashboard/summary` con permisos
  `IsAuthenticated + IsExaminerOrAbove`. Respuesta `{data: DashboardSummary}`
  camelCase con `totalPending`, `totalInAnalysis`, `totalLowConfidence`,
  `avgResolutionTimeSeconds`, `weeklySeries` (12 semanas ISO), `byNizaClass`
  (top 10) y `lastUpdated`. Consulta con `annotate/values/aggregate` (4 SQL,
  cero filas a Python) — cierra la violación RNF1/RNF03 de computar el panel
  en el cliente sobre 200k expedientes (~2 000 llamadas HTTP).
- Cache Redis de 60 s (key `dashboard:summary:v1`) con invalidación por señal
  `post_save` de `Exam` (`apps/dashboard/signals.py`) e invalidación explícita
  al completar `apps/exams/tasks.run_analysis`.
- Serializadores con esquema OpenAPI tipado para los puntos anidados
  (`{week, count}` y `{class, count}`) vía `extend_schema_field`.
- Tests (10): vacío, shape del contrato, correctitud (estados variados +
  confianzas 65/75/95), cache (`django_assert_num_queries(0)` en el 2º GET),
  invalidación por cambio de estado, invalidación al completar análisis,
  RBAC parametrizado (3 roles + 401 anónimo) y `dashboard_performance_200k`
  (`@pytest.mark.slow`, 200k filas: primera llamada <2 s = 920 ms medido;
  cache <100 ms = 1.4 ms medido). Marker `slow` registrado en pyproject.
- Tipo TS `DashboardSummary` (+ sobre `DashboardSummaryEnvelope`) en
  `src/shared/types/dashboard.ts` del frontend (contrato listo, aún sin consumir).

### Cambiado
- `config/settings/base.py`: `apps.dashboard` en `LOCAL_APPS`.
- `config/urls.py`: include de `apps.dashboard.urls` bajo `/api/v1/`.
- `.github/workflows/ci.yml`: `--cov=apps.dashboard` en el gate de cobertura.
- `apps/exams/tasks.py`: invalidación explícita del cache al completar el análisis.
- `apps/exams/models.py`: eliminado self-import TYPE_CHECKING de `ExamStatusEvent`
  (provocaba INTERNAL ERROR de mypy 1.20 al importar el grafo nuevo).
- `README.md` (sección 6 Dashboard), `docs/DEPLOYMENT.md` (§5 Monitoreo: cache Redis).

### Métricas
- Suite: 150 tests verdes (140 → 150). Cobertura gate CI: 82.3% → **85.3%**;
  `apps/dashboard` 100%.
- Rendimiento medido sobre 200 000 expedientes (SQLite en memoria):
  primera llamada **920 ms** (sin cache), segunda **1.4 ms** (cache).
