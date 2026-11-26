# Resumen

> **Estado:** PLANTILLA — TODO(P0) pegar y pulir desde el Word PP3.
> Regla: el resumen se escribe AL FINAL, cuando los resultados de
> `docs/benchmark/resultados/` estén cerrados.

## Estructura obligatoria (150-250 palabras en español)

1. **Contexto** (1-2 líneas): examen sustantivo de marcas en la OCPI,
   volumen de solicitudes y proceso manual actual (IPAS/CESTO).
   - TODO(P0): pegar del PP3 los datos institucionales del contexto
     (años de demora media, número de examinadores, etc.).
2. **Problema**: similaridad de signos requiere comparación
   visual/fonética/semántica intensiva, con tasa de error humano y demoras
   por volumen.
   - TODO(P0): NO citar todavía "5-10% de error humano" como afirmación
     cerrada: referirse a los resultados del benchmark (capítulo 5) que la
     cuantifican empíricamente.
3. **Objetivo**: desarrollar un modelo de IA con aprendizaje activo que
   automatice la preselección de interferencias del examen de marcas con
   bucle human-in-the-loop.
4. **Método**: arquitectura (backend Django/DRF + motor híbrido CNN/fonético/
   semántico/Niza; frontend Next.js) + evaluación empírica
   (estudio piloto dentro-sujeto con 3 examinadores de la OCPI, 20
   expedientes/condición, gold standard por consenso senior).
5. **Resultados**: TODO(P0) 2-3 cifras clave con IC y p-valor de
   `docs/benchmark/resultados/tablas/` (tiempo por examen, tasa de error,
   aceptación de la propuesta IA, SUS).
6. **Conclusiones**: TODO(P0) 1-2 frases alineadas con `06-conclusiones.md`.

## Abstract (inglés)

TODO(P0): traducir el resumen final (no traducir literal: adaptar terminología
"trademark substantive examination", "active learning", "human-in-the-loop").
- **Keywords:** TODO(P0) 4-6 en inglés alineadas con las palabras clave.

## Palabras clave (español)

examen de marcas · inteligencia artificial · aprendizaje activo ·
human-in-the-loop · propiedad industrial
TODO(P0): confirmar la lista final contra la carátula del PP3.
