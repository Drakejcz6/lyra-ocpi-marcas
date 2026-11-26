# Anexo C. Manual de usuario (resumen)

> **Estado:** PLANTILLA — versión resumida para el anexo. El manual completo
> y navegable vive en [`../manuales/manual-usuario.md`](../manuales/manual-usuario.md).
> TODO(P0): pegar del PP3 y añadir capturas a `docs/figuras/`.

## C.1 Roles y acceso

- **Examinador**: workspace diario (dashboard, exámenes, dictámenes).
- **Administrador**: usuarios, lotes, glosario, versiones de modelo,
  retraining, monitoreo, auditoría.
- Acceso: `#/login` con credenciales institucionales (JWT; los tokens viven
  solo en memoria del navegador).

## C.2 Flujo del examinador (tarea principal)

1. Abrir un examen pendiente (`#/exams`).
2. Revisar la pestaña **Resumen** (datos del signo y clases Niza).
3. Estudiar **Interferencias** preseleccionadas por la IA (score compuesto y
   desglose por vía: visual/fonética/semántica/Niza).
4. Contrastar **Niza** (afinidad) y **Distintividad**.
5. Revisar **Documentos** del expediente.
6. Redactar el **Dictamen** (borrador asistido; congelar revisión).
7. Registrar la **Decisión** final (human-in-the-loop: la IA nunca decide).
8. Opcional: dejar **Feedback** (alimenta el aprendizaje activo).
9. Consultar **Auditoría** del examen (trazabilidad completa).

## C.3 Flujo del administrador

TODO(P0): usuarios y roles · carga por lotes (idempotente) · glosario ·
versiones del modelo IA (ACTIVE/SHADOW/ARCHIVED, rollback) · retraining ·
monitoreo · consulta de auditoría global.

## C.4 Preguntas frecuentes de uso

TODO(P0): 6-10 preguntas operativas reales (recuperar contraseña, qué hacer
si la IA no propone interferencias, cómo interpretar el ScoreBadge, etc.).

## C.5 Capturas

TODO(P0): insertar `fig-XX-login.png`, `fig-XX-dashboard.png`,
`fig-XX-detalle-examen.png`, `fig-XX-interferencias.png`, ...
