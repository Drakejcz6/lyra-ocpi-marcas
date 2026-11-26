# Capítulo 5. Evaluación de resultados

> **Estado:** PLANTILLA — la columna vertebral está lista. TODO(P0) rellenar
> cada `⟨valor⟩` con las salidas reales de `docs/benchmark/resultados/` y las
> plantillas APA de [`../../benchmark/plantillas_capitulo.md`](../../benchmark/plantillas_capitulo.md).
> Regla dura: **ninguna cifra se escribe a mano** — se copia de la salida del
> script y se cita su archivo de origen.

## 5.1 Verificación del software (pruebas)

- TODO(P0): pegar del PP3 y actualizar: 259 tests backend sobre PostgreSQL 16
  real, cobertura 85.3% (gate CI ≥ 80%), carril SQLite de portabilidad;
  suite frontend Vitest + RTL + jest-axe con cobertura ≥ 70% en las carpetas
  de dominio (`frontend/vitest.config.ts`).
- Contrato: `drf-spectacular --validate` sin errores; schemathesis contra la
  API real sin 5xx ni respuestas no documentadas; tipos TS sincronizados con
  `openapi.yaml` (`check_ts_contract.sh`).
- TODO(P0): si se corrigen defectos durante la ejecución, tabla resumen de
  defectos encontrados/corregidos (fuente: issues del repo).

## 5.2 Rendimiento

- TODO(P0): tabla del PP3 con la medición del dashboard: primera consulta
  ~920 ms y ~1.4 ms con cache sobre 200k registros
  (`GET /api/v1/dashboard/summary`; pruebas de rendimiento en
  `backend/apps/dashboard/tests/test_dashboard_performance.py`).
- TODO(P0): condiciones de la medición (hardware, PostgreSQL, volumen).

## 5.3 Validación empírica con examinadores (benchmark)

Diseño: estudio piloto dentro-sujeto pareado (3 examinadores × 40
expedientes, contrabalanceo ABBA), gold standard por consenso senior con
κ ≥ 0.8. Protocolo completo: [`../../benchmark/ANEXO_METODOLOGICO.md`](../../benchmark/ANEXO_METODOLOGICO.md).

### 5.3.1 Caracterización de la muestra y participantes
- Tabla 1 (muestra estratificada) y Tabla 2 (perfil de examinadores).
  TODO(P0): valores desde `resultados/tablas/tabla1_muestra.md` y `tabla2_examinadores.md`.

### 5.3.2 Calidad del gold standard
- κ de Cohen entre seniors = ⟨valor⟩ (umbral exigido ≥ 0.8).
  TODO(P0): desde `resultados/tablas/validacion_gold_standard.md`.

### 5.3.3 H1 — Tiempo por expediente
- Control ⟨M, DE⟩ vs tratamiento ⟨M, DE⟩; prueba: t pareada / Wilcoxon según
  Shapiro-Wilk; ⟨estadístico, p⟩; tamaño de efecto d_z con IC 95% bootstrap.
- TODO(P0): desde `resultados/tablas/tabla3_descriptivos.md`,
  `tabla4_hipotesis.md` y figura 1 (boxplot).

### 5.3.4 H2 — Tasa de error contra el gold standard
- Errores control ⟨%⟩ vs tratamiento ⟨%⟩; prueba pareada para binaria
  (McNemar exacto) + g de Cohen; IC de Wilson para cada tasa.
- TODO(P0): desde `resultados/tablas/tabla4_hipotesis.md` y figura 2.
- Interpreta el IC aunque no haya significación (diseño piloto).

### 5.3.5 Concordancia entre examinadores y desempeño del sistema
- κ de Fleiss control vs tratamiento (con IC bootstrap).
  TODO(P0): `tabla_kappa.md`.
- Matriz de confusión sistema vs gold standard: exactitud, precisión,
  sensibilidad. TODO(P0): `tabla5_matriz_confusion.md` + `tabla5b_metricas_sistema.md`
  y figura 3.

### 5.3.6 Aceptación de la propuesta IA y carga mental
- Tasa de aceptación ⟨%⟩, sobrediencia ⟨n⟩ (figura 4; `tabla_aceptacion_ia.md`).
- NASA-TLX abreviado: TODO(P0) `tabla_tlx.md`.

### 5.3.7 Usabilidad (SUS)
- SUS por examinador y global ⟨valor⟩ con interpretación Bangor (figura 5;
  `tabla6_sus.md`).

### 5.3.8 Análisis de sensibilidad
- Re-ejecución excluyendo al examinador menos experimentado: TODO(P0)
  `tabla_sensibilidad.md` — ¿cambian las conclusiones?

## 5.4 Discusión

- TODO(P0): interpretar cada resultado EN CONTEXTO (¿qué significa para el
  trabajo diario del examinador OCPI?), contrastar con la literatura del
  marco teórico y con las hipótesis del PP3.
- TODO(P0): declarar explícitamente el alcance del estudio (piloto, n=3,
  single-site) y qué afirma/no afirma el diseño
  (checklist de validez: [`../../benchmark/ANEXO_METODOLOGICO.md`](../../benchmark/ANEXO_METODOLOGICO.md) §6).

## 5.5 Aporte del sistema al proceso de la OCPI

TODO(P0): cerrar el capítulo vinculando resultados ↔ objetivos específicos
(introducción §1.4): qué objetivo cumple con qué evidencia.
