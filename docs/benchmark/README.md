# docs/benchmark — Benchmark empírico del sistema con examinadores OCPI

Evaluación empírica del sistema con **3 examinadores reales de la OCPI**:
diseño dentro-sujeto pareado, gold standard por consenso senior y análisis
estadístico reproducible.

## Mapa de la carpeta

| Archivo / carpeta | Qué es |
|---|---|
| `ANEXO_METODOLOGICO.md` | **Pre-registro completo** del diseño (secciones 1-8): muestra, gold standard, hipótesis, procedimiento, análisis, validez, riesgos, cronograma. NO se modifica tras el Día 1. |
| `protocolo.md` | Versión operativa resumida para ejecutar (checklists D1-D5). |
| `consentimiento_informado.md` | Plantilla de consentimiento + cuestionario de caracterización. |
| `guion_examinador.md` | Instrucciones literales neutrales + hoja de tiempos + hoja de respuesta + hoja de incidentes + debriefing. |
| `plantillas_capitulo.md` | Tablas 1-8 APA 7 y captions de figuras 1-5 listas para pegar en el capítulo 5. |
| `scripts/benchmark_analysis.py` | Análisis estadístico ejecutable de punta a punta (validado con datos ficticios). |
| `datos/` | CSVs del experimento. Los `*_ejemplo.csv` son **ficticios** y ejecutables. Política de anonimización en `datos/README.md`. |
| `resultados/` | Salida REAL del análisis (Día 4). Vacía hasta la ejecución (`.gitkeep`). |
| `resultados_demo/` | Evidencia validada de la corrida con datos ficticios (13 tablas + 5 figuras + informe). |

## Flujo de trabajo

```bash
# 0. Antes del Día 1 — validar el pipeline con datos ficticios:
cd docs/benchmark
python3 scripts/benchmark_analysis.py datos/datos_ejemplo.csv \
    --gold datos/gold_ejemplo.csv --sus datos/sus_ejemplo.csv --tlx datos/tlx_ejemplo.csv \
    --salida resultados_demo

# 1. Día 1 — gold standard (2 seniors) + consentimientos + selección de expedientes
python3 scripts/benchmark_analysis.py datos/gold_standard.csv --gold

# 2. Días 2-3 — sesiones con examinadores (guion_examinador.md en mano)

# 3. Día 4 — limpieza de datos y análisis real:
python3 scripts/benchmark_analysis.py datos/datos_benchmark.csv \
    --gold datos/gold_standard.csv --sus datos/sus.csv --tlx datos/tlx.csv \
    --salida resultados

# 4. Día 5 — pegar resultados en plantillas_capitulo.md → capítulo 05 de la tesis
```

Requisitos de Python: `pandas scipy statsmodels numpy matplotlib seaborn`
(están en las dependencias de análisis; el script avisa qué falta).

## Reglas del experimento

1. El protocolo es un **pre-registro práctico**: nada se cambia tras iniciar
   las sesiones; cualquier desviación se documenta en la hoja de incidentes.
2. Los datos reales se anonimizan **antes** de salir del cuaderno de campo
   (`datos/README.md`).
3. Ninguna cifra entra a la tesis a mano: solo desde `resultados/`.
4. Si algo falla (examinador abandona, κ < 0.8, sistema caído), aplicar el
   **plan B** de `ANEXO_METODOLOGICO.md` §7 y documentarlo.
