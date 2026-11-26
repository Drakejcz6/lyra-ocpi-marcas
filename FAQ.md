# FAQ.md — Preguntas frecuentes

## Uso y conexión

### ¿Cómo conecto el frontend al backend real?
En `frontend/.env.local`: `NEXT_PUBLIC_USE_MOCKS=false` y reinicia
`bun run dev`. La SPA usará el `HttpApiClient` contra la API Django
(`/api/v1`). Con `true` usa el `MockApiClient` (demo sin backend). Detalle:
`docs/decisiones-arquitectura/ADR-002-adapter-api.md` e `INSTALL.md` §4.

### ¿Dónde está el benchmark empírico?
En `docs/benchmark/`. Empieza por `README.md`; el diseño completo es
`ANEXO_METODOLOGICO.md`; el análisis es
`scripts/benchmark_analysis.py` (validado con los CSV ficticios de
`datos/`); la evidencia de la corrida de prueba está en `resultados_demo/`.

### ¿Cómo regenero los tipos TypeScript del contrato?
```bash
cd backend && FRONTEND_DIR=../frontend sh scripts/check_ts_contract.sh --update
```
El script usa openapi-typescript sobre `openapi.yaml` (fuente de verdad) y
sobrescribe `frontend/src/shared/types/generated.ts`. Sin `--update` solo
compara y falla si diverge.

## Motor de IA

### ¿Cómo cambio/añado el motor de IA real?
Los proveedores de cálculo están enumerados en el registry del engine
(`backend/apps/ai_engine/registry.py` + `interfaces.py`); añadir uno nuevo
es un cambio de código revisado (no configuración runtime) — así lo exige el
ADR-006 (allowlist). El flujo completo: implementar el proveedor → registrar
la versión en `model_registry` → validar en SHADOW → promover a ACTIVE. El
stub determinista (`ai_engine/stub.py`) existe para tests y demos.

### ¿Cómo se despliega una nueva versión del modelo?
Feedback de examinadores (`apps/feedback`) → job de retraining
(`apps/admin_ops`) → nueva versión registrada con estados
ACTIVE/SHADOW/ARCHIVED y rollback seguro (`apps/model_registry`). Nunca se
carga un artefacto que no esté en el registry.

## Operación y seguridad

### ¿Cómo roto la clave de cifrado PII?
```bash
cd backend && uv run python manage.py rotate_pii_key
```
El comando re-cifra los campos PII a la clave nueva (con soporte de prefijo
de versión para transición sin downtime). Ver los tests
`backend/apps/common/tests/test_rotate_pii_key.py` para el comportamiento
exacto y `SECURITY.md` para el canal de incidentes.

### ¿Cómo verifico que la auditoría no fue alterada?
```bash
cd backend && uv run python manage.py verify_audit_chain
```
Recorre la cadena append-only (hash encadenado) y reporta la primera
inconsistencia si existe.

### ¿Qué pasa si Redis se cae?
En desarrollo el backend degrada a cache en memoria local y Celery en modo
eager (documentado en `backend/scripts/run_schemathesis.sh`); en producción
revisa `REDIS_URL` y la política de `backend/docs/DEPLOYMENT.md`. La verdad
de estado vive siempre en PostgreSQL.

## Repositorio y entrega

### ¿Cómo genero el .zip de entrega?
```bash
bash scripts/verify_repo.sh      # exit 0 antes de empaquetar
bash scripts/package_project.sh  # Linux/macOS/WSL2
python scripts/package_project.py  # Windows
```
Resultado: `dist/OCPI-Marcas-Tesis-v{VERSION}-{fecha}.zip` + `.sha256` +
`VERSION.txt` interno con el manifiesto SHA-256. Flags: `--no-overwrite`,
`--exclude-tests`, `--include-docs-only` (ver `scripts/README.md`).

### ¿Por qué `verify_repo.sh` me dice que falta `frontend/package.json`?
Porque el layout final del monorepo espera el código del frontend dentro de
`frontend/`. En entornos de autoría donde el frontend vive en la raíz se
puede ejecutar `FRONTEND_DIR=. bash scripts/verify_repo.sh`. En la máquina
final, mueve el proyecto Next.js a `frontend/`.

### ¿Cómo se publica un release?
```bash
git tag v1.10.0 && git push origin v1.10.0
```
El workflow `release.yml` empaqueta con `package_project.sh` y publica el
.zip + SHA-256 en la página de releases de GitHub.

### ¿Puedo publicar el repo público?
Solo sin datos de expedientes reales ni secretos (revisa `SECURITY.md` y la
nota institucional del `LICENSE`: la reutilización productiva puede requerir
autorización de la OCPI).

## Tesis

### ¿Dónde pego el contenido del Word PP3?
Cada plantilla de `docs/tesis/capitulos/` y `docs/anexos/` tiene TODOs
específicos ("pegar sección X del PP3"). El mapeo completo está en
`docs/tesis/README.md`. Las cifras de resultados se copian SOLO desde
`docs/benchmark/resultados/`.

### ¿Cómo cito este proyecto?
`CITATION.cff` (CFF 1.2.0) y el bloque BibTeX del `README.md` raíz.
