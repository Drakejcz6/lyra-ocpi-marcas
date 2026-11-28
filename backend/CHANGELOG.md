# CHANGELOG — backend OCPI

Formato: [Hallazgo/épica] — fecha (ISO-8601). Convención de versiones: el
contrato se versiona en `openapi.yaml` (`info.version`, APP_VERSION).

## [1.10.0] — 2026-11-25 — Cierre de hallazgos P2 de coherencia backend↔frontend: SHADOW visible, pesos de muestreo configurables, ciclo de vida del dictamen y paginación explícita (tarea de revisión senior)

### Añadido (P2.7 — estado SHADOW visible y orden de lectura)
- `apps/model_registry/serializers.py`: `status` pasa de `CharField` libre a
  `ChoiceField` sobre `VersionStatus` — el schema declara el enum
  `ModelVersionStatusEnum` (ACTIVE|SHADOW|ARCHIVED); los valores en runtime no
  cambian (aditivo/restrictivo, sin ruptura del frontend).
- `apps/model_registry/selectors.py`: `list_versions` ordena ACTIVE primero,
  luego SHADOW, al final ARCHIVED (fecha desc dentro de cada grupo) con
  `Case/When`; `ModelVersionsListView` consume el selector y el panel admin
  (Next.js) eliminó su re-orden por fecha del cliente.
- Tests (3): `test_model_versions_returns_shadow`,
  `test_model_versions_ordering`, `test_model_versions_orden_en_selector_sin_api`.

### Cambiado (P2.8 — sampling_weight configurable)
- `config/settings/base.py`: `AI_FEEDBACK_NEGATIVE_WEIGHT=3.0` y
  `AI_FEEDBACK_POSITIVE_WEIGHT=1.0` (env). `StubAIEngine.sampling_weight` lee
  los settings en cada llamada (retorna `float`); la nota del entrenamiento en
  `admin_ops/tasks.py` reporta el peso vigente. El contrato de integración
  (`AIEngine` + docs/REAL_AI_ENGINE.md) obliga a `RealAIEngine` a leer los
  MISMOS settings.
- Tests: `test_sampling_weight_from_settings` (override) y la prueba de
  defaults actualizada a settings.

### Añadido (P2.11 — reglas de edición del draft y congelamiento)
- Migración `dictamen/0002_draftdictamen_is_frozen_draftdictamenrevision`:
  `DraftDictamen.is_frozen` + tabla `DraftDictamenRevision` (historial
  inmutable, UNIQUE (exam, version)).
- `dictamen/services.py`: guardia `DRAFT_LOCKED` (409) cuando el examen está
  APPROVED/REJECTED o el borrador congelado (aplica a PATCH y a POST
  regenerar); cada PATCH incrementa `version` y archiva el contenido previo y
  nuevo en `DraftDictamenRevision`; `freeze_draft_for_decision` es invocado
  por `decisions/services.py` en la MISMA transacción de decisiones
  ACCEPT/REJECT (CORRECT no congela).
- Contrato (aditivo): `DraftDictamen.isFrozen` en el serializer; el panel
  `dictamen-tab.tsx` deshabilita edición/regeneración y muestra el aviso
  "Dictamen congelado". openapi.yaml + openapi.json + generated.ts
  regenerados (meta-test de sincronización verde).
- Admin: `DraftDictamenRevisionAdmin` solo lectura (historial sin mutación).
- Tests (7): allowed_in_revision (AI_COMPLETED e IN_REVIEW),
  locked_after_decision (ACCEPT y REJECT), creates_version (v1..v3 con
  contenido exacto por revisión), correct_no_congela y regeneración continua;
  `test_regeneracion_incrementa_version` actualizado a la semántica de
  versionado por edición.

### Confirmado (P2.12 — paginación explícita de usuarios)
- `accounts/views.py`: `UserViewSet.pagination_class = DefaultPagination`
  explícito (la forma `Paginated<User>` ya era la real vía default global;
  deja de depender de un accidente de configuración).
- Tests (3): `test_users_paginated_shape`, `test_users_page_size_respected`
  (25 usuarios, pageSize=10, 404 fuera de rango) y búsqueda con forma estable.

### Calidad
- mypy limpio en TODO el monorepo (276 archivos, 0 errores; antes 235): se
  anotaron los tests (convención de fixtures de conftest), se tiparon
  selectores/servicios que usaban parámetros implícitos y se resolvieron los
  `no-any-return` de fronteras DRF/cache con variables tipadas o `cast`
  explícito (sin `Any`). Unico `type: ignore` puntual y documentado: la tupla
  `permission_classes` de `RefreshView` contra la inferencia `tuple[()]` de
  `TokenViewBase` (simplejwt). Sin cambios de comportamiento; suite 289 verde.

## [1.9.0] — 2026-11-25 — Cierre de hallazgos P2 de operación: límites de lote con presupuesto de tiempo, retención de datos y alertas conectadas (tarea de revisión senior)

### Añadido (P2.4 — límites y timeouts de batch)
- `config/settings/base.py`: `BATCH_MAX_FILES=10`, `BATCH_MAX_FILE_MB=10`,
  `BATCH_MAX_TOTAL_MB=50`, `BATCH_TASK_TIMEOUT_SECONDS=600` (env).
- `apps/batch/services.assert_batch_limits`: frontera única (cantidad →
  tamaño por archivo → total) compartida por la vía multipart
  (`BatchUploadSerializer`) y la vía JSON stub (vista), con
  `400 VALIDATION details.reason` = `BATCH_TOO_MANY_FILES` /
  `BATCH_FILE_TOO_LARGE` / `BATCH_TOTAL_TOO_LARGE` (y `BATCH_EMPTY`).
- `apps/batch/tasks.py`: `process_batch` con
  `soft_time_limit=BATCH_TASK_TIMEOUT_SECONDS` (+60 hard) — el timeout
  finaliza el lote `PARTIAL` con `BATCH_TIMEOUT` por archivo no procesado;
  sub-tarea `process_batch_file` por archivo con try/except propio: un fallo
  no aborta el lote (ítem FAILED, lote continúa; PARTIAL reanudable).
- Tests (5): `test_batch_exceeds_files_rejected`,
  `test_batch_exceeds_total_size`, `test_batch_partial_on_file_error`,
  `test_batch_timeout_sets_partial`,
  `test_batch_json_path_aplica_limites_de_cantidad`.

### Añadido (P2.5 — retención de datos)
- Settings: `RETENTION_FEEDBACK_DAYS=1825` (5 años),
  `RETENTION_AUDIT_EVENT_DAYS=None` (append-only, NUNCA se borra y la ventana
  configurada se ignora con advertencia), `RETENTION_BATCH_RESULTS_DAYS=90`.
- `apps/feedback/services.purge_old_feedback` (+ comando
  `purge_old_feedback` seguro por defecto con `--dry-run/--no-dry-run` y task
  de beat semanal `purge-feedback-retention`): ANONIMIZA el feedback
  consumido fuera de ventana (`justification -> "[purged]"`,
  `anonymized_at`) — jamás borra. `apps/batch/services.purge_old_batch_results`
  (+ beat `purge-batch-results`): elimina `BatchJob` terminales fuera de
  ventana (los Exámenes del lote no se tocan). Reporte `PurgeReport` común
  (`apps/common/retention.py`) y `AuditEvent` de registro en la misma
  transacción (`FEEDBACK_RETENTION_PURGED` / `BATCH_RESULTS_PURGED`).
- Tests (4): `test_purge_feedback_old`, `test_purge_does_not_touch_recent`,
  `test_purge_never_deletes_audit` (con `RETENTION_AUDIT_EVENT_DAYS=1`
  hostil: se ignora), `test_purge_comando_gestion_dry_run_por_defecto`.

### Añadido (P2.6 — alertas de MODEL_RETRAINED abortado)
- `apps/admin_ops/services.notify_retrain_aborted`: alerta IDEMPOTENTE del
  despliegue abortado — log JSON WARNING `event=MODEL_DEPLOY_ABORTED`,
  email a `ADMIN_ALERT_EMAIL` (send_mail) y webhook POST JSON a
  `ADMIN_ALERT_WEBHOOK` (timeout 5 s); canales best-effort
  (`ALERT_SEND_FAILED` no revierte). Reclamo atómico vía
  `RetrainJob.alert_sent_at` (migración `0003`): reintentos nunca duplican.
  `admin_ops/tasks.retrain_model` la invoca tras persistir el AuditEvent.
- Settings: `ADMIN_ALERT_EMAIL`, `ADMIN_ALERT_WEBHOOK` (documentación de
  configuración y pruebas en DEPLOYMENT §5.2).
- Tests (5): `test_alert_email_on_aborted_retrain`,
  `test_alert_not_sent_on_success`, `test_alert_idempotent`,
  `test_alert_canal_email_silencioso_si_smtp_falla` e integración con la
  guardia F1 de `retrain_model` (RNG forzado determinista).

### Documentación
- README §16.4 (Operación de lotes), §16.5 (Retención de datos), §16.6
  (Alertas) y §17 (Estados del modelo, Ciclo de vida del dictamen,
  Paginación); DEPLOYMENT §5.2 (configuración y prueba de alertas).

## [1.8.0] — 2026-11-25 — Cierre de hallazgos P2: rate limiting documentado, magic bytes en uploads y health checks profundos (tarea de revisión senior)

### Añadido (P2.1 — rate limiting con valores documentados)
- `config/settings/base.py`: `DEFAULT_THROTTLE_RATES` reescrito con los
  límites del contrato y su justificación (README §16.1): `login 5/min`,
  `refresh 10/min`, `anon 30/min`, `user 200/hour`, `batch 5/hour`,
  `retrain 2/hour`, `rollback 5/hour` y el scope nuevo `jobs 300/min`.
- Scope `jobs` nuevo para `GET /jobs/{id}` (polling cada 2 s del frontend):
  sin él, el polling agotaría la cuota global `user` (200/h) y el progreso
  de análisis dejaría de verse (compatibilidad del frontend verificada por
  test: `test_jobs_polling_no_agota_cuota_user`).
- `NUM_PROXIES` (env, default 1): identificación del cliente real tras nginx
  (última entrada de X-Forwarded-For, no spoofable). Sin esto, los límites
  por usuario serían UNA sola cuota compartida por todos los examinadores.
- `apps/common/throttling.py` (nuevo): `MethodScopedRateThrottle` —
  `ScopedRateThrottle` con scope por método HTTP, para el despachador
  `/batch` (POST crea lote con cuota `batch`; GET histórico no consume
  cuota de subida).
- Scopes aplicados: `BatchUploadView`/`BatchCollectionView` (`batch`),
  `RetrainView` (`retrain`), `RollbackView` (`rollback`),
  `JobStatusView` (`jobs`); `LoginView`/`RefreshView` ya los tenían.
- Tests nuevos (12): login throttled a la 6.ª (freezegun), login por cliente
  (ni credenciales válidas pasan tras agotar), refresh a la 11.ª, batch
  throttled + no crea BatchJob en 429, GET /batch sin cuota, retrain
  (200→409→429), 403 no consume cuota, rollback (200,200,429) y jobs
  carve-out. Helper `apps/common/tests/throttle_helpers.py`: DRF 3.16 liga
  `SimpleRateThrottle.THROTTLE_RATES` como atributo de clase en el import,
  por lo que `override_settings` NO afecta las rates — el helper parchea el
  atributo de clase con restauración garantizada.

### Añadido (P2.3 — validación de uploads por magic bytes)
- `apps/common/validators.py` (nuevo): `detect_mime` (libmagic vía
  python-magic; tabla de firmas como fallback documentado),
  `validate_upload_file` (tamaño `UPLOAD_MAX_MB` + lista blanca
  PDF/PNG/JPEG + coherencia extensión↔contenido↔MIME declarado) y
  `validate_document_file` (traductor a `ValidationError` para el FileField).
- Rechazo: `400 INVALID_FILE_TYPE` (código nuevo del contrato, añadido
  aditivamente a `ApiErrorCode` del frontend y al componente `ApiError`) y
  `400 VALIDATION` para tamaño.
- `BatchUploadSerializer` (nuevo, multipart de POST /batch) + validador
  aplicado al FileField `document` de `documents.PowerValidation`
  (migración `0002_alter_powervalidation_document`).
- `python-magic>=0.4.27,<0.5` (pyproject/requirements) + `libmagic1` en el
  Dockerfile. Extensión antivirus (ClamAV vía clamd) documentada como
  extensión opcional en DEPLOYMENT §3.
- Tests nuevos (17): unitarios de `detect_mime`/`validate_upload_file`
  (PDF/PNG/JPEG válidos, EXE disfrazado de PDF, PNG renombrado, MIME
  mentiroso, octet-stream tolerado, corrupto, vacío, oversize, stream en
  posición 0, fallback sin libmagic) y de integración HTTP
  (`test_upload_pdf_valid`, `test_upload_exe_disguised_as_pdf_rejected`,
  `test_upload_oversize_rejected`, `test_upload_corrupt_pdf_rejected`,
  PNG renombrado, vía JSON sin magic bytes).

### Añadido (P2.10 — health checks profundos)
- `apps/common/services.py` (nuevo): `check_database` (`SELECT 1`),
  `check_redis` (`PING`, timeout 2 s), `check_celery`
  (`control.inspect().ping()` timeout 2 s; modo EAGER declarado) y
  `full_health` (agregado). Cada check devuelve `ComponentHealth`
  (name, status ok/down, latency_ms, detail).
- Endpoints: `GET /api/v1/health/db`, `/health/redis`, `/health/celery`
  (públicos, 200/503 con latencia y detalle) y `GET /api/v1/health/full`
  (agregado: 200 SOLO si los tres responden; 503 con detalle por
  componente). `/health` shallow queda como sonda de liveness.
- `/health/full` restringido a ADMIN o red interna: permiso
  `IsAdminOrInternalHealthToken` con `X-Internal-Health-Token`
  (`HEALTH_INTERNAL_TOKEN` en env) comparado en tiempo constante
  (`hmac.compare_digest`).
- docker-compose: healthcheck de `web` → `/health/db` (SELECT 1 real);
  `worker` → `celery inspect ping` (el worker no sirve HTTP: decisión
  declarada en el compose); `beat` → PID file (corrige el
  `unhealthy` heredado del HEALTHCHECK de imagen).
- Enum compartido `HealthStatus` (`ok|down`) con `ENUM_NAME_OVERRIDES`
  (`HealthStatusEnum`): `spectacular --validate` sin warnings.
- Tests nuevos (15): ok/down de los 3 componentes con dobles a nivel
  primitivo, agregados ok/degradado, autorización de /health/full
  (anónimo 401, examiner/supervisor 403, admin 200, token interno
  válido/inválido).

### Documentación
- README: §16 "Seguridad y observabilidad operacional" (tabla de rate
  limits con justificación, validación de uploads, health checks) y
  variables nuevas (`NUM_PROXIES`, `UPLOAD_MAX_MB`, `HEALTH_INTERNAL_TOKEN`).
- docs/DEPLOYMENT.md §3 (checklist) y §5 (Monitoreo: uso de /health/full
  con Prometheus/Zabbix + token interno).
- openapi.yaml + openapi.json regenerados (meta-test de sincronización
  verde) y tipos TS (`generated.ts`) regenerados con
  `check_ts_contract.sh --update`.

## [1.7.0] — 2026-11-25 — Verificación de contrato: schemathesis contra la API real + tipos TS sincronizados (tarea de revisión senior)

### Añadido
- `scripts/run_schemathesis.sh` (nuevo): verificación de contrato reproducible
  local y en CI — levanta un servidor efímero con `DEBUG=false` (o reusa uno
  sano vía `/api/v1/health`), ejecuta migraciones + `seed_demo`, obtiene un
  JWT de un usuario seed (login real) y fuzzing la API con
  `schemathesis run openapi.yaml --checks all --stateful=links
  --hypothesis-max-examples --workers` (`--experimental=openapi-3.1`;
  exclusión de `/api/v1/auth/login` y `/api/v1/batch`; header JWT global;
  JUnit en `reports/schemathesis.xml`; exit 0/1). Variables: `BASE_URL`,
  `DATABASE_URL` (CI: PostgreSQL real), `SEED_USER/SEED_PASSWORD`,
  `MAX_EXAMPLES`, `WORKERS`, `ST_EXTRA_ARGS`.
- `scripts/check_ts_contract.sh` (nuevo): regenera los tipos del frontend con
  openapi-typescript desde `openapi.yaml` y hace diff contra el committed
  `src/shared/types/generated.ts`; divergencia -> exit 1 "contrato
  desincronizado; regenera y commitea" (`--update` regenera).
- `apps/common/tests/test_openapi_sync.py` (nuevo): meta-test
  `test_openapi_is_up_to_date` — regenera el schema en un subprocesso
  (`manage.py spectacular`) y compara con el committed (normalizando la línea
  `info.version`: el release lo goberna APP_VERSION, no los serializers).
  schemathesis corre FUERA de pytest (documentado en CI).
- `.github/workflows/ci.yml`: job `schemathesis` (services postgres:16 +
  redis:7, migraciones + seed vía el script, `check_ts_contract.sh`,
  artifact del JUnit en fallo) en cada push/PR y nightly (schedule 03:00 —
  el filtro por rutas openapi/serializers/views/urls queda SUBSUMIDO: se
  ejecuta siempre, que es más estricto).
- `requirements-dev.txt`: `schemathesis>=3.39,<4`.

### Corregido (violaciones reales detectadas por schemathesis en su primer run)
- **Propiedades snake_case en el schema vs camelCase en la API** (`job_id`
  documentado, `jobId` respondido — divergencia masiva): hook
  `postprocess_camel_case_properties` en `apps/common/schema.py`
  (POSTPROCESSING_HOOKS tras `postprocess_schema_enums`): renombra
  `properties`/`required` dentro de components/schemas (query/path/header
  parameters intactos).
- **Envelope de error global sin plasmar**: nuevo `ContractAutoSchema`
  (`DEFAULT_SCHEMA_CLASS`) que documenta 400/401/403/404/429 en cada
  operación con el componente `ApiError` {code, message, details?}; los 409
  de negocio se declaran por endpoint (decision, analysis, feedback, retrain,
  rollback, batch). El error `LISTA`: 25 operaciones tenían solo 200/204.
- **404 del resolver de URLs en text/html** (Django default, sin DEBUG):
  `handler404`/`handler500` JSON con el envelope para `/api/*`
  (`apps/common/views.json_error_404/500` + `config/urls.py`); fuera de
  `/api/` se conserva el comportamiento nativo.
- **`message` de los 401 de refresh era un OBJETO** (simplejwt levanta
  AuthenticationFailed con detail dict): normalizado a string en
  `apps/common/exceptions.py` (contrato: message siempre string).
- **`POST /exams/{id}/draft` devolvía 201 sin documentarlo** (schema decía
  200): `responses={201: ...}` en `dictamen/views.py` (GenerateDraftView y
  ExamDraftView.post; PATCH queda 200).
- **500 real en `POST /admin/retrain`**: si un despliegue previo fue abortado
  por la guardia de F1 (versión SHADOW, la activa no avanza), el siguiente
  re-entrenamiento recalculaba el MISMO semver -> `UNIQUE constraint failed:
  model_registry_modelversion.version`. Corregido con
  `_next_free_version_string` (bump del patch hasta el primer semver libre;
  el candado global `retrain` serializa los re-entrenamientos). Tests:
  `apps/admin_ops/tests/test_retrain_version_collision.py` (2).
- **Links de hipermedia para `--stateful=links`**: hook
  `postprocess_contract_links` (GET /exams -> 13 operaciones con exam_id;
  POST /analysis -> polling del job; GET /admin/model-versions -> rollback;
  POST /users -> ciclo del usuario): el fuzzing "ciego" nunca acertaba UUIDs
  (solo 404); ahora las cadenas stateful ejercitan recursos REALES.
- **auth no aplicada (ignored_auth)**: `health` y `jobs/{id}` son públicos
  por diseño (jobId = capability UUID): `auth=[]` en su schema.
- `config/settings/dev.py`: `DEBUG` ahora por entorno (default true) para
  poder correr el servidor de contrato con `DEBUG=false` (los handlers 404/
  500 personalizados SOLO aplican sin DEBUG).

### Cambiado
- `openapi.yaml` regenerado (envelope de error + camelCase + links + 201 de
  draft): **aditivo** — no cambia ningún nombre/shape ya consumido; el
  frontend gana la documentación de errores y `generated.ts` alineado.
- `src/shared/types/generated.ts` (nuevo, commiteado): tipos TS generados
  desde openapi.yaml (openapi-typescript 7.13) — diff verificado en CI.
- `README.md` §12 renombrado "OpenAPI y verificación de contrato" con §12.1
  (diagrama de flujo + regeneración manual + qué detectó schemathesis) y
  §15 criterios; §1 árbol con `scripts/`.

### Contrato
- `openapi.yaml` regenerado y SIN divergencia de comportamiento: schemathesis
  `--checks all --stateful=links` **48 passed** (0 5xx / 0 undocumented /
  0 auth ignorada) en 3 corridas consecutivas con 4 workers.
- `python manage.py spectacular --settings config.settings.test --validate`
  sin errores. El shape camelCase que el frontend consume estaba CORRECTO en
  runtime (djangorestframework-camel-case) y ahora también en el schema.

## [1.6.0] — 2026-11-25 — Allowlist anti-RCE para AI_ENGINE_CLASS + hardening de permisos del .env (tarea de revisión senior)

### Añadido
- `apps/ai_engine/registry.py`: constante **`AI_ENGINE_ALLOWLIST`**
  (`frozenset` con `apps.ai_engine.stub.StubAIEngine` y
  `apps.ai_engine.real.RealAIEngine`). `get_ai_engine()` valida
  `AI_ENGINE_CLASS` CONTRA LA ALLOWLIST **ANTES** de `import_string` — una
  ruta no registrada jamás se importa (importar código de módulo de una ruta
  manipulada del `.env`, p. ej. `os.system`, es RCE en el worker Celery/
  gunicorn); el error `ImproperlyConfigured` lista las rutas permitidas.
- Override **`AI_ENGINE_ALLOWLIST_OVERRIDE`** (env, coma-separada, leída en
  `base.py`) que suma rutas a la allowlist **solo con `DEBUG=true`**
  (desarrollo/pruebas). En producción se ignora con warning en el log
  (`ocpi.ai_engine`): `DEBUG` es `False` hardcodeado en `prod.py`, así que un
  atacante con el `.env` comprometido no puede abrirse una segunda puerta por
  env var (elección declarada frente a la alternativa "segunda env var de
  consentimiento", que comparte el mismo vector de ataque).
- **Fail-fast de producción** en `config/settings/prod.py`: si
  `AI_ENGINE_CLASS` no está en la allowlist base, el arranque de
  worker/gunicorn falla con `ImproperlyConfigured` (la configuración
  comprometida no se despliega; verificado en vivo: `os.system` no arranca,
  el stub sí).
- `docker/entrypoint.sh`: verificación de permisos del `.env` al arranque —
  con `DEBUG=false` y el archivo presente con permisos != 600 emite warning
  claro a stderr con la corrección (`chmod 600 .env && chown root:root .env`);
  si `DEBUG` no está exportado lo extrae del propio `.env` (cubre bare-metal).
  En compose el `.env` no viaja en la imagen (`.dockerignore`), por lo que la
  verificación aplica a despliegues bare-metal/bind-mounts. Verificado en 4
  casos (644+prod -> warning; 600+prod -> silencio; dev -> silencio; DEBUG
  solo en archivo -> warning).
- Tests `apps/ai_engine/tests/test_ai_engine_registry.py` (5): `test_stub_allowed`,
  `test_real_allowed` (mockea el módulo `apps.ai_engine.real` en `sys.modules`
  para ejercitar la ruta EXACTA de producción: allowlist -> import_string ->
  isinstance), `test_arbitrary_class_rejected` (`os.system` -> `Improperly
  Configured` y `import_string.assert_not_called()`: el gate precede al import),
  `test_override_allows_custom` (DEBUG=true -> instancia OK) y
  `test_override_respected_only_in_test_env` (DEBUG=false -> rechaza + warning
  "se IGNORA" en el log). Suite: 194 -> 199.
- `.env.example`: `AI_ENGINE_CLASS` documentado con la allowlist y nueva
  `AI_ENGINE_ALLOWLIST_OVERRIDE` (advertencia: solo tests/dev, nunca despliegue).

### Cambiado
- `docs/REAL_AI_ENGINE.md` §2 renombrado a "Registro del motor (allowlist
  obligatoria)": registrar la ruta en `AI_ENGINE_ALLOWLIST` vía PR es el paso
  previo de la integración; checklist §6 con el nuevo ítem.
- `README.md` §11.1 (nueva, "Seguridad de AI_ENGINE_CLASS": 4 capas),
  tabla de variables de entorno y §15 criterios de aceptación.
- `docs/DEPLOYMENT.md`: checklist de seguridad con allowlist y permisos;
  nueva §4.5 "Permisos de archivos sensibles" (chmod 600, chown root,
  lectura solo por el proceso, verificación `stat`, `.env` excluido de la
  imagen, dumps `pg_dump` 600, rotación post-incidente).

### Contrato
- `openapi.yaml` SIN cambios (no hay endpoint ni serializer nuevo):
  `python manage.py spectacular --settings config.settings.test --validate`
  sin errores. Contrato del frontend intacto.

## [1.5.0] — 2026-11-25 — Rotación segura de la clave PII con keyring multi-versión (hallazgo 5 de revisión senior)

### Añadido
- `apps/common/crypto.py` (nuevo): cifrado PII AES-256-GCM con **keyring
  multi-versión** (envelope encryption simplificada). Formato de almacenamiento
  `vN:<base64url(nonce||ciphertext||tag)>`; `encrypt_pii` SIEMPRE con la clave
  CURRENT y prefijo vN; `decrypt_pii` elige clave por el prefijo del dato
  (K == N -> CURRENT, K == N-1 -> PREVIOUS, valores legacy sin prefijo -> v1)
  y falla EXPLÍCITAMENTE (`PIIKeyVersionError`) ante generaciones ausentes
  (p. ej. datos v1 sin PREVIOUS configurada) — nunca silencioso. Las claves se
  leen de settings EN CADA LLAMADA (sin cache): el comando y los tests instalan
  el keyring en memoria con `override_settings`.
- `apps/common/management/commands/rotate_pii_key.py` (nuevo): `--new-key`
  (b64 32 bytes, obligatoria, distinta de CURRENT/PREVIOUS), `--dry-run`
  (valida clave + inventario por generación, solo lecturas), `--batch-size`
  (default 500). Re-cifra TODAS las columnas `AESGCMEncryptedField`
  (descubiertas por introspección: Applicant.tax_id,
  Representative.document_id) por batches con `transaction.atomic() POR BATCH`
  y keyset pagination por pk; lectura/escritura por SQL directo parametrizado
  (los conversores ORM distorsionarían el cifrado: `values_list` aplica
  `from_db_value` desde Django 2.0 y `update()` aplicaría `get_prep_value` con
  doble cifrado). Fallo de fila -> batch revertido + exit 1; re-ejecutable.
  Resumen final + evento de auditoría `PII_KEY_ROTATED` + recordatorio de la
  acción manual (.env y reinicio). NO modifica `.env`.
- Migración `apps/common/migrations/0001_pii_v1_prefix_backfill.py`
  (**idempotente y reversible**, RunPython con SQL parametrizado portable):
  antepone `v1:` a los valores legacy sin prefijo; el reverse retira SOLO
  `v1:` (datos vK con K != 1 intactos). Dependencia: exams.0001.
- Tests `apps/common/tests/test_rotate_pii_key.py` (9): los 6 del hallazgo
  (`test_rotate_happy_path` 50+50 v1->v2 con texto preservado y auditoría,
  `test_rotate_dry_run`, `test_rotate_invalid_key` (4 variantes + BD intacta),
  `test_rotate_mid_failure_rollback` (fallo en fila 30 -> batch revertido),
  `test_decrypt_old_version_after_rotation`, `test_decrypt_fails_if_previous_missing`)
  + `test_decrypt_legacy_unprefixed_token`,
  `test_backfill_migration_prefixes_legacy_rows_idempotent` (forward/idempotente/
  reverse) y `test_command_discovers_encrypted_columns`. Suite: 185 -> 194.
- `.env.example` (NUEVO en la raíz del backend; el README lo referenciaba pero
  no existía): plantilla completa con el trío del keyring documentado.

### Cambiado
- `apps/common/fields.py`: `AESGCMEncryptedField` delega en `crypto`
  (mismo comportamiento API); `PIIConfigurationError` re-exportado por
  compatibilidad; `from_db_value` sigue siendo tolerante a datos corruptos
  (devuelve crudo + warning: la API nunca se tumba) — la rotación descifra
  ESTRICTO por su propio camino.
- `config/settings/base.py` y `test.py`: `PII_ENCRYPTION_KEY_CURRENT` (vacío
  => fallback a la variable histórica `PII_ENCRYPTION_KEY`), `PII_
  ENCRYPTION_KEY_PREVIOUS` y `PII_KEY_VERSION_CURRENT` (default 1).
- `apps/audit/services.py`: acción `PII_KEY_ROTATED` (aditiva al catálogo).
- `README.md` (§3 tabla de variables, §13 comandos, §15 criterios) y
  `docs/DEPLOYMENT.md` (§4.4: procedimiento completo de rotación — ventana de
  mantenimiento, backup pg_dump, dry-run, ejecución, verificación, actualización
  manual de .env, reinicio de servicios, retirada de PREVIOUS tras 30 días).

### Contrato
- `openapi.yaml` SIN cambios: el formato del campo es interno; la API sigue
  devolviendo el valor descifrado. `python manage.py spectacular --validate`
  sin errores.

## [1.4.0] — 2026-11-25 — PostgreSQL real como plataforma de pruebas (hallazgo 4 de revisión senior)

### Añadido
- `docs/APPS_AUDIT_DB_COMPAT.md`: informe de auditoría SQLite vs PostgreSQL 16
  de los 17 apps (método, inventario por modelo, SQL crudo vendor-guarded,
  divergencias de ejecución, decisión y evidencia). Resultado: **0 usos** de
  features no portables (ArrayField/HStoreField/GinIndex/contrib.postgres/
  operadores `@>`/`&&`); 16 JSONField usados SOLO como almacenamiento; el
  "ArrayField en SQLite" anticipado por el hallazgo (clases_niza,
  codigos_viena, sinonimos como arrays) no existió — el modelo nació portable.
- `apps/common/tests/test_db_portability.py` (6 guardas ejecutables de la
  decisión, corren en TODOS los carriles): sin campos/índices de
  `django.contrib.postgres`; sin lookups JSON divergentes en el código fuente
  (`payload__contains`, `has_key*`, `overlap`); paridad del transform `Length`
  + CHECK `decision_justification_min_length` (IntegrityError y filtro
  idénticos); fidelidad de round-trip JSONField (acentos/null/bools/anidados);
  la suite por defecto DEBE reportar vendor `postgresql`; búsqueda del
  glosario tolerante a acentos independiente de la collation (`fold_text`).
  Suite: 179 → 185.
- `.github/workflows/ci.yml` (repo raíz): job `backend-test-postgres`
  (autoritativo: service container postgres:16, suite completa, gate de
  cobertura ≥80%), `backend-test-sqlite` (carril rápido con guardas de
  portabilidad) y `backend-lint` (ruff/black bloqueantes, mypy con la deuda
  preexistente en modo visible no bloqueante, spectacular). No se requiere
  job nightly: PostgreSQL se valida en CADA push.

### Deuda declarada (fuera de alcance)
- **mypy**: el baseline del repo arrastraba YA (verificado sobre archivos no
  tocados por este hallazgo) **205 errores** en 43 archivos de
  tests/serializers/models (drift mypy 1.20.2 + django-stubs 5.x, p. ej.
  factory_boy `SubFactory`). Los 3 archivos del hallazgo 4 están limpios.
  Liquidación recomendada en pasada dedicada de tipado; el gate CI la muestra
  sin bloquear (`continue-on-error`).

### Cambiado
- **Decisión (Opción A)**: `pytest` a secas corre sobre PostgreSQL 16 REAL
  (pgserver embebido, sin docker); `TEST_DATABASE_URL` para PostgreSQL externa
  (CI/intranet); `OCPI_TEST_SQLITE=1` carril SQLite rápido explícito. Evidencia:
  suite completa **185 passed en 24.6 s sobre PG real** (los 5 tests
  `postgres_only` del hallazgo 3 dejan de saltarse y las 6 guardas nuevas
  corren) vs 28.9 s en SQLite (179 passed + 6 skips); pgserver: reutilización
  en caliente **0.20 s** (medido), arranque con pgdata existente < 3 s,
  descarga de binarios solo la primera vez.
- `config/settings/test.py`: resolución de vendor PostgreSQL-first (docstring
  con la decisión y las limitaciones declaradas del carril SQLite).
- `config/__init__.py`: bootstrap del vendor de pruebas ANTES de cargar
  `config.settings.*` (único punto fiable por semántica de import de paquetes);
  detección sin efectos colaterales fuera de pytest (`"pytest" in sys.modules`).
- **Eliminados** `config/settings/pgtest.py` y `scripts/pgtest_server.py`
  (subsumidos: un único settings y un único comando; documentado en README §5).
- `conftest.py`: el hook de `postgres_only` solo salta en el carril SQLite
  explícito; docstrings de los tests de auditoría (hallazgo 3) actualizados.
- `pyproject.toml` (descripción del marker `postgres_only`),
  `requirements-dev.txt` (comentario), `README.md` (§5, §5.1 "Base de datos en
  tests", §8, §15) y `docs/DEPLOYMENT.md` (§4.3 índices y consultas).

### Contrato
- `openapi.yaml` SIN cambios: el hallazgo no toca endpoints ni esquemas de la
  API; verificación `python manage.py spectacular --validate` sin errores.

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
