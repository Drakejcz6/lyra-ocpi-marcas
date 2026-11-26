# docs/figuras — Convención de nombres y uso

## Convención de nombres

```
fig-<NN>-<descripcion-corta>.png
```

- `NN`: número de dos dígitos, correlativo global en la tesis
  (`fig-01`, `fig-02`, ...).
- `descripcion-corta`: kebab-case, ≤ 5 palabras, en español
  (ej: `fig-03-arquitectura-general.png`).
- Formato **PNG**, resolución **300 dpi** para impresión (las capturas de
  pantalla se exportan a escala 2x).
- El número de la figura en el texto (Figura 3. ...) corresponde al orden de
  aparición en el documento, NO al nombre del archivo; el archivo es
  identificable pero la numeración del texto la dicta el capítulo.

## Fuente de cada figura

| Tipo | Herramienta recomendada | Notas |
|---|---|---|
| Arquitectura / ER / casos de uso | drawio / mermaid export | guardar también el fuente editable en `figuras/fuentes/` (opcional) |
| Resultados del benchmark (1-5) | **NO manuales**: las genera `docs/benchmark/scripts/benchmark_analysis.py` → `docs/benchmark/resultados/figuras/` | copiar aquí con su nombre `fig-XX-...` al insertarlas en el capítulo 5 |
| Capturas de la aplicación | screenshot navegador a escala 2x | sin datos personales reales |

## Índice de figuras (mantener)

| Archivo | Figura n.º | Capítulo | Caption APA |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## Captions APA 7

Bajo la imagen, formato: *Figura N*. **Título descriptivo en cursiva tras la
etiqueta** — ver ejemplos listos en
[`../benchmark/plantillas_capitulo.md`](../benchmark/plantillas_capitulo.md)
(figuras 1-5 del capítulo de resultados) y `../anexos/B-anexo-diseno.md`.
