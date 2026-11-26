# Capítulo 2. Marco teórico

> **Estado:** PLANTILLA — TODO(P0) pegar el contenido del PP3 y completar las
> citas (claves BibTeX en `docs/bibliografia/referencias.bib`).

## 2.1 Propiedad industrial y régimen de marcas en Cuba

- TODO(P0): pegar del PP3: definiciones de marca y signos distintivos,
  derechos conferidos, y el marco legal cubano aplicable
  (TODO(P0): confirmar número/año exactos del Decreto-Ley de Marcas y Otros
  Signos Distintivos y las resoluciones de la OCPI citadas en el PP3).
- Clasificaciones internacionales: **Arreglo de Niza** (45 clases de
  productos/servicios) y **Arreglo de Viena** (elementos figurativos).
  TODO(P0): indicar la edición vigente usada por la OCPI.

## 2.2 El examen sustantivo de marcas

- TODO(P0): pegar del PP3 la teoría del examen: motivos absolutos
  (distintividad, prohibiciones) y motivos relativos (anterioridades,
  riesgo de confusión).
- **Riesgo de confusión** = similaridad del signo (fonética, visual,
  conceptual) × afinidad de productos/servicios. TODO(P0): citar la doctrina
  usada por la OCPI y su operación en IPAS/CESTO.
- TODO(P0): describir el flujo formal del dictamen OCPI (plazos, notificación,
  recursos) tal como aparece en el PP3.

## 2.3 Similaridad de signos: fundamentos computables

- **Fonética**: TODO(P0) teoría de los algoritmos fonéticos usados por el
  motor (Soundex/Metaphone/Jaro-Winkler o los que implemente
  `backend/apps/interference`) y justificación en el contexto hispanohablante.
- **Visual**: TODO(P0) fundamentos de redes neuronales convolucionales (CNN)
  y embeddings visuales para similaridad de logotipos; citar las arquitecturas
  del PP3 y `backend/docs/REAL_AI_ENGINE.md`.
- **Semántica**: TODO(P0) PLN para similaridad conceptual
  (embeddings de texto, glosario terminológico — `backend/apps/glossary`).
- **Niza/afinidad**: TODO(P0) criterio de afinidad entre clases y productos.

## 2.4 Aprendizaje automático y aprendizaje activo

- TODO(P0): pegar del PP3 la teoría del aprendizaje supervisado aplicado y
  del **aprendizaje activo** (selección informativa de ejemplos, bucle de
  reentrenamiento). Mapear al bucle real: feedback del examinador
  (`backend/apps/feedback`) → retraining (`backend/apps/admin_ops`) →
  versiones del modelo (`backend/apps/model_registry`).

## 2.5 Sistemas de apoyo a la decisión y human-in-the-loop

- TODO(P0): teoría de human-in-the-loop y automatización con supervisión
  humana; por qué el dictamen final SIEMPRE es del examinador (marco legal y
  de responsabilidad). Citas del PP3.

## 2.6 Estado del arte y experiencias internacionales

- TODO(P0): pegar la revisión del PP3 (herramientas de oficinas de PI:
  búsqueda visual de similaridad en EUIPO, sistemas de asistencia USPTO/
  otras oficinas; trabajos académicos de similaridad de marcas).
  Cerrar con la brecha que cubre esta tesis.

## 2.7 Conclusiones del marco teórico

TODO(P0): 1 párrafo que justifique la combinación elegida
(CNN + fonético + semántico + Niza + aprendizaje activo + HITL) como
consecuencia directa de la teoría revisada.
