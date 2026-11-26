# docs/bibliografia — Referencias bibliográficas

## Fuente única: `referencias.bib`

Todas las referencias de la tesis viven en [`referencias.bib`](referencias.bib)
(BibTeX). El capítulo 08 (`docs/tesis/capitulos/08-referencias.md`) lista las
mismas referencias en **APA 7** para la versión Word; la clave BibTeX es el
puente entre ambos (ej: `landis1977measurement`).

## Reglas

1. Claves BibTeX: `<autor-año><palabra>` en minúsculas sin acentos
   (`bangor2009empirical`, `niza1957nice`).
2. Una entrada = una fuente real que el alumno haya consultado. **No incluir
   entradas "por si acaso"**: el tribunal puede pedir la fuente.
3. Normas APA 7 para el texto: autor (año); cita textual con página;
   lista final ordenada alfabéticamente con sangría francesa.

## Uso con Pandoc (borradores Markdown → DOCX/PDF)

```bash
pandoc docs/tesis/capitulos/*.md \
  --citeproc \
  --bibliography=docs/bibliografia/referencias.bib \
  --csl=docs/bibliografia/apa.csl \          # TODO(P2): descargar "apa-7.csl" de zotero.org/styles
  -o dist/tesis-draft.docx
```

En el texto se cita con la sintaxis de Pandoc: `[@clave]`,
`[@clave, p. 33]`, `[-@clave]`.

## Uso con LaTeX (si se migrara el documento a LaTeX)

```latex
\usepackage[style=apa,backend=biber]{biblatex}
\addbibresource{docs/bibliografia/referencias.bib}
... \cite{landis1977measurement} ...
\printbibliography
```

## Referencias mínimas esperadas del proyecto (comprobar contra el Word PP3)

- Normativa cubana de marcas (Decreto-Ley de Marcas y Otros Signos
  Distintivos y resoluciones OCPI vigentes — TODO(P0) confirmar número/año en
  el marco teórico del PP3).
- Arreglo de Niza (Clasificación Internacional de Productos y Servicios, OMPI)
  y Arreglo de Viena (elementos figurativos) — edición vigente.
- Landis & Koch (1977) — kappa de concordancia.
- Bangor, Kortum & Miller (2009) — escala SUS.
- Hart & Staveland (1988) — NASA-TLX.
- Literatura de similaridad fonética (Soundex/Metaphone/Jaro-Winkler),
  CNN para similaridad visual y aprendizaje activo — TODO(P0) pegar del PP3.
- Documentación oficial: Django 5.2, DRF, Next.js 16, React 19, TanStack
  Query v5, OpenAPI 3.1 (citación de software con versión exacta).
