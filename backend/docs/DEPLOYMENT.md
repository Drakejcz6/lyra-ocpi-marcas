# Plan de despliegue en la intranet OCPI

## 1. Requisitos

- Docker Engine 24+ y docker compose v2 en un host Linux de la intranet.
- TLS 1.3 terminado en el edge (nginx del compose o el proxy institucional).
- Volúmenes persistentes para PostgreSQL (`pgdata`), `media/` (poderes, PDFs) y `staticfiles/`.

## 2. Puesta en marcha

```bash
cp .env.example .env
# Producción obligatoria:
#   SECRET_KEY=<aleatoria>        PII_ENCRYPTION_KEY=<32 bytes b64>
#   ALLOWED_HOSTS=ocpi-api.ocpi.cu
#   CORS_ALLOWED_ORIGINS=https://ocpi-marcas.ocpi.cu
#   SECURE_SSL_REDIRECT=true (default en prod.py)
docker compose up -d                # db+redis+web+worker+beat, healthcheck /api/v1/health
docker compose exec web python manage.py seed_demo   # solo demo; en prod omitir
```

Servicios: `web` (gunicorn 3 workers), `worker` (celery, concurrency 2),
`beat` (cron de feedback), `db` (postgres:16), `redis` (redis:7),
`nginx` opcional (`--profile nginx`, sirve `/static/` y `/media/`,
`client_max_body_size 50m` para lotes y poderes).

## 3. Checklist de seguridad (RNF05-RNF07)

- [x] JWT: access 15 min, refresh 7 días con rotación + blacklist.
- [x] Contraseñas Argon2; validadores de complejidad.
- [x] PII cifrada en reposo (AES-256-GCM) en Applicant/Representative.
- [x] Throttling con límites documentados y justificados (README §16.1): login
      5/min, refresh 10/min, anon 30/min, user 200/h, batch 5/h, retrain 2/h,
      rollback 5/h, jobs (polling del frontend) 300/min; identidad del cliente
      real tras proxy con `NUM_PROXIES` (default 1). CORS restringido por env.
- [x] Uploads validados por MAGIC BYTES (hallazgo P2.3): lista blanca
      PDF/PNG/JPEG vía libmagic (`python-magic`; `libmagic1` en la imagen),
      coherencia extensión↔contenido↔MIME declarado y tope
      `UPLOAD_MAX_MB` (10 por defecto); rechazo `400 INVALID_FILE_TYPE`.
      Extensión opcional de antivirus (NO activa por defecto): si la
      institución dispone de clamd, añadir en `apps/common/validators.py`
      un hook post-magic (`clamd.InetStreamSocket(...)`, `instream(file)`)
      y rechazar con el mismo código en respuesta a `FOUND` — la operación
      es independiente del resto de la validación y el test doble que hoy
      la cubre (`test_upload_exe_disguised_as_pdf_rejected`) queda como
      contrato del rechazo.
- [x] Health checks profundos para operación en intranet (hallazgo P2.10):
      `/health/db`, `/health/redis`, `/health/celery` (sondas 200/503) y
      `/health/full` (agregado, ADMIN o `X-Internal-Health-Token`); uso en
      monitoreo en §5.
- [x] HSTS 1 año + subdominios + preload, cookies seguras, `X_FRAME_OPTIONS=DENY`,
      `SECURE_SSL_REDIRECT` (prod).
- [x] Cabecera `X-Forwarded-Proto` confiable solo tras el proxy (`SECURE_PROXY_SSL_HEADER`).
- [x] Sin secretos en código: todo por entorno; `.env` fuera del repo.
- [x] Allowlist anti-RCE para `AI_ENGINE_CLASS`: `get_ai_engine()` valida la ruta
      contra `AI_ENGINE_ALLOWLIST` ANTES de importarla; override por env var solo
      con `DEBUG=true`; fail-fast de producción al arrancar (README §11.1).
- [x] Permisos de archivos sensibles verificados al arranque (`docker/entrypoint.sh`
      advierte si `.env` no es 600 con `DEBUG=false`; checklist completo en §4.5).
- [x] Idempotencia de escritura: `Idempotency-Key` obligatoria en `POST /decision`,
      `/feedback` y `/batch` (opcional en `/analysis`, `/retrain`, `/rollback`);
      respuestas 2xx cacheadas 24 h y reenvíos marcados con `X-Idempotent-Replay`.
- [x] Auditoría append-only a nivel de BD: triggers PostgreSQL (migración
      `0002_audit_append_only`) + guardas ORM + rol de app sin `UPDATE`/`DELETE`
      sobre `audit_auditevent` (ver §4.2).
- [ ] Rotación periódica de `SECRET_KEY`/`PII_ENCRYPTION_KEY` (procedimiento institucional).

## 4. Operación

| Tarea | Comando |
|---|---|
| Migraciones | `docker compose exec web python manage.py migrate` |
| Verificar auditoría | `docker compose exec web python manage.py verify_audit_chain` (cron diario recomendado; exit 0 OK · exit 1 cadena rota · exit 2 triggers ausentes) |
| Backup BD | `docker compose exec db pg_dump -U ocpi ocpi > backup_$(date +%F).sql` |
| Restaurar | `docker compose exec -T db psql -U ocpi ocpi < backup.sql` |
| Logs | `docker compose logs -f web worker beat` |
| Cola/reintentos | tareas con `autoretry_for` + backoff; monitorear `celery` via flower opcional |

### 4.1 Redis: persistencia obligatoria (AOF) y plan de contingencia

Redis es broker de Celery, caché de jobs/dashboard y **almacén de idempotencia
y candados** (`apps/common/idempotency.py`, `apps/common/locks.py`). Por eso:

- **Configuración mínima en producción**: `appendonly yes` (`--appendonly yes`
  en el servicio `redis` de docker-compose o `appendonly yes` + `appendfsync
  everysec` en redis.conf). Sin AOF, un reinicio de Redis pierde:
  - las claves de idempotencia → un reintento de red posterior al reinicio
    podría duplicar una decisión/feedback/lote ya ejecutado (trade-off
    documentado y aceptado solo como último recurso);
  - los candados lógicos de análisis/re-entrenamiento (se auto-expiran por TTL:
    600 s por análisis, 2 h para retrain) y el estado de jobs del frontend.
- **Advertencia operativa**: vaciar Redis (`FLUSHALL`, `redis-cli --scan
  --pattern 'ocpi:idempotency:*' | xargs redis-cli del`) invalida toda la
  garantía de no-duplicación retroactiva; hacerse solo en ventanas de
  mantenimiento y documentando la operación.
- **Contingencia si Redis cae**: el backend degrada controlado — las
  operaciones se ejecutan sin idempotencia ni candados y se registran warnings
  `Cache no disponible...` (los endpoints siguen respondiendo, nunca con 500).
  La restricción UNIQUE de BD (`unique_decision_per_exam`,
  `unique_retrainjob_single_running`) sigue protegiendo los invariantes duros
  aunque Redis esté fuera de servicio.
- **TTL por defecto**: `IDEMPOTENCY_TTL_SECONDS=86400` (24 h) configurable por
  entorno; `IDEMPOTENCY_ENABLED=false` apaga la capa en emergencias.

### 4.2 Auditoría append-only: permisos del rol de la app

La inmutabilidad de `audit_auditevent` es defensa en profundidad de 4 capas
(README §8): hash chain → guardas ORM → triggers PostgreSQL → **permisos**.
Los triggers se crean con `manage.py migrate` (migración
`0002_audit_append_only`, reversible); esta sección es la capa 4, la única que
sigue protegiendo la tabla si alguien dropeara los triggers.

**Checklist de permisos del rol de la app (obligatorio en producción):**

- El rol que usa `DATABASE_URL` del backend (en adelante `ocpi_app`) NO debe
  poder `UPDATE`/`DELETE` sobre `audit_auditevent`; solo `INSERT` y `SELECT`:

```sql
REVOKE UPDATE, DELETE ON audit_auditevent FROM ocpi_app;
-- (opcional, endurecimiento extra) denegar también TRUNCATE y REFERENCES:
REVOKE TRUNCATE, REFERENCES, TRIGGER ON audit_auditevent FROM ocpi_app;
GRANT INSERT, SELECT ON audit_auditevent TO ocpi_app;
```

- Verificación posterior (debe devolver 0 filas):

```sql
SELECT privilege_type FROM information_schema.table_privileges
WHERE grantee = 'ocpi_app' AND table_name = 'audit_auditevent'
  AND privilege_type IN ('UPDATE', 'DELETE', 'TRUNCATE');
```

- La migración que CREA los triggers es DDL: ejecutar `manage.py migrate` con
  un rol DDL (p. ej. `ocpi_migrations` o el superusuario del compose) distinto
  del rol de runtime `ocpi_app`. El entrypoint del compose ya ejecuta migrate
  con el rol del `DATABASE_URL`: en producción usar `DATABASE_URL` del rol DDL
  para el paso de migración y el rol restringido para el servicio `web`.
- `verify_audit_chain` requiere solo `SELECT` sobre `audit_auditevent` y
  `information_schema.triggers`: puede correr con `ocpi_app` (cron diario
  recomendado; alertar en cualquier exit != 0 — exit 2 = triggers ausentes,
  indica manipulación del schema o migración sin aplicar).
- Backups (`pg_dump`) y restauración no se ven afectados (solo leen); la
  restauración reconstruye tabla y triggers con `migrate` ya aplicado en el
  dump (los triggers se incluyen en `pg_dump` como DDL).
- NOTA: ni triggers ni REVOKE impiden el bypass de un SUPERUSUARIO con
  `session_replication_role = replica`; contra ese actor único queda la capa 1
  (hash chain verificable externamente). Por eso el superusuario de la BD debe
  reservarse al DBA institucional y el rol de la app nunca debe ser
  superusuario (default del compose solo para desarrollo).

### 4.3 Índices y consultas: nota de base de datos (hallazgo 4)

El informe de compatibilidad (docs/APPS_AUDIT_DB_COMPAT.md) certificó que el
esquema es 100% portable SQLite/PostgreSQL: **no hay ArrayField, HStoreField,
GinIndex ni ningún índice de `django.contrib.postgres`**; los 16 JSONField se
usan solo como almacenamiento de resultados (IA/auditoría/lotes), sin
consultas por claves. Implicaciones operativas:

- **Índices en producción**: solo B-tree estándar (`models.Index`,
  `db_index=True`, constraints parciales `UNIQUE ... WHERE`). No requiere
  mantenimiento especial (autovacuum por defecto basta para el volumen
  esperado: cientos de miles de expedientes).
- **Si algún día se consultara por claves JSON** (p. ej. filtrar
  `interference.similarity_types`): PostgreSQL exige `GinIndex` sobre la
  columna jsonb y SQLite no lo soporta — es la divergencia que la guarda
  `test_no_divergent_json_or_array_lookups_in_source` bloquea. La regla del
  proyecto: búsquedas de texto libre por `search_text` denormalizado +
  `icontains` (patrón `glossary`, con `fold_text` para acentos), nunca por
  claves JSON.
- **Collation**: `icontains`/`ORDER BY` en PostgreSQL dependen del locale de
  la BD (compose: default C.UTF-8 del alpine). Las búsquedas orientadas a
  usuarios pasan por texto plegado (`fold_text`): el locale no altera
  resultados. Al crear la BD de producción con `createdb`/initdb, dejar el
  locale por defecto del contenedor y NO usar `C` explícito si se planea
  ordenar alfabéticamente en español.
- **Tests = producción**: la suite corre por defecto sobre PostgreSQL 16 real
  (pgserver embebido bajo pytest; service container en CI). Las migraciones y
  triggers que se validan en cada push son exactamente los de producción;
  no existe un dialecto "de pruebas" distinto.
- La guard `test_default_test_vendor_is_postgresql` falla si la suite por
  defecto dejara de correr sobre PostgreSQL (regresión silenciosa del
  entorno de pruebas).

### 4.4 Rotación de la clave PII (AES-256-GCM, hallazgo 5)

La PII (Applicant.tax_id, Representative.document_id) se cifra con AES-256-GCM
y un **keyring multi-versión** (envelope encryption simplificada,
`apps/common/crypto.py`): cada valor se almacena como
`vN:<nonce||ciphertext||tag>`, donde `vN` identifica la generación de la clave.
Variables: `PII_ENCRYPTION_KEY_CURRENT` (vigente), `PII_ENCRYPTION_KEY_PREVIOUS`
(generación N-1, solo mientras existan datos sin re-cifrar) y
`PII_KEY_VERSION_CURRENT` (N entero).

**Procedimiento paso a paso (ventana de mantenimiento):**

1. **Ventana**: agendar parada de `web`/`worker`/`beat` (los servicios en
   ejecución usan el keyring anterior; durante la rotación los datos pasan a
   la nueva generación y no deben leerse con claves desactualizadas).
2. **Backup previo** (obligatorio):
   `pg_dump -Fc -U ocpi -d ocpi > backup-pre-rotacion-$(date +%F).dump`
3. **Dry-run** (valida la clave y cuenta filas por generación, sin escribir):

```bash
NEW_KEY=$(python -c "import os,base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
python manage.py rotate_pii_key --new-key "$NEW_KEY" --dry-run
```

4. **Ejecución real** (re-cifra TODAS las columnas cifradas por batches
   atómicos de 500; un fallo revierte el batch y aborta con exit 1; es
   re-ejecutable):

```bash
python manage.py rotate_pii_key --new-key "$NEW_KEY" --batch-size 500
```

   El comando imprime el resumen (filas por tabla, tiempo, versión nueva) y
   registra el evento de auditoría `PII_KEY_ROTATED`.
5. **Verificación** (los valores ya están en `v(N+1):` y descifran):

```bash
python manage.py shell -c "
from apps.exams.models import Applicant, Representative
a = list(Applicant.objects.values_list('tax_id', flat=True)[:10])
r = list(Representative.objects.values_list('document_id', flat=True)[:10])
print('descifrados OK:', sum(1 for v in a + r if v and not v.startswith('v')), '/', len(a + r))
"
```

6. **Actualizar `.env`** (PASO MANUAL — el comando no toca archivos):

```env
PII_ENCRYPTION_KEY_CURRENT=<clave nueva>
PII_ENCRYPTION_KEY_PREVIOUS=<clave anterior (la que era CURRENT)>
PII_KEY_VERSION_CURRENT=<N+1>
```

7. **Reiniciar servicios** (`docker compose up -d --force-recreate web worker
   beat` o el equivalente de la intranet) y verificar `GET /api/v1/health`.
8. **Retirar PREVIOUS tras 30 días** (período de convivencia para backups y
   procesos diferidos): eliminar la variable `PII_ENCRYPTION_KEY_PREVIOUS` del
   `.env` y reiniciar. La verificación de integridad del paso 5 debe repetirse
   ANTES de retirarla (si existieran datos vN-1, el descifrado fallará con
   `PIIKeyVersionError` explícito — nunca silencioso).

**Notas operativas:**
- El descifrado de PII exige el rol con UPDATE sobre `exams_applicant` /
  `exams_representative` (la restricción de §4.2 aplica SOLO a
  `audit_auditevent`; no entra en conflicto).
- La rotación NO rompe el contrato del frontend: el formato interno del campo
  cambia, la API sigue devolviendo el valor descifrado.
- Nueva rotación futura: repetir el procedimiento (v(N+1) -> v(N+2)); solo se
  soporta una generación previa simultánea — todos los datos deben estar en la
  generación vigente antes de volver a rotar (el dry-run del paso 3 lo
  verifica con el inventario por generación).
- `rotate_pii_key --dry-run` es seguro en producción (solo lecturas).

### 4.5 Permisos de archivos sensibles (checklist de hardening)

El `.env` concentra los secretos (`SECRET_KEY`, `PII_ENCRYPTION_KEY*`) y un
punto de ejecución de código (`AI_ENGINE_CLASS`, mitigado con allowlist:
README §11.1). Su lectura no autorizada es el paso previo de varios vectores,
así que el archivo es un activo sensible con permisos mínimos:

- **Permisos obligatorios en el host de despliegue** (bare-metal/virtualenv o
  repo montado): `chmod 600 .env && chown root:root .env` — lectura/escritura
  solo para root y para el proceso de la app vía su cuenta de servicio
  (en el contenedor el proceso corre como usuario no-root `ocpi`, UID 1000).
- **Verificación** (debe responder `-rw------- root root`):
  `stat -c "%a %U:%G" .env`
- **El image build NO incluye el `.env`** (`.dockerignore` lo excluye): en
  compose las variables llegan por `env_file:` al entorno del proceso, no como
  archivo — mantener esa separación; nunca copiar el `.env` dentro de la
  imagen ni a un volumen compartido.
- **Verificación automática**: `docker/entrypoint.sh` emite un warning claro
  en los logs si con `DEBUG=false` el `.env` existe y no es `600` (cubre
  despliegues bare-metal y bind-mounts; en compose el archivo no viaja y no
  hay nada que verificar). Tratar el warning como incidencia prioritaria.
- **Resto de archivos sensibles**: `media/` (poderes notariales con PII) y
  `pgdata` pertenecen a los contenedores con volúmenes dedicados — no exponer
  por NFS/Samba a usuarios que no sean el servicio de backup institucional;
  los dumps `pg_dump` en el host con `chmod 600` y borrado seguro tras la
  restauración.
- **Rotación post-incidente**: si el `.env` pudo ser leído por un tercero,
  rotar `SECRET_KEY` y `PII_ENCRYPTION_KEY` (procedimiento §4.4) y re-desplegar;
  la allowlist de `AI_ENGINE_CLASS` garantiza que incluso una manipulación del
  archivo no convertida en PR no puede introducir una ruta de motor arbitraria.

## 5. Monitoreo

### 5.1 Health checks (hallazgo P2.10)

| Endpoint | Qué verifica | Auth | Uso recomendado |
|---|---|---|---|
| `GET /api/v1/health` | Proceso vivo (shallow, SIEMPRE 200) | ninguna | liveness de Docker/nginx |
| `GET /api/v1/health/db` | `SELECT 1` a PostgreSQL (con latencia) | ninguna | readiness de `web` (healthcheck del compose) |
| `GET /api/v1/health/redis` | `PING` a Redis (broker/cache/idempotencia) | ninguna | alerta temprana de degradación de idempotencia/candados (§4.1) |
| `GET /api/v1/health/celery` | `inspect().ping()` de workers (timeout 2 s) | ninguna | cola de análisis/re-entrenamiento operativa |
| `GET /api/v1/health/full` | Agregado de los 3 (200 solo si TODOS ok, detalle por componente) | ADMIN o `X-Internal-Health-Token` | sondeo institucional (Prometheus/Zabbix) y diagnóstico |

- Las sondas individuales son públicas por diseño (el healthcheck de Docker
  y los probes de nginx no tienen JWT) pero NO exponen secretos: nombre,
  estado, latencia y mensaje de error acotado (200 chars, sin stacktrace ni
  cadena de conexión).
- `/health/full` queda restringido porque agrega el estado completo de la
  infraestructura: nginx lo protege con `allow <red-interna>` + el header
  `X-Internal-Health-Token` (bloque comentado en `nginx/default.conf`), y el
  backend compara el token en tiempo constante con `HEALTH_INTERNAL_TOKEN`.

**Prometheus (Blackbox Exporter o `http_get` prober)**:

```yaml
# prometheus.yml (extracto): una sonda por componente + agregado.
scrape_configs:
  - job_name: "ocpi-health-full"
    metrics_path: /api/v1/health/full
    params:
      # token compartido con el .env del backend; nginx también puede inyectarlo
    headers:
      X-Internal-Health-Token: "${HEALTH_INTERNAL_TOKEN}"
    static_configs:
      - targets: ["ocpi-api.ocpi.cu"]
    scrape_interval: 30s
```

Reglas de alerta sugeridas (`up == 0` o HTTP != 200):

| Alerta | Condición | Prioridad |
|---|---|---|
| OCPIHealthDBDown | `/health/db` != 200 por 2 min | P1 (sin BD no hay servicio) |
| OCPIHealthRedisDown | `/health/redis` != 200 por 5 min | P2 (degrada idempotencia/candados, ver §4.1) |
| OCPIHealthCeleryDown | `/health/celery` != 200 por 5 min | P2 (análisis/lotes/retrain encolados sin procesar) |
| OCPIHealthFullDown | `/health/full` != 200 | misma prioridad del componente peor |

**Zabbix (agente HTTP)**: item `web.page.get` contra `/api/v1/health/full` con
header `X-Internal-Health-Token` en la pestaña HTTP del item; trigger
`{host:web.content.regexp("\"status\":\"ok\"")}=0` → severidad High. Para el
detalle por componente, items por endpoint (`/health/db`, `/health/redis`,
`/health/celery`) y trigger por componente.

**Logs (Loki/ELK)**: los fallos de sondas se registran como WARNING en el
logger `ocpi.health` y los rechazos de uploads en `ocpi.uploads` — alertar en
picos sostenidos de cualquiera de los dos (`rate({job="ocpi"} | logger="ocpi.health" |= "DOWN" > 3/min`).

- Healthcheck Docker del compose (hallazgo P2.10): `web` usa `/health/db`
  (readiness real), `worker` usa `celery -A config inspect ping` (el worker no
  sirve HTTP; sonda equivalente vía broker) y `beat` usa su PID file (corrige
  el `unhealthy` heredado del HEALTHCHECK de imagen, que apunta a un puerto
  HTTP que beat no atiende).
- Métricas de negocio: `GET /api/v1/admin/monitoring` (precisión/recall/F1 por versión,
  tasa de aceptación, casos de baja confianza, deriva) — visible en el frontend (ADMIN/SUPERVISOR).
- Integridad: alertar si `verify_audit_chain` retorna != 0
  (exit 1 = cadena rota; **exit 2 = triggers append-only ausentes**
  → manipulación del schema o migración `0002` sin aplicar, prioridad máxima).
- **Cache del dashboard (Redis, TTL 60 s):** `GET /api/v1/dashboard/summary` sirve un
  resumen agregado cacheado con key `dashboard:summary:v1` (prefijo `ocpi`). Impacto
  operativo:
  - Latencia esperada p95 < 100 ms en caliente; picos de cálculo solo una vez por minuto
    (1 llamada agrega en SQL; el resto lee de Redis) — no debería verse CPU de BD
    sostenida por el panel.
  - Invalidación automática por señal `post_save` de `Exam` y al completar
    `run_analysis`: tras cambios de estado la primera lectura recalcula (una vez).
  - Si se vacía Redis (restart/FLUSH), no hay pérdida de datos: solo una recomputación
    al siguiente GET (p95 medido < 1 s sobre 200k expedientes; ver README §6).
  - Métrica sugerida para el monitoreo: ratio `GET /dashboard/summary` por minuto debe ser
    ~1 recomputación por agente activo; > 60 recalculaciones/min indica invalidación
    masiva (p. ej. carga por lotes) y es esperable durante seeds.

## 6. Actualizaciones

```bash
git pull
docker compose build
docker compose up -d          # entrypoint aplica migraciones automáticamente
```

Rollback de la app: redeploy de la imagen anterior; el rollback del MODELO se hace
desde el frontend (ADMIN → versiones → rollback) con la guardia de F1 del backend.

### 5.2 Alertas operativas: ADMIN_ALERT_EMAIL y webhook (hallazgo P2.6)

Cuando la guardia de F1 aborta el despliegue de un modelo reentrenado
(`RetrainJob.status=ABORTED`), el backend notifica por hasta tres canales
best-effort (log JSON + email + webhook) con idempotencia garantizada por el
campo `RetrainJob.alert_sent_at` (migración `0003`): reintentos del task o
doble ejecución NUNCA duplican la alerta.

**Variables (`.env` / docker-compose):**

```bash
# Email del operador (obligatorio para el canal email; default admin@ocpi.cu).
ADMIN_ALERT_EMAIL=admin@ocpi.cu
# Webhook opcional (Slack/Teams/Telegram bridge). Vacío => canal desactivado.
ADMIN_ALERT_WEBHOOK=
# SMTP real en producción (en dev el backend console imprime el email).
EMAIL_HOST=correo.ocpi.cu
EMAIL_PORT=587
EMAIL_HOST_USER=ocpi-alertas
EMAIL_HOST_PASSWORD=********   # SecretManager / .env con permisos 600
EMAIL_USE_TLS=true
DEFAULT_FROM_EMAIL=ocpi@ocpi.cu
```

**Adaptador Slack/Teams:** el cuerpo del webhook es el JSON genérico
`{"event": "MODEL_DEPLOY_ABORTED", "retrain_job_id": ..., "new_f1": ...,
"threshold": ...}`. Los incoming webhooks de Slack/Teams esperan
`{"text": "..."}`: coloque un bridge (p. ej. una función serverless o un
`curl` intermedio) que envuelva el payload, o configure el adaptador en el
propio gateway del webhook. El envío es POST con timeout de 5 s; un fallo de
red se registra como `WARNING event=ALERT_SEND_FAILED` y no revierte el job.

**Cómo probar las alertas (sin esperar un aborto real):**

```bash
# 1. En dev (EMAIL_BACKEND console): forzar un RetrainJob ABORTED y reclamar la alerta.
docker compose exec web python manage.py shell -c "
from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.admin_ops.services import notify_retrain_aborted
job = RetrainJob.objects.create(trigger='MANUAL', status=RetrainStatus.ABORTED,
                                 error_message='prueba de alerta')
print('enviada:', notify_retrain_aborted(retrain_job_id=str(job.pk), new_f1=0.72, threshold=0.76))
"
#    Esperado en stdout: 'enviada: True' + el email impreso por el backend console.
# 2. Segunda llamada con el MISMO job: 'enviada: False' (idempotencia por alert_sent_at).

# 3. En producción (SMTP real), ídem con ALERTA dirigida a ADMIN_ALERT_EMAIL;
#    verificar la recepción y la línea JSON en los logs del worker:
docker compose logs worker | grep 'MODEL_DEPLOY_ABORTED'
```

**Consumo desde monitoreo (Loki/ELK):** alerta sobre la línea
`{job="ocpi-worker"} |= "MODEL_DEPLOY_ABORTED"` ( WARNING ). El log estructurado
emite UNA línea JSON por alerta; `ALERT_SEND_FAILED` indica que un canal
(email/webhook) falló — revisar SMTP o el endpoint del webhook.

**Prueba end-to-end del aborto (guardia de F1) en un entorno de staging:**
disparar `POST /api/v1/admin/retrain` con una versión ACTIVE cuyo
`metrics.f1` sea notablemente superior al de la nueva simulación es
determinista vía la semilla del job; la forma controlada es el snippet del
punto 1 (el mismo servicio `notify_retrain_aborted` que invoca la tarea).
