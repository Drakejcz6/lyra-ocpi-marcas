# Guion del Examinador + Hojas de Registro (para el facilitador)

Contenido: (A) texto literal de instrucciones por sesión — leerlo, no improvisar; (B) hoja de tiempos de control; (C) hoja de respuesta del examinador; (D) hoja de incidentes; (E) debriefing. El facilitador es el alumno (o el tutor si hay sesiones paralelas).

---

## A. Texto literal de instrucciones

### A.1 Inicio de la primera sesión (después de firmar el consentimiento)

> "Gracias por participar. Vas a examinar expedientes de marcas como los que trabajas habitualmente. Participarás en dos condiciones separadas: en una trabajarás con tu flujo habitual; en otra, con el sistema informático desarrollado en esta investigación. No sabemos si el sistema mejora o empeora tu exactitud: tú evalúas. En ambas condiciones, **trabaja con el rigor habitual; el tiempo se registra, pero no se te pide ir más rápido**. Al final de cada expediente marcarás tu dictamen en la hoja de respuesta y me avisarás verbalmente. Habrá pausas de cinco minutos cada cinco expedientes. Puedes abandonar en cualquier momento. ¿Tienes alguna pregunta?"

(Responder solo dudas logísticas. **No** explicar la hipótesis de la tesis ni la exactitud esperada del sistema.)

### A.2 Warm-up (2 expedientes fuera de la muestra)

> "Antes de empezar, harás dos expedientes de práctica, que no cuentan para el estudio, para familiarizarte con [el flujo de trabajo / el sistema]. En los de práctica el tiempo no se registra."

### A.3 Inicio de la sesión de tratamiento

> "En esta condición, el sistema te mostrará, para cada expediente, la búsqueda de antecedentes ya realizada y una sugerencia de dictamen con sus motivos. **Puedes aceptarla, modificarla o rechazarla según tu criterio profesional independiente; aceptarla o no depende solo de tu juicio.** El expediente no se cierra hasta que registres tu dictamen."

### A.4 Entre bloques (pausas)

> "Pausa de cinco minutos. El tiempo del expediente no corre durante las pausas."

### A.5 Cierre de la sesión de tratamiento

> "Gracias. Ahora dos cuestionarios sobre tu experiencia con el sistema (SUS y TLX), y después tres preguntas abiertas. El cronómetro de esta parte no importa: responde con calma."

Al **final de la última sesión de cada examinador** (debriefing completo): explicar el propósito real del estudio, recordar la restricción de confidencialidad hasta el viernes, y agradecer. No mostrar resultados parciales.

---

## B. Hoja de tiempos — condición control (facilitador)

Sesión: ⟨S-C1 / S-C2⟩ · Examinador: ⟨Ei⟩ · Fecha: ⟨dd/mm⟩ · Facilitador: ⟨nombre⟩

| # | Expediente | Hora inicio (cronómetro 0) | Pausa intermedia (s) | Hora dictamen | Tiempo neto (min) | Observaciones |
|---|---|---|---|---|---|---|
| 1 | ⟨EXP-xxx⟩ | | | | | |
| 2 | | | | | | |
| ... | | | | | | |
| 10 | | | | | | |

Reglas: (1) iniciar el cronómetro al abrir la carpeta del expediente; (2) detener cuando el examinador marque el dictamen y avise; (3) durante las pausas programadas, pausar el cronómetro y anotar los segundos en la columna "Pausa"; (4) anotar cualquier interrupción en la hoja de incidentes (D). Transcribir a `datos_benchmark.csv` (columna `tiempo_seg` = tiempo neto × 60) la misma noche.

---

## C. Hoja de respuesta del examinador (una fila por expediente)

| # | Expediente | Dictamen (favorable / objeción / denegatoria) | ¿Comentarios? (opcional) |
|---|---|---|---|
| 1 | ⟨EXP-xxx⟩ | | |
| 2 | | | |
| ... | | | |

En la condición de tratamiento, el examinador no rellena esta hoja: el dictamen se registra en el sistema (quedará en el log). La columna `aceptada_ia` se calcula después comparando el dictamen registrado con la sugerencia del sistema (no se le pregunta al examinador si "aceptó": se evita el sesgo de respuesta).

---

## D. Hoja de incidentes (una fila por evento, ambas condiciones)

| Fecha/hora | Sesión | Expediente | Tipo de incidente (fallo sistema / interrupción / consulta a colegas / abandono temporal / otro) | Duración | Acción aplicada (§riesgos del anexo) |
|---|---|---|---|---|---|
| | | | | | |

Los incidentes de fallo del sistema NO excluyen al examinador del análisis (criterio ITT); el tiempo de indisponibilidad se resta del expediente afectado y así se anota.

---

## E. Debriefing (3 preguntas, transcribir literalmente)

1. ¿Qué fue lo más difícil de la tarea en cada condición?
2. ¿En qué casos dudaste de la sugerencia del sistema? ¿Por qué?
3. ¿Qué le pedirías cambiar al sistema?

Uso en la tesis: citas anónimas en la discusión (contextualizan la sobrediencia y la aceptación).

---

## F. Checklist del facilitador por sesión

- [ ] Consentimiento firmado (solo primera sesión) y cuestionario de caracterización.
- [ ] Carpeta de expedientes en el orden aleatorio asignado (`muestra_orden.csv`) — el mismo orden se usará en su otra condición.
- [ ] Cronómetro listo (control) / verificación de logging del sistema (tratamiento).
- [ ] Sin presencia de otras personas ni interrupciones durante la sesión.
- [ ] Pausas aplicadas cada 5 expedientes y cronómetro pausado.
- [ ] Hojas B/C/D completas y firmadas.
- [ ] SUS + TLX + debriefing (solo al final de la sesión de tratamiento).
- [ ] Transcripción al CSV la misma noche + respaldo en segundo soporte.
