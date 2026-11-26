# Banco de preguntas del tribunal (plantilla de preparación)

> **Cómo usar:** para cada pregunta, escribir la respuesta propia en ≤ 6
> líneas y ENSAYARLA verbalmente. La columna "pista" guía la estructura de la
> respuesta; la respuesta final debe sonar a tesis propia, no leída.

| # | Pregunta | Área | Pista de respuesta | Respuesta propia (completar) |
|---|---|---|---|---|
| 1 | ¿Por qué aprendizaje activo y no solo un modelo entrenado una vez? | IA | el dominio cambia (nuevas marcas); el feedback del examinador reduce el costo de etiquetado; versiones ACTIVE/SHADOW con rollback | TODO |
| 2 | ¿Cómo garantizas que la IA no dicte el dictamen? | HITL / legal | decisión final siempre del examinador; dictamen congelado con revisión; auditoría append-only traza quién decidió qué | TODO |
| 3 | ¿Qué validez tiene un benchmark con 3 examinadores? | Metodología | diseño piloto declarado; potencia limitada → IC y tamaños de efecto, no solo p; within-subject maximiza poder con n pequeño; sensibilidad leave-one-out | TODO |
| 4 | ¿Por qué PostgreSQL real en los tests? | Calidad | triggers append-only y restricciones que SQLite no reproduce; ADR-005; carril SQLite solo para portabilidad | TODO |
| 5 | ¿Cómo evitas que una versión mala del modelo llegue a producción? | IA / ops | allowlist de modelos (ADR-006), registro de versiones con estados, shadow mode antes de ACTIVE, rollback | TODO |
| 6 | ¿Qué pasa si el sistema falla en medio de una sesión/lote? | Confiabilidad | idempotencia pesimista de lotes (ADR-004), incidentes ITT en el benchmark, degradación controlada si Redis cae | TODO |
| 7 | ¿Cómo proteges los datos personales de los solicitantes? | Seguridad | PII cifrada en reposo con rotación de clave; auditoría; datos del benchmark anonimizados (E1-E3, EXP-XXX) | TODO |
| 8 | ¿Por qué Django/DRF y no otra pila? | Arquitectura | TODO(P0): completar con la justificación del PP3 (madurez, DRF+OpenAPI, ecosistema) | TODO |
| 9 | ¿Por qué el frontend usa un adapter Mock/Http? | Arquitectura | ADR-002: desarrollo desacoplado del backend, tests deterministas, demo sin infraestructura | TODO |
| 10 | ¿Cómo sabes que tu motor IA es mejor que una búsqueda tradicional (IPAS/CESTO)? | IA / benchmark | comparación empírica directa: mismo gold standard, misma tarea, tiempo y error medidos; el control del benchmark ES el proceso manual | TODO |
| 11 | ¿Cuál es la tasa de aceptación de la propuesta IA y qué significa la sobrediencia? | IA / sesgo | TODO(P0): cifras del benchmark; sobrediencia = aceptar la IA sin verificación independiente → riesgo de automatización del sesgo | TODO |
| 12 | ¿Cómo escalaría el sistema a todo el volumen de la OCPI? | Ops | Celery para análisis en cola, cache del dashboard (1.4 ms sobre 200k), lotes idempotentes, índices y paginación | TODO |
| 13 | ¿Qué parte del código no es tuya / qué librerías usas? | Ética | TODO(P0): listar librerías clave y por qué no se considera "uso de IA genérica" sino sistema propio | TODO |
| 14 | Si te dan 6 meses más, ¿qué haces primero? | Visión | ROADMAP: benchmark multi-site + longitudinal del aprendizaje activo; integración productiva controlada | TODO |
| 15 | ¿Cómo se integra el sistema con los sistemas existentes (IPAS/CESTO)? | Institucional | TODO(P0): completar con la estrategia del PP3 (importación/exportación, alcance de esta versión) | TODO |

## Preguntas "trampa" típicas (preparar respuesta corta)

- "¿Esto reemplaza al examinador?" → No: preselección asistida; la decisión
  legal sigue siendo humana.
- "¿Puedes mostrar el error de la IA sin gold standard?" → No se puede
  medir error sin referencia: por eso el gold standard consensuado (κ ≥ 0.8).
- "¿El SUS de 3 personas sirve?" → Es evidencia preliminar; se interpreta
  con IC y se recomienda replicar con más usuarios.
- "¿Por qué no usaste un LLM grande para todo?" → TODO(P0): costo,
  determinismo, privacidad de datos institucionales, control fino por vías.
