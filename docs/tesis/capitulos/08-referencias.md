# Referencias bibliográficas

> **Estado:** PLANTILLA — TODO(P0) generar desde `docs/bibliografia/referencias.bib`
> (fuente única) en formato **APA 7**, orden alfabético, sangría francesa.

## Cómo generar la lista (recomendado)

```bash
pandoc --citeproc \
  --bibliography=docs/bibliografia/referencias.bib \
  --csl=docs/bibliografia/apa.csl \
  docs/tesis/capitulos/08-referencias.md -o /tmp/referencias.docx
```

O copiar manualmente cada entrada del `.bib` traducida a APA 7.

## Verificación cruzada (checklist)

- [ ] Toda cita in-text de los capítulos 1-5 tiene entrada aquí (y al revés).
- [ ] La normativa cubana citada (Decreto-Ley de Marcas y Otros Signos
      Distintivos + resoluciones OCPI) coincide con la del marco teórico.
- [ ] Arreglo de Niza y Arreglo de Viena citados con la edición usada.
- [ ] Metodología estadística citada: Landis & Koch (1977), Bangor et al.
      (2009), Hart & Staveland (1988).
- [ ] Software citado con versión exacta: Django 5.2, DRF 3.16, PostgreSQL 16,
      Next.js 16, React 19, TypeScript 5, TanStack Query v5, OpenAPI 3.1,
      schemathesis, Vitest.
- [ ] Formato APA 7 uniforme (sangría francesa en el Word final).

## Lista (pegar aquí en APA 7)

TODO(P0): pegar la lista completa generada desde el .bib.
