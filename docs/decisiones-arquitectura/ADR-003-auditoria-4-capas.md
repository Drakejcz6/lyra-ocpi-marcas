# ADR-003: Auditoría en 4 capas con cadena append-only

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** backend (`backend/apps/audit/`)

## Contexto

El examen de marcas es un proceso con efecto legal: cada lectura, análisis,
borrador de dictamen y decisión debe ser trazable y resistente a
manipulación (quién, qué, cuándo, desde dónde). Un log editable no cumple:
un administrador podría alterar registros. Además el tribunal debe poder
auditar la integridad del histórico.

## Decisión

Auditoría en **4 capas**, todas escribiendo en un modelo append-only
(sin UPDATE ni DELETE — garantizado por trigger de base de datos):

1. **Solicitudes**: middleware a nivel de DRF registra el acceso a endpoints
   sensibles (quién consultó qué expediente).
2. **Dominio**: eventos de negocio de alto valor (análisis ejecutado,
   dictamen congelado, decisión registrada, feedback) desde la capa de
   servicios.
3. **Cambios de datos**: señales de modelos para mutaciones críticas.
4. **Integridad**: encadenamiento criptográfico de eventos (hash previo)
   con verificador `manage.py verify_audit_chain` que detecta alteraciones.

La consulta de auditoría expone API con permisos de admin y pestaña
"Auditoría" en el detalle del examen del frontend.

## Consecuencias

**Positivas**
- Trazabilidad end-to-end defendible ante el tribunal y ante la OCPI.
- Inmutabilidad verificable (append-only + cadena de hashes), no solo
  declarativa.
- Evidencia directa para el benchmark (tiempos y acciones del examinador).

**Negativas / costos**
- Volumen de registros: mitigado con retención definida
  (`apps/common/retention.py`) y paginación en la API.
- Tests requieren PostgreSQL real (los triggers no existen en SQLite):
  cubierto por ADR-005; el carril SQLite salta esas pruebas.

## Alternativas consideradas

- **django-auditlog**: cubre señales de modelos, no la cadena criptográfica
  ni el control fino por capas; mantenimiento de dependencia externa para un
  requisito central.
- **Log de archivos / ELK**: fuera del alcance institucional; no es
  consultable por examen ni verificable en BD.
