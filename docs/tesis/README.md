# docs/tesis — Documento de la tesis y su mapeo a Markdown

Este directorio gestiona el **texto de la tesis**. La fuente de trabajo del
autor es el documento Word:

> **`PP3 Julio Cesar Drake González.docx`** (documento principal, con figuras,
> tablas, anexos y bibliografía dispersos).

## Mapeo Word PP3 → archivos de este directorio

| Sección del Word PP3 | Archivo destino | Estado |
|---|---|---|
| Carátula, tribunal, dedicatoria | *(no se versionan en el repo; solo PDF final)* | — |
| Resumen + abstract + palabras clave | [`capitulos/00-resumen.md`](capitulos/00-resumen.md) | plantilla |
| Cap. 1: Introducción (entidad OCPI, área funcional, situación actual, problema, objetivos, hipótesis, métodos, estructura) | [`capitulos/01-introduccion.md`](capitulos/01-introduccion.md) | plantilla |
| Cap. 2: Marco teórico (marcas, examen sustantivo, IA, aprendizaje activo, HITL) | [`capitulos/02-marco-teorico.md`](capitulos/02-marco-teorico.md) | plantilla |
| Cap. 3: Materiales y métodos (metodología de desarrollo, tecnologías, diseño del benchmark) | [`capitulos/03-materiales-metodos.md`](capitulos/03-materiales-metodos.md) | plantilla |
| Cap. 4: Desarrollo de la solución (arquitectura, backend, motor IA, frontend) | [`capitulos/04-desarrollo.md`](capitulos/04-desarrollo.md) | plantilla |
| Cap. 5: Evaluación de resultados (pruebas, benchmark empírico, SUS) | [`capitulos/05-resultados.md`](capitulos/05-resultados.md) + [`../benchmark/plantillas_capitulo.md`](../benchmark/plantillas_capitulo.md) | plantilla + tablas APA |
| Conclusiones | [`capitulos/06-conclusiones.md`](capitulos/06-conclusiones.md) | plantilla |
| Recomendaciones / trabajo futuro | [`capitulos/07-recomendaciones.md`](capitulos/07-recomendaciones.md) + [`../../ROADMAP.md`](../../ROADMAP.md) | plantilla |
| Referencias bibliográficas | [`capitulos/08-referencias.md`](capitulos/08-referencias.md) + [`../bibliografia/referencias.bib`](../bibliografia/referencias.bib) | plantilla |
| Anexos | [`../anexos/`](../anexos/README.md) (A-E) | plantillas |
| Figuras | [`../figuras/`](../figuras/README.md) | `fig-XX-descripcion.png` |
| Tablas | [`../tablas/`](../tablas/README.md) | `tabla-XX-descripcion.md` |

## Flujo de trabajo recomendado (Word ↔ Markdown)

El autor escribe/revisa en Word (formato institucional); el repo mantiene la
**estructura** y el **contenido versionable** en Markdown.

1. **Pegar contenido**: cada capítulo Markdown tiene TODOs explícitos del tipo
   `TODO(P0): pegar sección X del PP3 (páginas ...)`. Pega, ajusta referencias
   cruzadas y marca el TODO como hecho (`[x]` al final del archivo).
2. **Exportar el Word a PDF** en cada iteración formal y dejarlo en `pdf/`:
   - `pdf/PP3-v1.docx.pdf`, `pdf/PP3-v2.docx.pdf`, ... (naming libre pero
     datado). El PDF es el entregable al tutor; el Markdown es la fuente
     controlada.
3. **Figuras/tablas nuevas**: generar en `docs/figuras/` y `docs/tablas/`
   siguiendo sus convenciones, y referenciarlas desde el capítulo
   (`![Figura 3. Interferencias detectadas](../figuras/fig-03-interferencias.png)`).
4. **Bibliografía**: mantener `docs/bibliografia/referencias.bib` como fuente
   única de referencias; el capítulo 08 referencia esas claves.

## Generar un documento único desde Markdown (opcional, Pandoc)

```bash
cd docs/tesis
pandoc capitulos/*.md ../anexos/[A-E]*.md \
  -o ../../dist/tesis-draft.docx \
  --reference-doc=plantilla-cujae.docx \   # TODO(P2): crear la plantilla institucional
  --citeproc --bibliography=../bibliografia/referencias.bib \
  --csl=../bibliografia/apa.csl \          # TODO(P2): descargar APA 7 CSL
  --number-sections
```

> El PDF final para el tribunal se exporta **desde Word** (formato oficial),
> no desde Pandoc; Pandoc es solo para borradores versionables.

## Reglas

- Los capítulos no repiten el detalle del código: referencian
  (`backend/...`, `frontend/...`, ADRs) y contienen la narrativa académica.
- Nada de datos personales: los resultados del benchmark usan códigos
  (E1-E3, EXP-001...). Ver `docs/benchmark/datos/README.md`.
- Cualquier cifra de resultados proviene SIEMPRE de
  `docs/benchmark/resultados/` (salida del script), nunca se escribe a mano.
