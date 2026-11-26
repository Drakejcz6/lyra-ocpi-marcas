# Anexo B. Diseño del sistema

> **Estado:** PLANTILLA — TODO(P0) pegar del PP3 los diagramas y exportarlos
> a `docs/figuras/` (convención `fig-XX-descripcion.png`, 300 dpi).

## B.1 Arquitectura general

- Figura: TODO `fig-XX-arquitectura-general.png`
  (backend DRF + Celery + Redis + PostgreSQL 16 · motor IA · frontend Next.js ·
  nginx/docker).
- TODO(P0): narrar el diagrama en 1-2 párrafos (flujo de una solicitud de
  examen desde la UI hasta la decisión del examinador).

## B.2 Modelo de datos (ER)

- Figura: TODO `fig-XX-diagrama-er.png`
  (entidades principales: usuario, expediente/examen, marca, interferencia,
  dictamen, decisión, feedback, versión de modelo, lote, evento de auditoría).
- TODO(P0): lista de relaciones clave y restricciones relevantes
  (append-only de auditoría, unicidad de decisión por examen).

## B.3 Casos de uso

- Figura: TODO `fig-XX-casos-uso.png`
- Actores: Examinador, Administrador, Sistema (motor IA), Scheduler (Celery).
- TODO(P0): describir los casos de uso del PP3 y enlazar a los RF del anexo A.

## B.4 Mockups / pantallas

- TODO(P0): capturas o mockups de: login, dashboard, lista de exámenes,
  detalle del examen con pestañas (interferencias, Niza, distintividad,
  documentos, dictamen, feedback, auditoría), lotes, glosario,
  administración (versiones de modelo, retraining, monitoreo).
- Nota de diseño: Tailwind 4 + shadcn/ui (New York), tema institucional teal,
  responsive mobile-first, footer sticky.

## B.5 Diseño del motor IA

- Figura: TODO `fig-XX-motor-ia.png` (pipeline: preprocesamiento →
  CNN visual / fonético / semántico / Niza → fusión de puntajes →
  preselección → feedback → retraining → model_registry).
- TODO(P0): pegar del PP3 la explicación y los pesos de cada vía.

## B.6 Flujo del benchmark empírico

- Figura: TODO `fig-XX-flujo-benchmark.png` (cronograma D1-D5 y asignación
  ABBA) — remite al anexo E.
