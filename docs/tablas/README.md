# docs/tablas — Convención de tablas (APA 7)

## Convención de nombres

```
tabla-<NN>-<descripcion-corta>.md
```

- `NN`: número de dos dígitos correlativo global (`tabla-01`, ...).
- Cada archivo `.md` contiene la tabla en formato Markdown **más** su caption
  APA y nota al pie, para que pueda pegarse al capítulo con copy-paste.
- Las tablas 1-8 del capítulo de resultados ya están definidas en
  [`../benchmark/plantillas_capitulo.md`](../benchmark/plantillas_capitulo.md)
  — no duplicarlas aquí; este directorio aloja el resto (metodología,
  despliegue, comparativas de tecnologías, etc.).

## Formato APA 7 (adaptado a tesis)

1. Etiqueta **Tabla N** (negrita) encima de la tabla.
2. Título descriptivo en cursiva justo debajo de la etiqueta.
3. Encabezados de columna concisos; alineación simple (sin celdas fusionadas).
4. **Nota.** debajo: abreviaturas (N = ..., M = ..., DE = ...), tamaño de
   muestra, fuente de los datos (`Fuente: elaboración propia` o
   `Fuente: docs/benchmark/resultados/tablas/tabla3_descriptivos.csv`).
5. Los valores nunca se escriben a mano: se copian de la salida del script.

## Plantilla de archivo

```markdown
**Tabla N**

*<Título descriptivo de la tabla>*

| Col A | Col B | Col C |
|---|---|---|
| ... | ... | ... |

*Nota.* N = ...; M = media; DE = desviación estándar. Fuente: ...
```

## Índice de tablas (mantener)

| Archivo | Tabla n.º | Capítulo | Título |
|---|---|---|---|
| TODO | TODO | TODO | TODO |
