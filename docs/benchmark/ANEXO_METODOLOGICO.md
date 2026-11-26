# Anexo Metodológico — Benchmark Empírico del Sistema de Asistencia al Examen de Marcas

**Tesis:** "Modelo de IA con Aprendizaje Activo para Automatizar el Examen de las Marcas" — OCPI, La Habana.
**Documento:** andamiaje completo para ejecutar el benchmark con 3 examinadores en 1 semana calendario y redactar el capítulo de Evaluación de Resultados. Autocontenido: diseño experimental, protocolo, análisis estadístico, scripts, plantillas, checklist de validez, riesgos y cronograma.

> **Cómo usar este anexo:** leer §1 y §2 antes del Día 1; firmar consentimientos con la plantilla de `consentimiento_informado.md`; ejecutar con `guion_examinador.md` en mano; analizar con `scripts/benchmark_analysis.py` (§4); pegar resultados en las plantillas de `plantillas_capitulo.md`. Nada de lo aquí definido debe cambiarse una vez iniciado el Día 2 (pre-registro práctico: cualquier desviación se documenta en la hoja de incidentes).

---

## 0. Resumen de decisiones (una página)

| Decisión | Elección | Justificación resumida |
|---|---|---|
| Diseño | Dentro-sujeto pareado (cada examinador examina los mismos expedientes en control y tratamiento) | Con n=3, un diseño entre-sujetos confunde condición con examinador; el pareado elimina la varianza entre sujetos (Keppel & Wickens, 2004) |
| Muestra | 3 examinadores × 20 expedientes = 60 pares (Plan A); recorte pre-registrado a 15 = 45 pares (Plan B) | Máximo alcanzable en el presupuesto; declarado **estudio piloto** por potencia limitada tras corrección por agrupamiento (§1.2) |
| Estratificación | Clases Niza top-5 × tipo de signo (denominativo/figurativo/mixto), selección mecánica por script con semilla | Reproduce el flujo real de OCPI y elimina el sesgo del seleccionador |
| Gold standard | Consenso de 2 examinadores senior ajenos al experimento; κ de Cohen ≥ 0.8; adjudicación por tercer senior | Fiabilidad exigible del criterio de referencia (Landis & Koch, 1977); sellado hasta el análisis |
| Prueba (tiempo) | Shapiro-Wilk → t pareada o Wilcoxon; efecto: d_z de Cohen, IC 95% bootstrap | Estándar para diferencias pareadas (Cumming, 2012) |
| Prueba (error) | McNemar exacto; efecto: g de Cohen + IC Wilson de las tasas | Los pares binarios son pareados (mismos expedientes): chi-cuadrado sería incorrecto |
| Consistencia | κ de Fleiss (3 evaluadores) por condición | Diseño balanceado 3 evaluadores × 20 ítems (Fleiss, 1971) |
| Usabilidad | SUS (Brooke, 1996), adjetivos Bangor et al. (2008), benchmark 68 (Sauro & Lewis, 2016) | Escala estándar con interpretación consolidada |
| Carga cognitiva | NASA-TLX abreviado crudo (4 dimensiones), descriptivo | n=3: se reporta, no se prueba |
| Múltiples comparaciones | Familia primaria {tiempo, error} → α' = 0.025 (Bonferroni); resto exploratorio | Familia declarada a priori, mínima y vinculada al objetivo |
| Software | Python 3.12 + numpy 2.1 / pandas 2.2 / scipy 1.14 / matplotlib 3.9 / seaborn 0.13 | Gratis, reproducible, ejecutable sin ayuda estadística externa |

---

## 1. Diseño experimental

### 1.1 Tipo de diseño: dentro-sujeto (recomendación y justificación)

**Recomendación: diseño dentro-sujeto (within-subject) pareado.** Cada uno de los 3 examinadores examina **la misma muestra de expedientes** en dos condiciones: **control** (flujo manual habitual, sin asistencia IA) y **tratamiento** (con el sistema propuesto: sugerencia de dictamen + antecedentes precalculados).

Justificación con literatura:

1. **Con n=3, un diseño entre-sujetos es indefendible**: con asignación entre sujetos, cada condición tendría 1-2 examinadores y el efecto de condición quedaría completamente confundido con la diferencia entre examinadores (experiencia, velocidad, criterio). La varianza entre sujetos es típicamente mayor que el efecto de interés.
2. **Potencia**: el diseño pareado elimina la varianza entre sujetos del error estándar; para el mismo N, la potencia de la prueba pareada supera a la de dos grupos independientes siempre que la correlación intra-par sea positiva (r > 0), que es lo esperado en tareas profesionales (Keppel & Wickens, 2004, cap. 8).
3. **Coste**: con 3 examinadores disponibles, el dentro-sujeto duplica el uso de datos (cada examinador aporta 2 mediciones por expediente).
4. **Riesgo asumido — efecto de arrastre (carryover)**: examinar el mismo expediente dos veces puede contaminar la segunda medición por memoria. Mitigación triple: (a) **contrabalanceo** del orden de condiciones (§2.2); (b) **lavado ≥ 22 h** entre condiciones de cada examinador (§7); (c) el sesgo de memoria va en **direcciones opuestas según el examinador** gracias al contrabalanceo, por lo que se compensa globalmente. Nota adicional: si un examinador hace control después de tratamiento, su control se infla (sesgo conservador, en contra de la hipótesis de ventaja de la IA — aceptable).

**Unidad de análisis**: el par (examinador, expediente). Todas las comparaciones primarias son pareadas a nivel de par.

### 1.2 Muestra y potencia: 3 × 20 = 60 pares → estudio piloto declarado

Cálculo de potencia para la prueba pareada (α = 0.05, bilateral), efecto esperado d = 0.5 (mediano, Cohen, 1988), convertido a d_z = d / √(2(1−r)) con r = 0.5 (correlación esperada entre condiciones pareadas → d_z = 0.5):

| Escenario (n pares) | n efectivo | d_z | Potencia |
|---|---|---|---|
| n=60 naive (asume pares independientes) | 60 | 0.500 | **0.968** |
| n=60, agrupamiento por examinador ICC=0.2 | 12.5 | 0.500 | **0.367** |
| n=60, ICC=0.3 | 9.0 | 0.500 | **0.261** |
| n=60, ICC=0.2, r=0.7 (d_z=0.645) | 12.5 | 0.645 | **0.552** |
| n=45 naive (Plan B, 3×15) | 45 | 0.500 | **0.907** |
| n=45, ICC=0.2 (Plan B) | 11.8 | 0.500 | **0.348** |
| MDE al 80% (n=60, ICC=0.2) | 12.5 | ≥ 0.866 (d≈0.87) | 0.80 |

(Corrección por agrupamiento: efecto de diseño DEFF = 1 + (m−1)·ICC con m = 20 expedientes por clúster-examinador; verificada numéricamente con distribución t no central — `power_analysis()` del script reproduce esta tabla.)

**Lectura honesta:** bajo el supuesto ingenuo de independencia, 60 pares dan ~97% de potencia; pero las mediciones **están agrupadas por examinador** (las decisiones de una misma persona se parecen; ICC típico 0.2-0.3 en tareas de juicio humano), lo que reduce la potencia real a **25-40%** para d=0.5. El efecto mínimo detectable con potencia 0.8 es d_z ≥ 0.87 (grande).

**Decisión metodológica (pre-registrada):**
1. El estudio se declara **estudio piloto / de estimación** en la tesis.
2. El resultado primario de cada variable es el **tamaño del efecto con su IC 95%** (bootstrap), no el p-valor: con n pequeño, la estimación es más informativa y defendible que la prueba de significación (Cumming, 2012).
3. Las pruebas de hipótesis se reportan con la corrección de Bonferroni de la familia primaria y se etiquetan como **exploratorias**: un p > 0.025 **no** se interpreta como "no hay efecto", sino como "el IC no permite descartar efectos de interés".

Con 3 examinadores × 20 expedientes y 1 semana, este es el máximo muestral realista; intentar más (p. ej. 40 expedientes) excedería la jornada laboral de los examinadores y degradaría la calidad de los datos por fatiga.

### 1.3 Selección de expedientes: estratificación, aleatorización mecánica y cegamiento del seleccionador

**Marco muestral:** expedientes de marca resueltos en OCPI en los últimos 2 años, digitalizados y completos.

**Estratos:** cruce de (a) las **5 clases Niza más frecuentes** del flujo real de OCPI (obtener del sistema o del registro en papel; a modo orientativo del flujo internacional: 35, 42, 9, 25, 5 — *confirmar con datos locales*) y (b) **tipo de signo** (denominativo, figurativo, mixto).

**Asignación (20 expedientes):** asignación proporcional al peso del estrato en el flujo real, con mínimo 1 expediente por clase Niza seleccionada y mínimo 2 por tipo de signo. Ejemplo proporcional: 10 denominativos, 6 figurativos, 4 mixtos, repartidos entre las 5 clases según su frecuencia.

**Criterios de inclusión:**
- Expediente con dictamen final registrado en los últimos 2 años.
- Expediente completo: signo (imagen/texto), lista de productos y servicios, resultado de la búsqueda de antecedentes.
- Clase Niza en el top-5 y tipo de signo clasificable sin ambigüedad.

**Criterios de exclusión:**
- Expedientes examinados personalmente por cualquiera de los 3 participantes (evita memoria y arraigo de criterio).
- Expedientes cuyo desenlace fue determinado por oposición de tercero, renuncia, caducidad o rectificación formal (el dictamen no refleja el mérito de fondo).
- Signos con imágenes ilegibles o ficheros corruptos.
- Casos que hayan sido objeto de recurso con criterio modificado en segunda instancia (ambigüedad del criterio correcto).

**Cómo garantizar que el alumno no sesga la selección (procedimiento mecánico):**
1. Una persona ajena al análisis (tutor o jefe de departamento) exporta del sistema un **pool anonimizado** de expedientes elegibles con sus estratos, **sin el dictamen** (columna eliminada antes de entregar el CSV `pool.csv`).
2. El alumno ejecuta el script de selección (aleatorio con **semilla fija** `SEMILLA = 20250615`), que asigna la muestra por cuota estratificada y genera **dos archivos separados**: `muestra_orden.csv` (orden de presentación por examinador) y `gold_standard.csv` (dictamen de referencia, **sellado**: el alumno no lo abre hasta el Día 4 por la noche).
3. Los materiales de trabajo entregados a los examinadores **no incluyen** la resolución histórica ni ningún indicio del desenlace (la anonimización elimina la página de resolución; se conservan signo y lista de productos).
4. Toda la cadena de selección queda documentada: `pool.csv` (entrada), semilla, `muestra_orden.csv` y `gold_standard.csv` (salidas) se archivan como evidencia del anexo.

> Como los mismos expedientes se examinan en ambas condiciones, la selección afecta la **representatividad externa** (§5), no la comparación interna: el sesgo de selección se cancela en las diferencias pareadas.

### 1.4 Dictamen de referencia (gold standard)

1. **Dos examinadores senior** (≥ 8 años de experiencia, ajenos al experimento, no coincidentes con los 3 participantes) revisan **independientemente** los 20 expedientes anonimizados y emiten su dictamen en el formulario sellado (favorable / objeción / denegatoria — ajustar a la taxonomía real de OCPI).
2. Se calcula **κ de Cohen** entre ambos seniors (`python3 scripts/benchmark_analysis.py datos/gold_standard.csv --gold`). **Umbral exigido: κ ≥ 0.8** ("casi perfecto", Landis & Koch, 1977). El ejemplo con datos ficticios `gold_ejemplo.csv` produce κ = 1.0.
3. **Desacuerdos:** cada caso discrepante se somete a un **tercer senior** (adjudicador), cuyo dictamen prevalece; el procedimiento y el número de desacuerdos quedan documentados en el anexo (la tasa de desacuerdo es en sí misma un dato sobre la dificultad del juicio de marca).
4. Si κ < 0.8 tras la adjudicación: **no iniciar sesiones** hasta revisar el documento de criterios con los seniors (el constructo "dictamen correcto" sería poco fiable) y recalcular. Si la semana lo impide, reportar el umbral incumplido como limitación y usar el consenso de 3.
5. **Verificación de validez adicional:** agreement entre el consenso senior y el dictamen histórico oficial del expediente (se reporta descriptivamente; el gold standard operativo es el consenso senior fresco, no el histórico, para evitar circularidad con el criterio de los examinadores participantes).
6. El archivo `gold_standard.csv` permanece **sellado** (sobre firmado o carpeta con testigo) hasta concluidas todas las sesiones.

### 1.5 Variables dependientes (definición operacional)

| Variable | Definición operacional | Instrumento | Condición | Escala |
|---|---|---|---|---|
| **Tiempo de resolución** | Minutos desde la apertura del expediente hasta el registro del dictamen, **excluyendo pausas programadas** | Tratamiento: log del sistema (timestamps abrir→enviar). Control: cronómetro manejado por el facilitador (no auto-reporte) | Ambas | Continua (min) |
| **Tasa de error** | Proporción de dictamenes del examinador discordantes con el gold standard | CSV + script (McNemar exacto) | Ambas | Binaria por expediente |
| **Consistencia inter-examinador** | κ de Fleiss entre los 3 examinadores sobre los 20 expedientes | Script | Por condición | κ ∈ [−1, 1] |
| **Tasa de aceptación IA** | Proporción de dictamenes finales que coinciden con la sugerencia del sistema | Log del sistema + CSV | Solo tratamiento | Proporción |
| **Sobrediencia** | Proporción de sugerencias **incorrectas** del sistema que el examinador avaló | Script (cruce aceptada_ia × sistema_correcto) | Solo tratamiento | Proporción |
| **SUS** | Cuestionario estándar de 10 ítems (0-100) al final de la sesión de tratamiento | Plantilla SUS | Solo tratamiento | 0-100 |
| **NASA-TLX abreviado** | Media de 4 dimensiones (exigencia mental, temporal, esfuerzo, frustración) 0-100, al cierre de cada bloque de condición | Plantilla TLX | Ambas | 0-100 |

La **sobrediencia** es la métrica de seguridad del sistema: alta aceptación con sugerencias incorrectas indica automatización excesiva del juicio (literatura de overreliance: Passi & Vorvoreanu, 2022).

### 1.6 Variables de control (registro)

| Variable | Registro | Uso |
|---|---|---|
| Experiencia del examinador | Años como examinador de marcas (cuestionario de caracterización) | Covariable; define el análisis de sensibilidad |
| Clase Niza | Del expediente (columna `clase_niza`) | Estrato; reporte descriptivo estratificado |
| Tipo de signo | Del expediente (`tipo_signo`) | Estrato |
| Longitud del signo | Caracteres (denominativos) o elementos (figurativos) — columna opcional | Covariable opcional |
| N.º de productos/servicios | Del expediente — columna opcional | Covariable opcional |
| Orden de presentación | Posición del expediente en la sesión (1-20) | Verificación de efecto de fatiga/orden |

El tamaño de la muestra no permite modelación formal de covariables (regresión con 3 clústeres); se registran para caracterización, reporte estratificado y discusión de amenazas.

### 1.7 Hipótesis (formato matemático) y familia de pruebas

Sea D_i = T_i − C_i la diferencia pareada del par i (tratamiento − control), n = 60 pares (Plan A).

| # | Variable | H0 | H1 | Prueba | Familia |
|---|---|---|---|---|---|
| 1 | Tiempo | H0₁: μ_D = 0 | H1₁: μ_D ≠ 0 | t pareada (o Wilcoxon si Shapiro-Wilk p<0.05) | **Primaria** (α' = 0.025) |
| 2 | Tasa de error | H0₂: π_control = π_tratamiento ⟺ P(b)=P(c)=0.5 en pares discordantes | H1₂: π_control ≠ π_tratamiento | McNemar exacto | **Primaria** (α' = 0.025) |
| 3 | Consistencia | H0₃: κ = 0 (acuerdo por azar) | H1₃: κ > 0 | κ de Fleiss + IC bootstrap | Secundaria (exploratoria) |
| 4 | SUS | H0₄: μ_SUS = 68 (promedio de industria) | H1₄: μ_SUS ≠ 68 | t una muestra (exploratoria, n=3) | Secundaria (exploratoria) |
| 5 | NASA-TLX | H0₅: μ_TLX_T = μ_TLX_C | H1₅: μ_TLX_T ≠ μ_TLX_C | Descriptivo (sin prueba con n=3) | Descriptiva |

**Declaración de familia (Bonferroni):** la familia primaria se declara **a priori** como {tiempo, tasa de error} — las dos variables que responden directamente al objetivo de la tesis (eficiencia y calidad). α ajustado = 0.05/2 = **0.025**. Las pruebas secundarias se reportan con α = 0.05 crudo y se etiquetan explícitamente como exploratorias en tablas y texto.

---

## 2. Protocolo de ejecución

### 2.1 Sesiones y presupuesto de tiempo

Estimación por expediente: control ≈ 10 min (denominativo ~8, figurativo ~11, mixto ~12, ponderado por estrato 10/6/4); tratamiento ≈ 5-7 min. La tarea medida es la **decisión de dictamen** (no la redacción de la resolución oficial, que no forma parte del benchmark en ninguna condición).

**Plan A (20 expedientes, 3 sesiones por examinador, ~7 h de compromiso total):**

| Sesión | Contenido | Duración estimada |
|---|---|---|
| S-T (tratamiento) | Consentimiento + caracterización (15') · warm-up sistema (12') · 20 expedientes con IA en 4 bloques de 5 con pausas (120'+15') · SUS + TLX + entrevistas de cierre (25') | ~2 h 45 |
| S-C1 (control, bloque 1) | Instrucción breve (5') · 10 expedientes manuales, 2 bloques de 5 con pausa (100'+5') | ~1 h 55 |
| S-C2 (control, bloque 2) | Recalibración (5') · 10 expedientes manuales, 2 bloques de 5 con pausa (100'+5') | ~1 h 55 |

**Plan B (recorte pre-registrado a 15 expedientes, 2 sesiones, ~5 h):** si tras el warm-up de la primera sesión de control el ritmo observado supera 12 min/expediente (chequeo a los expedientes 5 y 10), se aplica el recorte: los 5 expedientes eliminados se definieron **el Día 1 por script** (proporcionalmente por estrato) y son **los mismos para los 3 examinadores y ambas condiciones** — el análisis usa solo los 15 para todos. S-C única: ~2 h 55; S-T: ~2 h 15.

### 2.2 Contrabalanceo del orden de condiciones

Con 3 examinadores y 2 condiciones no hay balance perfecto; se usa la regla declarada: **2 examinadores AB (control→tratamiento) y 1 BA (tratamiento→control)**, asignando **BA al examinador con más experiencia** (se adapta antes a la herramienta y su sesión pionera es menos sensible al efecto de novedad; su desempeño tardío en control no se degrada por fatiga acumulada).

| Examinador | Orden | Sesión 1 | Sesiones 2-3 |
|---|---|---|---|
| E1 (más experiencia) | **BA** | Tratamiento (S-T) | Control (S-C1, S-C2) |
| E2 | **AB** | Control (S-C1) | Control (S-C2), luego Tratamiento (S-T) |
| E3 | **AB** | Control (S-C1) | Control (S-C2), luego Tratamiento (S-T) |

La asignación de qué examinador concreto toma cada fila se fija el **Día 1** por sorteo documentado (no por preferencia), manteniendo la regla BA = mayor experiencia. Dirección de los sesgos de arrastre: E2/E3 (tratamiento segundo, posible inflado del tratamiento con ≥ 22 h de lavado) y E1 (control segundo, inflado conservador del control) — direcciones mixtas que se compensan globalmente; se reportan como amenaza controlada.

### 2.3 Warm-up, orden interno, pausas y fatiga

- **Warm-up:** 2 expedientes **fuera de la muestra** (1 denominativo + 1 figurativo del mismo pool), en la condición de la sesión que inicia. Objetivo: familiarización con el flujo (manual o del sistema) sin contribuir a los datos.
- **Orden de expedientes:** aleatorio por examinador (script con semilla, Día 1). **Mismo orden en ambas condiciones** del mismo examinador: así la posición de cada expediente (fatiga, cansancio) es idéntica en control y tratamiento y se cancela en la diferencia pareada.
- **Pausas:** 5 minutos obligatorios cada 5 expedientes (documentado el efecto de fatiga en el juicio profesional); el cronómetro se **pausa** durante ellas y así se anota en la hoja de registro.
- **Ningún contacto con colegas** sobre los casos durante la semana de estudio (se explicita en el consentimiento y el guion).

### 2.4 Registro de tiempos (instrumentos, no auto-reporte)

- **Tratamiento:** timestamps del log del sistema (apertura del expediente → envío del dictamen). Verificar el Día 1 que el sistema registra ambos eventos con precisión de segundos.
- **Control:** cronómetro dedicado **operado por el facilitador** (el alumno), no por el examinador: iniciar al abrirse la carpeta del expediente, detener cuando el examinador marca el dictamen en la hoja de respuesta. Las pausas programadas se excluyen.
- **Calibración cruzada (recomendada):** en 5 expedientes del warm-up/entrenamiento medir con **ambos** instrumentos; si la discrepancia media supera 10%, unificar instrumento (cronómetro en ambas condiciones) y documentarlo — evita el confundimiento por instrumento de medición.
- Hoja de registro por sesión en `guion_examinador.md` (§hoja de tiempos) + verificación posterior contra el log del sistema.

### 2.5 Consentimiento informado y anonimización

- Plantilla completa en `consentimiento_informado.md`: propósito, procedimiento, duración, voluntariedad, derecho a abandonar sin consecuencias laborales, tratamiento de datos, firmas.
- **Aprobación institucional:** comunicación formal de la dirección de OCPI autorizando el estudio (se archiva en el anexo; la investigación con empleados como participantes requiere aval de la entidad).
- **Anonimización:** examinadores → códigos E1-E3 (tabla de correspondencia en sobre cerrado custodiado por el tutor, destruida tras la defensa); expedientes → EXP-001…EXP-020 (nombre del solicitante y página de resolución eliminados; signo y lista de productos conservados porque son necesarios para examinar); datos en equipo institucional sin servicios en la nube; CSV de análisis sin identificadores.
- **Datos personales de tiempo/experiencia:** se reportan agregados o codificados (12 años → "E1").

### 2.6 Guion del examinador (neutralidad)

Texto literal en `guion_examinador.md`. Puntos de neutralidad crítica (evitar características de demanda):

- No anticipar resultados: *"no sabemos si la herramienta mejora o empeora tu exactitud; tú evalúas"*.
- No pedir velocidad: *"trabaja con el rigor habitual; el tiempo se mide, no se optimiza"*.
- No sugerir deferencia al sistema: *"emite tu dictamen profesional independiente; aceptar o no la sugerencia depende de tu juicio"*.
- No revelar cuál es el interés de la tesis en cada condición (se explica al cierre, en el debriefing).
- Preguntas del debriefing (3): ¿qué fue más difícil? ¿qué le pedirías al sistema? ¿en qué casos dudaste de su sugerencia?

### 2.7 Abandono a mitad de estudio: datos parciales, ITT vs PP

- **Criterio primario: intención de tratar (ITT).** Se analiza todo examinador que firmó consentimiento, con los datos disponibles por variable ("available-case"): un examinador que completó solo control aporta a los descriptivos de control y a κ de control; los pares incompletos se excluyen de las pruebas pareadas (el script lo advierte en consola).
- **Criterio de sensibilidad: por protocolo (PP)** = solo examinadores con las 40 decisiones completas; se reporta junto al ITT.
- Si abandona 1 examinador: n=2 → el estudio se reporta **explícitamente como piloto descriptivo** (κ de Fleiss exige ≥ 2 evaluadores y pierde potencia; el script lo maneja), sin reclamar generalización.
- Todo abandono se documenta con causa (tiempo, enfermedad, disagreement institucional) en la hoja de incidentes.

---

## 3. Análisis estadístico

### 3.1 Pipeline (el orden importa)

1. **Carga y validación** (`load_data`): esquema, dominios, duplicados, coherencia de `aceptada_ia` con la condición. El script aborta ante datos mal formados (no silencia errores).
2. **Descriptivos** por condición y por examinador (`descriptive_stats`): media, DE, mediana, IQR, rango del tiempo; tasas de error con **IC 95% de Wilson** (correcto para proporciones con n pequeño; el IC de Wald es inválido aquí).
3. **Normalidad de las diferencias pareadas** (`test_normality`): Shapiro-Wilk sobre D_i (no sobre las variables crudas). Si p < 0.05 → Wilcoxon; si no → t pareada. El tiempo suele ser asimétrico: si Shapiro rechaza, repetir con log(tiempo) como verificación (reportar la conclusión si coincide).
4. **Prueba pareada del tiempo** (`paired_test`): diferencia media con IC 95% (t) + d_z de Cohen con IC 95% **bootstrap percentil** (5 000 remuestreos; semilla fija).
5. **Prueba de la tasa de error** (`mcnemar_exact`): b y c (pares discordantes), McNemar exacto binomial, g de Cohen, reducción absoluta y relativa de errores, IC Wilson por condición.
6. **Consistencia** (`fleiss_kappa`): κ de Fleiss por condición con IC 95% bootstrap (remuestreo de expedientes); interpretación Landis & Koch. El mismo estimador con n=2 sirve para validar el gold standard el Día 1 (`cohen_kappa`).
7. **Aceptación IA y sobrediencia** (`acceptance_analysis`): tasas por examinador con IC Wilson; cruce con exactitud del sistema.
8. **Matriz de confusión del sistema** (`confusion_sistema`): sistema vs gold standard, **desduplicado por expediente** (la sugerencia es idéntica para los 3 examinadores; sin desduplicar se triplicaría el peso de cada caso), con exactitud global y precisión/exhaustividad por clase.
9. **SUS** (`sus_tabla`): puntuación estándar ×2.5; adjetivos de Bangor et al. (2008); comparación con el benchmark 68 (Sauro & Lewis, 2016) como referencia descriptiva (con n=3 no se insiste en la prueba).
10. **NASA-TLX** (`tlx_tabla`): crudo abreviado por examinador y condición, comparación descriptiva.
11. **Sensibilidad** (`sensitivity_analysis`): repetir pruebas primarias y κ excluyendo al examinador con menos experiencia; comparar **conclusiones** (no valores numéricos) y reportar si cambian.
12. **Salidas:** 13 tablas CSV+Markdown, 5 figuras PNG 300 dpi y `informe_resumen.md` con los titulares.

### 3.2 Tamaños del efecto y su lectura

| Variable | Efecto | Interpretación |
|---|---|---|
| Tiempo | d_z de Cohen = media(D)/DE(D), IC 95% bootstrap | 0.2 pequeño, 0.5 mediano, 0.8 grande (Cohen, 1988) |
| Error | g de Cohen = \|b−c\|/(2(b+c)) + diferencia de tasas con IC Wilson | g: 0.05/0.15/0.25 pequeño/mediano/grande |
| Consistencia | κ Fleiss | <0.20 leve · 0.21-0.40 aceptable · 0.41-0.60 moderado · 0.61-0.80 considerable · ≥0.81 casi perfecto (Landis & Koch, 1977) |
| SUS | puntuación 0-100 + adjetivo | ≥84.1 mejor imaginable · 80.8-84 excelente · 73.1-80.7 bueno · 64.6-73 aceptable · 51.7-64.5 pobre (Bangor et al., 2008) |
| R de Wilcoxon (si aplica) | r = z/√n | 0.1/0.3/0.5 pequeño/mediano/grande |

### 3.3 Software

Python 3.12 con `numpy 2.1`, `pandas 2.2`, `scipy 1.14`, `matplotlib 3.9`, `seaborn 0.13` (ninguna dependencia de pago ni estadístico externo; el script implementa a mano Fleiss κ, Wilson, McNemar exacto y bootstrap para que cada fórmula sea auditable en el anexo). Todos los resultados son **reproducibles**: semilla global `SEMILLA = 20250615`.

---

## 4. Script de análisis: uso exacto

Archivos de esta carpeta (`docs/benchmark/`):

```
scripts/benchmark_analysis.py   # script de análisis (todos los pasos de §3)
datos/datos_ejemplo.csv         # 36 mediciones ficticias (3 examinadores × 6 expedientes × 2 condiciones)
datos/sus_ejemplo.csv           # SUS ficticio (3 filas)
datos/tlx_ejemplo.csv           # NASA-TLX ficticio (6 filas)
datos/gold_ejemplo.csv          # gold standard ficticio (6 filas, κ=1.0)
resultados/                     # salida del análisis real (Día 4)
resultados_demo/                # evidencia de la corrida validada con datos ficticios
```

**Ejecución de prueba (con los datos ficticios):**

```bash
cd docs/benchmark
python3 scripts/benchmark_analysis.py datos/datos_ejemplo.csv \
    --gold datos/gold_ejemplo.csv --sus datos/sus_ejemplo.csv --tlx datos/tlx_ejemplo.csv \
    --salida resultados_demo
```

**Ejecución real (Día 4 por la noche):** editar los placeholders del encabezado del script (`RUTA_DATOS`, `RUTA_SUS`, `RUTA_TLX`, `CATEGORIAS_DICTAMEN` a la taxonomía real de OCPI) y:

```bash
cd docs/benchmark
python3 scripts/benchmark_analysis.py datos/datos_benchmark.csv \
    --gold datos/gold_standard.csv --sus datos/sus.csv --tlx datos/tlx.csv \
    --salida resultados
```

Columnas del CSV principal (una fila por examinador × expediente × condición):

```
examinador, expediente, condicion(control|tratamiento), tiempo_seg,
dictamen_examinador, dictamen_sistema(solo tratamiento),
dictamen_referencia, aceptada_ia(solo tratamiento, TRUE/FALSE),
experiencia_anios, clase_niza, tipo_signo
```

(+ opcionalmente `longitud_signo`, `numero_productos` como covariables de referencia). Las 5 primeras filas ficticias de muestra del formato:

```
E1,EXP-001,control,642,favorable,,favorable,,12,35,denominativo
E1,EXP-002,control,701,objecion,,objecion,,12,42,denominativo
E1,EXP-003,control,855,favorable,,favorable,,12,9,figurativo
E1,EXP-004,control,779,objecion,,denegatoria,,12,25,mixto
E1,EXP-005,control,598,favorable,,favorable,,12,5,denominativo
```

**Verificación de ejecución (evidencia):** la corrida con los CSV de ejemplo produce 13 tablas en `resultados_demo/tablas/`, 5 figuras en `resultados_demo/figuras/` y `informe_resumen.md`; los valores ficticios de referencia son: diferencia de tiempo −7.45 min (IC95 [−8.06, −6.84], t pareada p<0.0001, d_z=−6.04); errores 27.8% vs 11.1% (McNemar p=0.375, g=0.300 — *no significativo con 6 expedientes: ejemplo pedagógico de por qué se reporta el IC y no solo el p*); κ Fleiss 0.217 (control) vs 0.832 (tratamiento); exactitud del sistema 83.3%; aceptación 94.4% con sobrediencia 2/3; SUS media 75.8 ("bueno").

---

## 5. Checklist de validez

| Tipo | Amenaza | Control aplicado | Estado |
|---|---|---|---|
| **Interna** | Confusión condición×examinador | Diseño pareado dentro-sujeto | Controlada |
| Interna | Orden de condiciones | Contrabalanceo 2 AB + 1 BA con lavado ≥22 h | Controlada (dirección mixta de arrastre) |
| Interna | Fatiga | Pausa cada 5 expedientes; bloques de control en sesiones separadas; posición idéntica del expediente en ambas condiciones | Controlada |
| Interna | Sesgo de selección del alumno | Selección mecánica por script con semilla sobre pool sin dictamen, preparado por un tercero | Controlada |
| Interna | Fuga del criterio correcto | Gold standard sellado hasta el Día 4; materiales sin página de resolución | Controlada |
| Interna | Instrumento de medición distinto por condición | Log del sistema vs cronómetro + calibración cruzada del 25% | Controlada si la calibración no detecta discrepancia >10% |
| Interna | Práctica/aprendizaje entre condiciones | Lavado + contrabalanceo; la práctica beneficia a la segunda condición, y su dirección se alterna | Controlada parcialmente (declarar) |
| **Externa** | Representatividad de expedientes | Estratificación por clase Niza y tipo de signo según flujo real; exclusión de casos atípicos documentada | Parcial (muestra pequeña, 1 semana) |
| Externa | Generalización a otras oficinas | **No buscada**: limitación declarada (single-site) | Limitación declarada |
| Externa | Generalización a otros modelos/umbrales del motor IA | Fijar la versión del modelo usada en el benchmark y reportarla | Controlada (registrar versión) |
| **Constructo** | ¿El tiempo mide eficiencia real? | Mide tiempo de decisión excluyendo pausas y redacción de resolución; declarar que no cubre la redacción formal del dictamen | Parcial — declarar en Limitaciones |
| Constructo | ¿El error vs gold standard mide calidad real? | Gold standard con κ≥0.8 + adjudicación; el "error" es discordancia con consenso senior, no verdad absoluta | Controlada con la salvaguarda del κ |
| Constructo | ¿SUS mide usabilidad percibida o aceptación del sistema? | SUS mide usabilidad percibida (estándar); la aceptación de sugerencias se mide aparte (log) | Controlada (constructos separados) |
| Constructo | ¿La tasa de aceptación premia la complacencia? | Se reporta junto a **sobrediencia** (aceptar sugerencias incorrectas) y error propio | Controlada |
| **Conclusión** | ¿Los datos sostienen las afirmaciones? | Solo se afirma lo que el IC 95% respalde; el estudio se declara piloto; nada de "se demuestra" — se usa "sugiere con efecto de tamaño X" | Regla de redacción obligatoria |

**Regla de conclusión (obligatoria):** cada afirmación del capítulo debe citar su estadístico con IC; si el IC incluye el valor nulo y el efecto es grande, redactar "efecto consistente pero no concluyente por el tamaño muestral (estudio piloto)"; si el IC excluye el valor nulo, redactar "diferencia estimada en X [IC], consistente con la hipótesis".

---

## 6. Riesgos y plan B

| # | Riesgo | Detección | Plan B |
|---|---|---|---|
| 1 | Un examinador abandona a mitad | Hoja de asistencia/incidentes | Continuar con n=2 (κ Fleiss con 2 evaluadores), reportar como piloto descriptivo; análisis ITT con datos parciales + sensibilidad PP |
| 2 | κ del gold standard < 0.8 | `--gold` el Día 1 noche | Sesión de revisión de criterios con los seniors + adjudicación del tercer senior; si la semana lo impide, reportar el umbral incumplido y usar consenso de 3 con el desacuerdo documentado |
| 3 | Fallo del sistema durante una sesión de tratamiento | Hoja de incidentes (hora, expediente, tipo de fallo) | Documentar como incidente; **no excluir al examinador** (ITT); el tiempo de indisponibilidad se descuenta del tiempo del expediente afectado y se anota; si el fallo es mayor a 2 expedientes, reprogramar la sesión |
| 4 | La sesión excede el tiempo presupuestado | Chequeo de ritmo a los expedientes 5 y 10 (≥12 min/exp en control) | Activar el **recorte pre-registrado a 15 expedientes** (§2.1 Plan B), idéntico para todos los examinadores y condiciones |
| 5 | Un examinador consulta a colegas entre sesiones | Cláusula del consentimiento; debriefing | Anotar en incidentes; si afectó a expedientes concretos, marcarlos y reportar análisis con/sin ellos |
| 6 | Pérdida de datos (CSV corrupto, log incompleto) | Verificación nocturna del Día 2-3 | Respaldo diario del CSV en dos soportes; los tiempos de tratamiento sin log se reconstruyen con el cronómetro de respaldo del facilitador (por eso se recomienda medirlo siempre) |
| 7 | κ de Fleiss negativa o marginal en control | Salida del script | No "arreglar": reportar como hallazgo (la inconsistencia inter-examinador es parte del problema que la IA ataca) y discutir |
| 8 | El sistema sugiere siempre la misma categoría (rater degenerado) | Salida del script (κ de Cohen indefinida en `--gold` solo aplica a seniors; en el sistema se vería en la matriz de confusión) | Reportar exactitud por clase y no solo global; alertar al tutor — el modelo necesita reentrenamiento antes de evaluar |

---

## 7. Cronograma (1 semana)

| Día | Mañana | Tarde | Noche |
|---|---|---|---|
| **1** | Exportación del pool anonimizado por un tercero; script de selección estratificada (semilla); generación de `muestra_orden.csv` y `gold_standard.csv` sellado | Sesión de gold standard: senior A y senior B revisan independientemente (≈3 h c/u, pueden ser paralelas); consentimientos firmados; verificación del logging del sistema; calibración cruzada de instrumentos | Cálculo de κ de Cohen (`--gold`); si κ≥0.8 → confirmar sesiones; preparación de carpetas de expedientes anonimizadas por sesión |
| **2** | **E1 — S-T** (9:00-11:45) | **E2 — S-C1** (12:45-14:45) y **S-C2** (15:45-17:45) | Transcripción de hojas a CSV; respaldo |
| **3** | **E3 — S-C1** (9:00-11:00) y **S-C2** (12:00-14:00) | **E1 — S-C1** (15:00-17:00) | Transcripción; respaldo; chequeo de integridad (36-60 filas esperadas) |
| **4** | **E1 — S-C2** (9:00-11:00) | **E3 — S-T** (12:00-14:45) · **E2 — S-T** (15:30-18:15) — incluye SUS/TLX/debriefing | **Apertura del gold standard**; consolidación del CSV final; corrida completa del script; revisión de tablas/figuras |
| **5** | Redacción del capítulo con las plantillas (`plantillas_capitulo.md`): metodología + resultados | Discusión y limitaciones con el tutor; revisión cruzada de cada afirmación contra su IC | Ajustes finales; anexo con evidencias (semilla, consentimientos, hojas de incidentes) |

**Lavados resultantes:** E2: C2 (día 2, 17:45) → T (día 4, 15:30) = 45 h45'; E3: C2 (día 3, 14:00) → T (día 4, 12:00) = 22 h; E1: T (día 2, 11:45) → C1 (día 3, 15:00) = 27 h15'. Todos ≥ 22 h.

**Qué se recorta si algo se atrasa (en orden):** (1) expedientes 20→15 (pre-registrado); (2) NASA-TLX (opcional); (3) calibración cruzada extendida; **nunca** el gold standard, el consentimiento ni el contrabalanceo.

---

## 8. Párrafo final — justificación del máximo rigor alcanzable (para el anexo de la tesis)

Con tres examinadores y una semana calendario, el diseño aquí propuesto es el máximo rigor empírico alcanzable: el enfoque dentro-sujeto pareado convierte a cada examinador en su propio control, eliminando la confusión entre condición y persona que haría inválida cualquier comparación entre-sujetos con n=3; la muestra de 60 pares estratificados por clase Niza y tipo de signo maximiza la cobertura del flujo real dentro de la jornada laboral disponible; el gold standard con doble evaluación senior (κ ≥ 0.8) y adjudicación provee un criterio de referencia auditable; y la declaración explícita de "estudio piloto" con enfoque de estimación (tamaños del efecto con IC 95% bootstrap, pruebas de hipótesis etiquetadas como exploratorias) traduce honestamente la pérdida de potencia que implica el agrupamiento por examinador (potencia real estimada 25-40% para d=0.5 frente al 97% nominal). Lo que se **gana** respecto a un estudio multi-site ideal es la validez interna (control de orden, fatiga, cegamiento del seleccionador y del criterio) y la trazabilidad completa de las decisiones metodológicas; lo que se **pierde** es generalización externa (una sola oficina, un solo modelo, tres evaluadores del mismo equipo con posible familiaridad con el proceso) y la posibilidad de inferir efectos moderados con confianza estadística convencional. El valor defendible del estudio no está en "probar" la efectividad del sistema, sino en **estimar por primera vez, con controles explícitos y datos reales de OCPI, la magnitud de su efecto sobre tiempo, exactitud y consistencia**, dejando el protocolo replicable para una evaluación multi-site posterior.

---

## 9. Referencias

- Bangor, A., Kortum, P. T., & Miller, J. T. (2008). Determining what individual SUS scores mean: Adding an adjective rating scale. *Journal of Usability Studies, 4*(3), 114-123.
- Brooke, J. (1996). SUS: A "quick and dirty" usability scale. En P. W. Jordan et al. (Eds.), *Usability Evaluation in Industry* (pp. 189-194). Taylor & Francis.
- Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences* (2.ª ed.). Lawrence Erlbaum.
- Cumming, G. (2012). *Understanding the New Statistics: Effect Sizes, Confidence Intervals, and Meta-Analysis*. Routledge.
- Fleiss, J. L. (1971). Measuring nominal scale agreement among many raters. *Psychological Bulletin, 76*(5), 378-382.
- Hart, S. G., & Staveland, L. E. (1988). Development of NASA-TLX. En *Advances in Psychology* (Vol. 52, pp. 139-183). North-Holland.
- Keppel, G., & Wickens, T. D. (2004). *Design and Analysis: A Researcher's Handbook* (4.ª ed.). Pearson.
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics, 33*(1), 159-174.
- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika, 12*(2), 153-157.
- Passi, S., & Vorvoreanu, M. (2022). *Overreliance on AI: Literature review*. Microsoft Research.
- Sauro, J., & Lewis, J. R. (2016). *Quantifying the User Experience: Practical Statistics for User Research* (2.ª ed.). Morgan Kaufmann.
- Shapiro, S. S., & Wilk, M. B. (1965). An analysis of variance test for normality (complete samples). *Biometrika, 52*(3/4), 591-611.

> **Nota de verificación para el alumno:** la tesis cita "tasa de error humano 5-10% por fatiga cognitiva". Esa cifra debe tener fuente citada (estudio de OCPI, IPAS/CESTO o literatura). Si no la tiene, reformular como observación institucional sin cifra o usar la tasa de error del grupo control de ESTE benchmark como estimación local (con su IC).
