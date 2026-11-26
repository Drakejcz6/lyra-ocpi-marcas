# SECURITY.md — Política de seguridad

## Versiones soportadas

| Versión | Soporte | Notas |
|---|---|---|
| 1.10.x | Soportada (ciclo de tesis + defensa) | rama `main` y tags `v1.10.*` |
| < 1.10 | No soportada | solo histórico del CHANGELOG |

Al publicarse la versión final de la tesis, se anunciará aquí la política de
mantenimiento posterior (probablemente "best effort" por parte del autor).

## Reportar una vulnerabilidad

**NO abras un issue público** para vulnerabilidades. Usa cualquiera de estas
vías (en orden de preferencia):

1. **GitHub Security Advisory privado**: pestaña *Security → Report a
   vulnerability* del repositorio
   (`https://github.com/USUARIO-PLACEHOLDER/ocpi-marcas-tesis/security/advisories`).
2. **Correo al autor**: `[email del autor]` (placeholder — completar antes de
   publicar el repo) con asunto `[SECURITY] <resumen>`.
3. Vía el tutor: `[email del tutor]` (placeholder).

Incluye: descripción, pasos de reproducción o PoC, versión/commit afectado
(`git rev-parse HEAD`), impacto estimado. **Compromiso de respuesta: 7 días**
con acuse de recibo y evaluación inicial.

## Alcance y superficie sensible

Áreas de especial cuidado en este proyecto:

- **Cifrado de PII** (`backend/apps/common/crypto.py`): los campos
  identificables se cifran en reposo; la rotación de clave se hace con el
  comando `rotate_pii_key` (ver `FAQ.md`). Nunca reportar claves por correo:
  usar el canal privado.
- **Auditoría append-only** (`backend/apps/audit/`): cadena verificable con
  `manage.py verify_audit_chain`; cualquier método de mutación silenciosa es
  una vulnerabilidad crítica.
- **Motor IA** (`backend/apps/ai_engine/`): solo modelos registrados y
  aprobados en la allowlist del `model_registry` (ADR-006); carga de modelos
  no registrados = vulnerabilidad.
- **Throttling** (`backend/apps/common/throttling.py`, `accounts`): el login y
  las operaciones costosas están limitados; saltárselo sin credenciales es
  reportable.
- **Contrato**: respuestas con códigos/contenidos no documentados en
  `openapi.yaml` detectables con `scripts/run_schemathesis.sh`.

## Datos personales y expedientes reales

- El repositorio **no contiene datos reales** de solicitantes ni expedientes
  de la OCPI. Los CSVs de `docs/benchmark/datos/` son ficticios o
  anonimizados según la política de `docs/benchmark/datos/README.md`.
- Si detectas datos personales en cualquier parte del repo (incluida la
  historia git), repórtalo por la vía privada **de inmediato**: es incidente
  de máxima prioridad y se procederá a la reescritura de historia si procede.

## Prácticas de seguridad del proyecto

- Secrets solo via variables de entorno (`.env` ignorado; `.env.example` como
  plantilla documental).
- Tests sobre PostgreSQL 16 real para validar triggers append-only y
  restricciones que SQLite no reproduce (ADR-005).
- Análisis estático semanal con CodeQL (`.github/workflows/codeql.yml`) y
  actualizaciones de dependencias semanales con Dependabot.
- CI de contrato: schema fuzzing con schemathesis en cada push.
