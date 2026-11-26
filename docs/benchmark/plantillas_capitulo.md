# Plantillas del Capítulo de Evaluación de Resultados (APA 7) + Esqueleto del Capítulo

**Cómo usar:** reemplazar los valores `⟨...⟩` por los resultados reales del script (`resultados/tablas/*.md`). Las cifras que aparecen en gris entre corchetes `[DEMO: ...]` provienen de los **datos ficticios** de `datos/datos_ejemplo.csv` y solo ilustran el formato — **no son resultados reales**.

**Convención APA 7 (adaptada a tesis):** "Tabla N" en negrita encima, título en cursiva debajo de la etiqueta, nota al pie de la tabla con abreviaturas y fuentes. Las figuras van tras su primera mención en el texto.

---

## PARTE A — Plantillas de tablas

### Tabla 1 — Caracterización de la muestra de expedientes

```
Tabla 1
Distribución de Expedientes de la Muestra por Clase Niza y Tipo de Signo (N = 20)
```

| Clase Niza | Denominativo | Figurativo | Mixto | Total |
|---|---:|---:|---:|---:|
| ⟨clase 1⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ |
| ⟨clase 2⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ |
| ⟨clase 3⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ |
| ⟨clase 4⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ |
| ⟨clase 5⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ |
| **Total** | ⟨n⟩ | ⟨n⟩ | ⟨n⟩ | **20** |

*Nota.* Selección aleatoria estratificada por las clases Niza de mayor frecuencia del flujo de OCPI. Fuente: registro de selección (anexo metodológico, §1.3).
`[DEMO: 6 expedientes — ver resultados_demo/tablas/tabla1_muestra.md]`

### Tabla 2 — Perfil de los examinadores

```
Tabla 2
Caracterización de los Examinadores Participantes (N = 3)
```

| Examinador | Experiencia (años) | Orden de condiciones | Sesiones completadas | Datos utilizados |
|---|---:|---|---|---|
| E1 | ⟨n⟩ | Tratamiento → Control (BA) | ⟨n/3⟩ | ⟨completos/parciales⟩ |
| E2 | ⟨n⟩ | Control → Tratamiento (AB) | ⟨n/3⟩ | ⟨completos/parciales⟩ |
| E3 | ⟨n⟩ | Control → Tratamiento (AB) | ⟨n/3⟩ | ⟨completos/parciales⟩ |

*Nota.* Orden contrabalanceado (2 AB, 1 BA). Los identificadores se anonimizaron; el orden BA se asignó al examinador de mayor experiencia. Si hubo abandono o sesión reprogramada, indicarlo aquí.
`[DEMO: E1 12 años, E2 8, E3 4]`

### Tabla 3 — Estadísticos descriptivos por condición

```
Tabla 3
Estadísticos Descriptivos por Condición Experimental
```

| Variable | Condición | n | M | DE | Mdn | IQR | Rango |
|---|---|---:|---:|---:|---:|---:|---|
| Tiempo (min) | Control | ⟨n⟩ | ⟨M⟩ | ⟨DE⟩ | ⟨Mdn⟩ | ⟨IQR⟩ | ⟨min-max⟩ |
| Tiempo (min) | Tratamiento | ⟨n⟩ | ⟨M⟩ | ⟨DE⟩ | ⟨Mdn⟩ | ⟨IQR⟩ | ⟨min-max⟩ |
| Tasa de error (%) | Control | ⟨n⟩ | ⟨%⟩ | — | — | — | IC 95% [⟨lo⟩, ⟨hi⟩]ᵃ |
| Tasa de error (%) | Tratamiento | ⟨n⟩ | ⟨%⟩ | — | — | — | IC 95% [⟨lo⟩, ⟨hi⟩]ᵃ |
| Aceptación IA (%) | Tratamiento | ⟨n⟩ | ⟨%⟩ | — | — | — | IC 95% [⟨lo⟩, ⟨hi⟩]ᵃ |
| TLX crudo (0-100) | Control | ⟨3⟩ | ⟨M⟩ | — | — | — | — |
| TLX crudo (0-100) | Tratamiento | ⟨3⟩ | ⟨M⟩ | — | — | — | — |

*Nota.* ᵃ Intervalo de confianza de Wilson. M = media; DE = desviación estándar; Mdn = mediana; IQR = rango intercuartílico. Fuente: `tabla3_descriptivos.csv`.
`[DEMO: tiempo control M=13.73, DE=2.18; tratamiento M=6.28, DE=1.39; error 27.8% vs 11.1%]`

### Tabla 4 — Pruebas de hipótesis

```
Tabla 4
Pruebas de Hipótesis y Tamaños del Efecto (Familia Primaria con α Ajustado = 0.025)
```

| Variable | H0 | Prueba | Estadístico | p | p ajust.ᵃ | Efecto | IC 95% del efecto | Conclusión |
|---|---|---|---:|---:|---:|---|---|---|
| Tiempo | μD = 0 | t pareada / Wilcoxon | ⟨t o W⟩ | ⟨p⟩ | ⟨p⟩ | d_z = ⟨x⟩ | [⟨lo⟩, ⟨hi⟩] | ⟨rechaza/no rechaza H0⟩ |
| Tasa de error | πC = πT | McNemar exacto | b=⟨b⟩, c=⟨c⟩ | ⟨p⟩ | ⟨p⟩ | g = ⟨x⟩ | — | ⟨rechaza/no rechaza H0⟩ |
| Consistencia (κF control)ᵇ | κ = 0 | κ Fleiss | ⟨κ⟩ | — | — | κ = ⟨x⟩ | [⟨lo⟩, ⟨hi⟩] | ⟨interpretación⟩ |
| Consistencia (κF tratamiento)ᵇ | κ = 0 | κ Fleiss | ⟨κ⟩ | — | — | κ = ⟨x⟩ | [⟨lo⟩, ⟨hi⟩] | ⟨interpretación⟩ |
| SUSᵇ | μ = 68 | t una muestra (explor.) | ⟨t⟩ | ⟨p⟩ | — | M − 68 = ⟨x⟩ | [⟨lo⟩, ⟨hi⟩] | ⟨interpretación⟩ |

*Nota.* ᵃ Bonferroni sobre la familia primaria declarada a priori {tiempo, error}: α' = 0.025. ᵇ Prueba secundaria, exploratoria (α = 0.05 crudo). d_z = media(D)/DE(D); g de Cohen = |b−c|/2(b+c); IC por bootstrap percentil (5 000 remuestreos, semilla 20250615). Fuente: `tabla4_hipotesis.csv`, `tabla_kappa.csv`, `tabla6_sus.csv`.
`[DEMO: t(17)=-25.63, p<.0001, d_z=-6.04 [-8.25, -5.08] rechaza H0; McNemar b=1 c=4, p=.375, g=.300 no rechaza H0; κ 0.217 vs 0.832]`

### Tabla 5 — Matriz de confusión del sistema vs gold standard

```
Tabla 5
Matriz de Confusión de la Sugerencia del Sistema respecto al Gold Standard (Tratamiento)
```

| | Favorable (oro) | Objeción (oro) | Denegatoria (oro) | Total |
|---|---:|---:|---:|---:|
| **Sistema: favorable** | ⟨a⟩ | ⟨b⟩ | ⟨c⟩ | ⟨t⟩ |
| **Sistema: objeción** | ⟨d⟩ | ⟨e⟩ | ⟨f⟩ | ⟨t⟩ |
| **Sistema: denegatoria** | ⟨g⟩ | ⟨h⟩ | ⟨i⟩ | ⟨t⟩ |
| **Total** | ⟨t⟩ | ⟨t⟩ | ⟨t⟩ | ⟨N⟩ |

*Nota.* Una fila por expediente (la sugerencia del sistema es idéntica para los tres examinadores). Diagonal = acuerdos. Exactitud global = ⟨x⟩; precisión/exhaustividad por clase en `tabla5b_metricas_sistema.csv`. Ajustar nombres de categorías a la taxonomía real de OCPI.
`[DEMO: exactitud 83.3%; el sistema confundió un "favorable" con "denegatoria"]`

### Tabla 6 — SUS por examinador

```
Tabla 6
Puntuaciones SUS por Examinador (Tratamiento)
```

| Examinador | SUS (0-100) | Interpretación (Bangor et al., 2008) |
|---|---:|---|
| E1 | ⟨x⟩ | ⟨adjetivo⟩ |
| E2 | ⟨x⟩ | ⟨adjetivo⟩ |
| E3 | ⟨x⟩ | ⟨adjetivo⟩ |
| **Media** | ⟨x⟩ | ⟨adjetivo⟩ |

*Nota.* Escala estandarizada de Brooke (1996); bandas de adjetivos de Bangor et al. (2008); el promedio de la industria es 68 (Sauro & Lewis, 2016). Interpretación de la media ⟨sobre/bajo⟩ el benchmark.
`[DEMO: media 75.8, "bueno", sobre el promedio de la industria]`

### Tabla 7 (complementaria) — Análisis de sensibilidad

```
Tabla 7
Comparación de Conclusiones al Excluir al Examinador con Menos Experiencia (⟨Ei⟩)
```

| Métrica | Muestra completa | Sin ⟨Ei⟩ | ¿Cambia la conclusión? |
|---|---|---|---|
| Tiempo (prueba/efecto) | ⟨detalle⟩ | ⟨detalle⟩ | ⟨Sí/No⟩ |
| Error (b, c, p) | ⟨detalle⟩ | ⟨detalle⟩ | ⟨Sí/No⟩ |
| κ control | ⟨κ⟩ | ⟨κ⟩ | ⟨Sí/No⟩ |
| κ tratamiento | ⟨κ⟩ | ⟨κ⟩ | ⟨Sí/No⟩ |

*Nota.* Fuente: `tabla_sensibilidad.csv`. `⟨DEMO: con los datos ficticios cambia κ al quedar 2 evaluadores y 6 ítems — ilustrativo de la fragilidad con n pequeño⟩`

### Tabla 8 (complementaria) — Validación del gold standard

```
Tabla 8
Fiabilidad del Gold Standard: κ de Cohen entre los Dos Examinadores Senior
```

| Ítems | Acuerdo observado | Acuerdo esperado | κ de Cohen | Desacuerdos | Acción |
|---|---:|---:|---:|---:|---|
| ⟨20⟩ | ⟨x⟩ | ⟨x⟩ | ⟨x⟩ | ⟨n⟩ | ⟨proceder / adjudicar⟩ |

*Nota.* Umbral exigido κ ≥ 0.8. Fuente: `validacion_gold_standard.csv`.

---

## PARTE B — Plantillas de figuras (captions listas para pegar)

Las 5 figuras las genera el script en `resultados/figuras/` (PNG 300 dpi). Captions sugeridas:

**Figura 1.** *Tiempo de resolución por examinador y condición.* Las cajas representan la distribución de los tiempos de los 20 expedientes por examinador; gris = control (flujo manual), verde = tratamiento (con asistencia IA). Nota: la comparación primaria es la diferencia pareada por expediente (Tabla 4), no la comparación de cajas.

**Figura 2.** *Tasa de error respecto al gold standard por condición, con IC 95% de Wilson.* Las barras de error indican la incertidumbre de cada proporción; el solapamiento de los intervalos debe leerse junto al McNemar de pares discordantes (Tabla 4).

**Figura 3.** *Matriz de confusión de la sugerencia del sistema respecto al gold standard (tratamiento).* La diagonal agrupa los acuerdos; los errores fuera de la diagonal se discuten por clase (p. ej., confundir "favorable" con "denegatoria" tiene consecuencias jurídicas distintas que confundir "favorable" con "objeción").

**Figura 4.** *Tasa de aceptación de la sugerencia de la IA por examinador.* La línea punteada marca la tasa global. Se interpreta junto con la tasa de sobrediencia (aceptación de sugerencias incorrectas), no como medida de calidad aislada.

**Figura 5.** *Puntuación SUS por examinador.* Línea discontinua: promedio de la industria (68, Sauro & Lewis, 2016); línea punteada: media del estudio. Adjetivos según Bangor et al. (2008).

**Reglas de lectura que el capítulo debe explicitar:** (1) con n pequeño, la anchura del IC es la información principal; (2) nunca afirmar causalidad desde un diseño piloto de una sola oficina; (3) citar la versión del modelo IA usada.

---

## PARTE C — Esqueleto del capítulo (2-3 páginas) con narrativa condicional

### §X.1 Metodología (≈ 0.7 página)

Redactar resumiendo el anexo metodológico — NO copiarlo entero. Contenido mínimo en este orden:
1. Diseño dentro-sujeto pareado; condiciones control/tratamiento; unidad de análisis (par examinador-expediente). (1 párrafo)
2. Muestra: 3 examinadores × 20 expedientes estratificados (remite a Tabla 1-2); gold standard con κ de Cohen ⟨valor⟩; declaración de estudio piloto con enfoque de estimación. (1 párrafo)
3. Procedimiento: contrabalanceo, lavado ≥ 22 h, pausas cada 5 expedientes, medición por log/cronómetro, consentimiento institucional. (1 párrafo)
4. Análisis: familia primaria {tiempo, error} con Bonferroni α' = 0.025; efectos con IC 95% bootstrap; software Python/SciPy reproducible. (1 párrafo)

### §X.2 Resultados (≈ 1 página)

Estructura por variable, con narrativa — no volcar tablas:

**Tiempo.** "En la condición tratamiento el tiempo medio de resolución fue ⟨M⟩ min (DE = ⟨DE⟩) frente a ⟨M⟩ min (DE = ⟨DE⟩) en control, una diferencia pareada media de ⟨Δ⟩ min, IC 95% [⟨lo⟩, ⟨hi⟩], ⟨t(17) = …, p = …⟩, d_z = ⟨x⟩ [⟨lo⟩, ⟨hi⟩]."
- Si el IC de d_z no incluye 0 y |d_z| ≥ 0.8: añadir "un efecto grande según los criterios de Cohen (1988)".
- Si el IC incluye 0: "la estimación es compatible con efectos desde ⟨lo⟩ hasta ⟨hi⟩; con n = 60 pares agrupados el estudio no puede distinguir efectos pequeños de nulos (potencia estimada 25-40%)".

**Exactitud.** "La tasa de error respecto al gold standard fue ⟨%⟩ (IC 95% Wilson [⟨lo⟩, ⟨hi⟩]) en control y ⟨%⟩ [⟨lo⟩, ⟨hi⟩] en tratamiento; de los ⟨b+c⟩ pares discordantes, ⟨c⟩ mejoraron y ⟨b⟩ empeoraron con la asistencia IA (McNemar exacto, p = ⟨p⟩, g = ⟨g⟩)." Comentar la matriz de confusión del sistema (Tabla 5) por clases.

**Consistencia.** "El acuerdo entre los tres examinadores (κ de Fleiss) fue ⟨κ⟩ [IC] en control y ⟨κ⟩ [IC] en tratamiento; según Landis y Koch (1977), ⟨adjetivos⟩." Si κ trat ≥ 0.8 y κ control < 0.8: subrayar el incremento de consistencia como resultado central del sistema (estandariza el criterio), independiente de la exactitud puntual.

**Aceptación IA.** "Los examinadores aceptaron la sugerencia del sistema en el ⟨%⟩ de los casos [IC]; de las ⟨n⟩ sugerencias incorrectas del sistema, ⟨n⟩ fueron avaladas por el examinador (sobrediencia = ⟨%⟩)." Discutir los casos en que el examinador corrigió al sistema como evidencia del valor del human-in-the-loop.

**Usabilidad y carga.** SUS ⟨media⟩ ("⟨adjetivo⟩", ⟨sobre/bajo⟩ el benchmark 68) y TLX ⟨Δ⟩ puntos menor en tratamiento (descriptivo, n = 3).

**Sensibilidad.** "Al excluir al examinador con menos experiencia, ⟨no⟩ cambiaron las conclusiones de las pruebas primarias (Tabla 7)."

### §X.3 Discusión (≈ 0.7 página)

Responder en este orden:
1. **¿Se rechazan las hipótesis nulas?** Reportar literalmente la Tabla 4, con la regla del anexo: p ≤ 0.025 en la familia primaria → "consistente con la hipótesis"; si no → "el IC no permite descartar…". Prohibido "se demostró/se probó".
2. **¿El tamaño del efecto es relevante en la práctica institucional?** Traducir el efecto a unidades operativas: "⟨Δ⟩ minutos por expediente equivale a ⟨Δ × 40 000 expedientes anuales⟩ horas-examinador al año" (usar el volumen real de OCPI); una reducción de error de ⟨x⟩ puntos porcentuales equivale a ⟨n⟩ expedientes menos mal dictaminados por cada ⟨N⟩.
3. **Comparación con la literatura:** la reducción de tiempo es consistente con los estudios de asistencia documental en examen de marcas; la sobrediencia observada conecta con la literatura de overreliance (Passi & Vorvoreanu, 2022); el incremento de κ replica la idea de que la IA estandariza el criterio. Si un resultado contradice la literatura, decirlo y explorar por qué (dificultad de los casos, junior vs senior).
4. **¿Qué NO pueden decir estos datos?** Sin efecto significativo en error con n=60 agrupado, no afirmar "el sistema no mejora la exactitud" — afirmar "con este tamaño muestral, la mejor estimación del efecto es ⟨g⟩ [IC], compatible con ⟨rango⟩".

### §X.4 Limitaciones (≈ 0.4 página — obligatorias y explícitas)

1. **n=3 examinadores**: las conclusiones a nivel de examinador carecen de base muestral; el clúster reduce la potencia efectiva (25-40% para d=0.5).
2. **Estudio piloto, single-site**: los resultados corresponden a OCPI con una versión concreta del modelo; no se generalizan a otras oficinas ni versiones.
3. **No longitudinal**: mide el efecto inmediato; el aprendizaje activo a 6 meses (mejora del modelo con el feedback) queda fuera de este diseño.
4. **Examinadores del mismo equipo**: posible familiaridad con el sistema/proceso (sesgo de aceptación); mitigada por el guion neutral, no eliminada.
5. **Carryover**: examinar el mismo expediente en dos condiciones introduce memoria; mitigada por lavado y contrabalanceo, no eliminada.
6. **Constructo de tiempo**: excluye la redacción formal del dictamen; mide la decisión, no el expediente completo.
7. **Gold standard como referencia, no verdad**: el "error" es discordancia con un consenso senior κ≥0.8.

### §X.5 Trabajo futuro (≈ 0.3 página)

1. Evaluación multi-site (2-3 oficinas de propiedad industrial, ≥ 10 examinadores, diseño entre-sujetos pareado por oficina) con el mismo protocolo.
2. Medición longitudinal del aprendizaje activo: exactitud del motor y tasa de aceptación a 3/6/12 meses con el feedback de los dictamenes reales (el sistema ya captura esa señal).
3. Ampliar el benchmark a figurativos complejos y a expedientes con oposición, hoy excluidos.
4. Medición de sobrediencia con manipulación experimental de la confianza del sistema (sugerencias con/sin explicación) para diseñar la interfaz anti-automatización-excesiva.

---

## Checklist de integridad antes de cerrar el capítulo

- [ ] Cada tabla/figura citada en el texto al menos una vez, en orden de aparición.
- [ ] Cada número citado coincide EXACTAMENTE con `resultados/tablas/*.csv`.
- [ ] Ninguna afirmación sin su estadístico + IC.
- [ ] La palabra "significativo" solo junto a pruebas de la familia primaria con p ≤ 0.025.
- [ ] Las 7 limitaciones de §X.4 presentes.
- [ ] Versión del modelo IA y fecha del benchmark declaradas.
- [ ] Anexo metodológico referenciado desde el capítulo.
