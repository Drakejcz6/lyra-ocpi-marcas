# docs/ — Índice general de la documentación

Este directorio concentra **toda la documentación de la tesis** (el código
documenta su propio detalle en `backend/docs/` y `frontend/README.md`).

```
docs/
├── README.md                     ← este índice
├── tesis/                        # Documento de la tesis
│   ├── README.md                 # Mapeo del Word "PP3 ..." a capítulos Markdown
│   ├── capitulos/                # 00-resumen ... 08-referencias (plantillas con TODOs)
│   └── pdf/                      # Exportaciones Word→PDF datadas del documento oficial
├── anexos/                       # A requisitos · B diseño · C manual usuario ·
│                                 # D manual instalación · E benchmark
├── figuras/                      # fig-XX-descripcion.png (convención en su README)
├── tablas/                       # tabla-XX-descripcion.md (formato APA)
├── bibliografia/                 # referencias.bib + guía de citación
├── benchmark/                    # Benchmark empírico con examinadores OCPI
│   ├── README.md                 # Índice y flujo de trabajo del benchmark
│   ├── protocolo.md              # Protocolo operativo resumido (D1-D5)
│   ├── ANEXO_METODOLOGICO.md     # Pre-registro completo (diseño, potencia, validez)
│   ├── consentimiento_informado.md
│   ├── guion_examinador.md
│   ├── plantillas_capitulo.md    # Tablas 1-8 APA + captions figuras 1-5
│   ├── scripts/benchmark_analysis.py   # Análisis estadístico ejecutable
│   ├── datos/                    # CSVs reales anonimizados + ejemplos *_ejemplo.csv
│   ├── resultados/               # Salida real del análisis (Día 4)
│   └── resultados_demo/          # Evidencia validada con datos ficticios
├── defensa/                      # guion-defensa.md · preguntas-tribunal.md · diapositivas/
├── manuales/                     # manual-usuario · manual-tecnico · manual-instalacion
└── decisiones-arquitectura/      # ADR-001 ... ADR-006 + índice
```

## Qué leer según quién seas

| Lector | Empieza por |
|---|---|
| Tutor / tribunal | `tesis/README.md` → `tesis/capitulos/05-resultados.md` → `benchmark/ANEXO_METODOLOGICO.md` |
| Desarrollador que retoma el proyecto | `../INSTALL.md` → `decisiones-arquitectura/README.md` → `../backend/docs/REAL_AI_ENGINE.md` |
| Examinador participante del benchmark | `benchmark/consentimiento_informado.md` → `benchmark/guion_examinador.md` |
| Personal de la OCPI que despliega | `manuales/manual-instalacion.md` → `../backend/docs/DEPLOYMENT.md` |

## Estado de completitud

Plantillas con TODOs: `tesis/capitulos/*`, `anexos/*`, `manuales/*`,
`defensa/preguntas-tribunal.md`. Contenido final pendiente del documento Word
PP3 y de la ejecución real del benchmark (ver `../DELIVERABLES.md`).

## Reglas transversales

1. Español en documentación; inglés solo en código/config.
2. Sin datos personales: códigos E1-E3 y EXP-XXX (ver
   `benchmark/datos/README.md`).
3. Cifras de resultados solo desde `benchmark/resultados/` (generadas por el
   script), nunca escritas a mano.
4. Todo cambio relevante de arquitectura genera un ADR nuevo numerado.
