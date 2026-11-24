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
- [x] Throttling en `/auth/login` y `/auth/refresh`; CORS restringido por env.
- [x] HSTS 1 año + subdominios + preload, cookies seguras, `X_FRAME_OPTIONS=DENY`,
      `SECURE_SSL_REDIRECT` (prod).
- [x] Cabecera `X-Forwarded-Proto` confiable solo tras el proxy (`SECURE_PROXY_SSL_HEADER`).
- [x] Sin secretos en código: todo por entorno; `.env` fuera del repo.
- [ ] Rotación periódica de `SECRET_KEY`/`PII_ENCRYPTION_KEY` (procedimiento institucional).

## 4. Operación

| Tarea | Comando |
|---|---|
| Migraciones | `docker compose exec web python manage.py migrate` |
| Verificar auditoría | `docker compose exec web python manage.py verify_audit_chain` (cron diario recomendado) |
| Backup BD | `docker compose exec db pg_dump -U ocpi ocpi > backup_$(date +%F).sql` |
| Restaurar | `docker compose exec -T db psql -U ocpi ocpi < backup.sql` |
| Logs | `docker compose logs -f web worker beat` |
| Cola/reintentos | tareas con `autoretry_for` + backoff; monitorear `celery` via flower opcional |

## 5. Monitoreo

- Healthcheck Docker: `GET /api/v1/health` (ya configurado en el compose/Dockerfile).
- Métricas de negocio: `GET /api/v1/admin/monitoring` (precisión/recall/F1 por versión,
  tasa de aceptación, casos de baja confianza, deriva) — visible en el frontend (ADMIN/SUPERVISOR).
- Integridad: alertar si `verify_audit_chain` retorna != 0.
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
