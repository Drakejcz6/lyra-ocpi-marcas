# Manual de usuario — Sistema de Examen Sustantivo de Marcas OCPI

> **Estado:** PLANTILLA — TODO(P0) completar con el contenido real y capturas
> (ver anexo C para la versión resumida). Destinatarios: examinadores y
> administradores de la OCPI.

## 1. Introducción

- Propósito del sistema, alcance (qué automatiza y qué NO: la decisión final
  siempre es del examinador), roles soportados.

## 2. Primeros pasos

- Acceso (`#/login`), recuperación de credenciales, tour de la interfaz
  (sidebar, breadcrumbs, footer), soporte de teclado y accesibilidad.

## 3. Dashboard

- Métricas del panel, filtros, significado de cada indicador
  (`GET /exams` + `dashboard/summary`), zona horaria America/Havana.

## 4. Exámenes

### 4.1 Lista
- Filtros, estados, paginación, búsqueda.

### 4.2 Detalle (pestañas)
- Resumen · Interferencias (score compuesto y desglose visual/fonética/
  semántica/Niza) · Niza · Distintividad · Documentos · Dictamen (borrador,
  congelado, revisiones) · Feedback · Auditoría.
- TODO(P0): capturas `fig-XX-...` por pestaña con instrucciones paso a paso.

## 5. Lotes

- Carga de expedientes en lote, estados, idempotencia (qué pasa si se
  re-subes el mismo lote), límites y throttling.

## 6. Glosario

- Uso del glosario y su efecto en el análisis semántico.

## 7. Administración

- Usuarios y roles · versiones del modelo IA (ACTIVE/SHADOW/ARCHIVED,
  rollback) · retraining · monitoreo · auditoría global.

## 8. Preguntas frecuentes

- TODO(P0): 10 preguntas operativas reales con respuestas.

## 9. Soporte

- Canal de reporte de problemas (placeholder `[email de soporte]`),
  qué incluir en un reporte (captura, ID de examen, hora).
