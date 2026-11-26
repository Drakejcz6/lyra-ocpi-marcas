# Guion de defensa (borrador de trabajo)

> **Duración objetivo: 15 min** (ajustar si el tribunal fija otro tiempo).
> Regla: narrar, no leer. Cada bloque cierra con una frase-puente.

## Bloque 0 — Apertura (0:00-1:00)

- Saludo al tribunal, título completo de la tesis, autor y tutor.
- Frase de contexto: "El examen sustantivo de marcas en la OCPI es un proceso
  manual, intensivo y con riesgo de error; esta tesis lo asiste con IA
  manteniendo la decisión final en el examinador".

## Bloque 1 — Problema y objetivos (1:00-3:30)

- TODO(P0): 3 viñetas del problema (volumen, similaridad multidimensional,
  variabilidad humana) con 1 dato institucional del PP3.
- Objetivo general + 4 específicos en una diapositiva.
- Hipótesis de trabajo (narrativa, sin fórmulas aquí; las fórmulas van al
  benchmark).

## Bloque 2 — Solución: arquitectura y motor IA (3:30-6:30)

- TODO(P0): arquitectura general (1 diagrama): backend Django/DRF con
  contrato OpenAPI, motor híbrido (CNN + fonético + semántico + Niza),
  aprendizaje activo por feedback, human-in-the-loop.
- Mencionar las 3 decisiones de arquitectura más defendibles (ADRs):
  auditoría append-only verificable, idempotencia de lotes, PostgreSQL real
  en tests.
- Frase clave: "la IA preselecciona interferencias; el examinador decide y
  el sistema aprende de esa decisión".

## Bloque 3 — Calidad del software (6:30-8:00)

- 259 tests backend sobre PostgreSQL 16 real (85.3% cobertura), carril
  SQLite de portabilidad, schemathesis contra la API real, suite frontend
  Vitest+RTL+jest-axe, contrato TS sincronizado con openapi.yaml.
- Rendimiento del dashboard: ~920 ms primera consulta / ~1.4 ms cacheada
  sobre 200k registros.

## Bloque 4 — Benchmark empírico (8:00-11:30)

- Diseño en 4 puntos: within-subject pareado, 3 examinadores × 40
  expedientes ABBA, gold standard senior κ ≥ 0.8, pre-registro sin cambios.
- Resultados: TODO(P0) H1 tiempo (Δ con IC 95%), H2 error (con IC),
  aceptación IA, κ Fleiss, SUS. Mostrar 2 figuras máximo (boxplot de tiempo
  y matriz de confusión).
- Frase de honestidad científica: "es un estudio piloto con n=3: reportamos
  intervalos de confianza y alcance, no generalización".

## Bloque 5 — Demo en vivo (11:30-13:30)

- TODO(P0): flujo de demo en ≤ 2 min: login → dashboard → detalle de examen
  → pestaña Interferencias (score desglosado) → dictamen → feedback →
  auditoría. Plan B: capturas de `diapositivas/demo/`.

## Bloque 6 — Conclusiones y cierre (13:30-15:00)

- TODO(P0): 4-5 conclusiones (una por objetivo) en una diapositiva.
- Agradecimiento a la OCPI, los examinadores participantes, el tutor y el
  tribunal. Quedar a disposición del tribunal.

## Preguntas del tribunal

Usar el banco preparado: [`preguntas-tribunal.md`](preguntas-tribunal.md).

## Checklist de la víspera

- [ ] Ensayo completo cronometrado ×3 (sin exceder 15 min).
- [ ] Demo probada con datos de `seed_demo` + capturas de respaldo.
- [ ] PDF de diapositivas en `diapositivas/`.
- [ ] Banco de preguntas repasado (todas las respuestas verbalizadas, no leídas).
- [ ] Anexo metodológico impreso.
