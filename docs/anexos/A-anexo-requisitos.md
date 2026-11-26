# Anexo A. Requerimientos del sistema

> **Estado:** PLANTILLA — TODO(P0) pegar del PP3 las listas completas de
> RF/RNF. Este anexo es la fuente formal; el capítulo 3 solo resume.

## A.1 Requerimientos funcionales

Tabla con formato: ID · Nombre · Descripción · Actor · Prioridad ·
Caso de uso asociado (ver anexo B).

| ID | Nombre | Descripción | Actor | Prioridad |
|---|---|---|---|---|
| RF-01 | TODO | TODO (ej: autenticación JWT con roles examinador/admin) | examinador | Alta |
| RF-02 | TODO | TODO (ej: carga de expedientes individuales y por lotes idempotentes) | admin | Alta |
| RF-03 | TODO | TODO (ej: análisis de similaridad visual/fonética/semántica/Niza con puntaje compuesto) | sistema | Alta |
| RF-04 | TODO | TODO (ej: preselección de interferencias con revisión human-in-the-loop) | examinador | Alta |
| RF-05 | TODO | TODO (ej: registro de feedback para aprendizaje activo) | examinador | Media |
| RF-06 | TODO | TODO (ej: auditoría append-only consultable por examen) | admin | Alta |
| RF-07 | TODO | TODO (ej: panel de resumen agregado — RNF03 en la práctica) | examinador | Media |
| RF-XX | TODO(P0) | completar con el listado real del PP3 | | |

## A.2 Requerimientos no funcionales

| ID | Categoría | Requisito | Verificación (capítulo 5) |
|---|---|---|---|
| RNF-01 | Seguridad | PII cifrada en reposo; rotación de clave documentada | tests `common/tests/test_rotate_pii_key.py` |
| RNF-02 | Trazabilidad | Auditoría en 4 capas append-only verificable | `verify_audit_chain` + tests `audit/tests/` |
| RNF-03 | Rendimiento | Resumen agregado eficiente sobre 200k registros | `dashboard/tests/test_dashboard_performance.py` (920 ms / 1.4 ms cache) |
| RNF-04 | Confiabilidad | Idempotencia del procesamiento por lotes | `batch/tests/test_batch_idempotency.py` |
| RNF-05 | Contrato | OpenAPI 3.1 sincronizado con frontend | `check_ts_contract.sh` + schemathesis |
| RNF-06 | Accesibilidad | UI accesible (jest-axe en la suite frontend) | Vitest + jest-axe |
| RNF-XX | TODO(P0) | completar con el listado real del PP3 | TODO |

## A.3 Reglas de negocio del examen de marcas

TODO(P0): pegar del PP3 (umbral de disparo de interferencias, taxonomía de
dictamen de la OCPI, criterios de similaridad aceptados, plazos).
