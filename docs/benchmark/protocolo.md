# Protocolo operativo del benchmark (resumen ejecutable)

> Versión condensada del pre-registro [`ANEXO_METODOLOGICO.md`](ANEXO_METODOLOGICO.md).
> Ante cualquier duda, manda el anexo completo. **Duración total: 1 semana
> calendario.** Presupuesto fijo: 3 examinadores, 40 expedientes, sesiones
> de 2-3 h.

## Diseño en una línea

Cada examinador hace **los mismos 40 expedientes en dos condiciones**
(tratamiento = con el sistema IA; control = proceso manual), separadas por
≥ 22 h, con contrabalanceo ABBA (2 examinadores AB, 1 BA) y orden de
expedientes aleatorizado (semilla fija).

## Hipótesis (familia primaria, α corregido = 0.025)

- **H1**: el tiempo por expediente en tratamiento es menor que en control
  (H0: μ_trat ≥ μ_ctl) — t pareada o Wilcoxon según Shapiro-Wilk.
- **H2**: la tasa de error contra gold standard en tratamiento es menor
  (H0: p_trat ≥ p_ctl) — McNemar exacto.

Variables secundarias (descriptivas): κ Fleiss inter-examinador, aceptación
IA y sobrediencia, matriz de confusión del sistema, NASA-TLX abreviado, SUS
(al final de la condición tratamiento).

## Día 1 — Preparación (4-5 h)

- [ ] Confirmar 3 examinadores + 2 seniors adjudicadores; agendar sesiones.
- [ ] Firmar consentimientos (`consentimiento_informado.md`) + caracterización.
- [ ] Extraer 40 expedientes históricos, anonimizar, estratificar por clase
  Niza (top-5) × tipo de signo (denominativo/figurativo/mixto), aleatorizar
  con semilla fija.
- [ ] Seniors emiten gold standard **independiente** en formulario sellado;
  desacuerdos → tercer senior.
- [ ] Validar κ de Cohen del gold standard:
  `python3 scripts/benchmark_analysis.py datos/gold_standard.csv --gold`
  — **umbral κ ≥ 0.8; si falla, revisar criterios y recalcular** (plan B en
  el anexo §7).
- [ ] Ensayo técnico: sistema arriba, `seed_demo`, cronómetros, hojas impresas.

## Días 2-3 — Sesiones (2-3 h cada una)

Por examinador y por sesión (guion completo: `guion_examinador.md`):

1. Instrucciones literales neutrales (sin revelar hipótesis ni que el
   sistema es objeto de estudio favorable/desfavorable).
2. **Calentamiento**: 2 expedientes de práctica (no se analizan).
3. 20 expedientes de la condición asignada; **pausa cada 5** (≥ 3 min).
4. Tiempo: **log del sistema** (tratamiento) / **cronómetro externo**
   (control). Nunca auto-reporte.
5. Registro: hoja de respuesta por expediente + hoja de incidentes
   (caídas, dudas, interrupciones) — todo incidente queda registrado (ITT).
6. Al terminar la condición tratamiento: **SUS** (10 ítems) + NASA-TLX.
7. Lavado ≥ 22 h antes de la segunda condición.

Asignación ABBA: E1=AB, E2=AB, E3=BA.

## Día 4 — Datos y análisis

- [ ] Transcribir hojas a `datos/datos_benchmark.csv` (esquema de columnas
  documentado en el ANEXO §4 y validado por el script), SUS y TLX a sus CSVs.
- [ ] Revisión de calidad (valores faltantes, rangos, duplicados) — el script
  falla con mensajes claros si algo no cuadra.
- [ ] Análisis completo:

```bash
python3 scripts/benchmark_analysis.py datos/datos_benchmark.csv \
    --gold datos/gold_standard.csv --sus datos/sus.csv --tlx datos/tlx.csv \
    --salida resultados
```

- [ ] Salida: tablas CSV+Markdown, 5 figuras PNG 300 dpi, informe resumen.
- [ ] Análisis de sensibilidad excluyendo al examinador menos experimentado
  (incluido en el script).

## Día 5 — Redacción

- [ ] Rellenar `plantillas_capitulo.md` (tablas 1-8 + captions figuras 1-5)
  desde `resultados/`.
- [ ] Redactar la narrativa del capítulo 5
  (`../tesis/capitulos/05-resultados.md`) siguiendo sus instrucciones
  condicionales (qué escribir según el IC de cada hipótesis).
- [ ] Actualizar resumen/conclusiones con las 2-3 cifras principales.
- [ ] Checklist de integridad del capítulo (plantillas_capitulo.md, final).

## Riesgos con plan B (resumen; detalle en ANEXO §7)

| Riesgo | Plan B |
|---|---|
| Un examinador abandona | continuar con n=2, declararlo piloto n=2 en limitaciones |
| κ gold < 0.8 | tercer senior adjudicador + revisión de criterios; si no escala, consenso de 3 |
| Falla del sistema en sesión | registrar incidente, tiempo del expediente afectado NO se elimina (ITT); reparar y continuar |
| Sesiones exceden 3 h | reducir a 15 expedientes/examinador (n=45 mediciones/condición) y reportarlo |
| Datos faltantes al analizar | el script reporta fila a fila; corregir contra hojas de campo, nunca inventar |
