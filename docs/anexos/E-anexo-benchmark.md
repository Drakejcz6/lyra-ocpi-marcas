# Anexo E. Benchmark empírico del sistema con examinadores

> **Estado:** PLANTILLA de presentación. El diseño metodológico completo,
> pre-registrado y SIN modificar tras el Día 1, está en
> [`../benchmark/ANEXO_METODOLOGICO.md`](../benchmark/ANEXO_METODOLOGICO.md).
> Este anexo es la cara pública del experimento en la tesis.

## E.1 Objetivo y alcance

Cuantificar el efecto del sistema de IA sobre el examen sustantivo de marcas
en condiciones realistas: **tiempo por expediente**, **tasa de error contra
gold standard**, **concordancia entre examinadores**, **aceptación de la
propuesta IA** y **usabilidad (SUS)**.

Declaración de alcance: estudio **piloto** dentro-sujeto pareado con
**n = 3 examinadores** de la OCPI y 40 expedientes anonimizados; los
resultados se reportan con intervalos de confianza y NO se generalizan
más allá del contexto estudiado.

## E.2 Hipótesis (formato matemático)

- **H1 (tiempo)**: H0: μ_tratamiento ≥ μ_control vs H1: μ_tratamiento < μ_control
  (t pareada o Wilcoxon según Shapiro-Wilk de las diferencias).
- **H2 (error)**: H0: p_tratamiento ≥ p_control vs H1: p_tratamiento < p_control
  (McNemar exacto sobre pares discordantes).
- Familia primaria declarada: {H1, H2} con corrección de Bonferroni
  (α_ajustado = 0.025). Las demás métricas son exploratorias/descriptivas.

## E.3 Diseño y procedimiento (resumen)

| Elemento | Decisión |
|---|---|
| Diseño | within-subject pareado, contrabalanceo ABBA (2 examinadores AB, 1 BA) |
| Sesiones | 3 por examinador (2 h máx.); lavado ≥ 22 h entre condiciones |
| Calentamiento | 2 expedientes de práctica por sesión (no se analizan) |
| Pausas | cada 5 expedientes |
| Medición del tiempo | log del sistema (tratamiento) / cronómetro externo (control) — sin auto-reporte |
| Gold standard | consenso de 2 seniors ajenos, κ ≥ 0.8, sellado hasta el fin |
| Muestra | 40 expedientes estratificados por clase Niza (top-5) × tipo de signo |
| Análisis | `docs/benchmark/scripts/benchmark_analysis.py` (Shapiro-Wilk → t pareada/Wilcoxon, d_z bootstrap, McNemar, κ Fleiss, SUS, sensibilidad) |

Cronograma operativo D1-D5: [`../benchmark/protocolo.md`](../benchmark/protocolo.md).

## E.4 Aspectos éticos

- Consentimiento informado firmado
  ([`../benchmark/consentimiento_informado.md`](../benchmark/consentimiento_informado.md)),
  participación voluntaria, derecho a retirarse (regla ITT/PP).
- Anonimización: códigos E1-E3 y EXP-XXX; política de datos en
  [`../benchmark/datos/README.md`](../benchmark/datos/README.md).
- Ningún dictamen del experimento tiene efecto legal real.

## E.5 Plantillas de resultados (APA 7)

Las tablas 1-8 (caracterización, examinadores, descriptivos, hipótesis con
p/tamaño de efecto/IC 95%, matriz de confusión, SUS) y los captions de las
figuras 1-5 (boxplot de tiempos, tasas de error, matriz de confusión,
aceptación IA, SUS) están listos en
[`../benchmark/plantillas_capitulo.md`](../benchmark/plantillas_capitulo.md) —
rellenar con `docs/benchmark/resultados/` (Día 4) y pegar la narrativa en
`../tesis/capitulos/05-resultados.md`.

## E.6 Checklist de validez (resumen)

- **Interna**: contrabalanceo, lavado, gold standard sellado, medición
  objetiva del tiempo, ITT declarado.
- **Externa**: single-site, n=3 → alcance piloto explícito; réplicas
  multi-site recomendadas (`ROADMAP.md`).
- **Constructo**: gold standard con κ ≥ 0.8; SUS/TLX con referencias
  validadas; error operacionalizado contra consenso senior.
- **Conclusión**: potencia limitada declarada; inferencia basada en IC;
  análisis de sensibilidad excluyendo al examinador menos experimentado.

## E.7 Materiales entregados con este anexo

- `consentimiento_informado.md` (firmas) · `guion_examinador.md` (instrucciones
  literales + hojas de registro) · `scripts/benchmark_analysis.py` (análisis
  completo, validado con datos ficticios — evidencia en `resultados_demo/`)
  · CSVs de ejemplo en `datos/`.
