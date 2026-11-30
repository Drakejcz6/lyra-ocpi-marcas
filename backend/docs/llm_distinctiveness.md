# Distintividad mejorada con LLM local + Decreto-Ley 103/2025 (OCPI)

Mejora del análisis de distintividad del backend OCPI usando el modelo local
`Llama-3.2-1B-Instruct-Q4_K_M.gguf` (servido con `llama-cpp-python`), con el
texto LITERAL del **Decreto-Ley 103/2025 "De marcas y nombres comerciales"**
anclado al prompt para que el modelo no alucine artículos.

- SIN modificar `apps/ai_engine/real.py` (RealAIEngine) — cero líneas tocadas.
- SIN cambiar el contrato (`interfaces.DistinctivenessResult`, serializador,
  vistas, modelos Django ni migraciones).
- Con separación de responsabilidades: TODO el análisis de distintividad vive
  en `backend/apps/distinctiveness`; `apps/ai_engine` solo aporta el pegamento
  de una clase.

## 1. Qué cambia y qué no

| Componente | ¿Cambia? |
| --- | --- |
| `apps/ai_engine/interfaces.py` | No (mismo `DistinctivenessResult`) |
| `apps/ai_engine/real.py` (RealAIEngine) | No (cero líneas tocadas) |
| `apps/distinctiveness/llm.py` | **Nuevo** (analizador LLM + mixin de orquestación) |
| `apps/distinctiveness/legal_corpus.py` | **Nuevo** (corpus normativo literal del DL 103/2025) |
| `apps/distinctiveness/tests/test_distinctiveness_llm.py` | **Nuevo** (tests con modelo falso) |
| `apps/ai_engine/llama_engine.py` | **Nuevo** (motor drop-in por MRO, una clase) |
| Modelos Django / migraciones | No |
| Serializador / vista / servicios `distinctiveness` | No |
| `config/settings/base.py` | +1 bloque (snippet incluido) |
| `apps/ai_engine/registry.py` | +1 ruta en `AI_ENGINE_ALLOWLIST` |

La cadena de decisión de `evaluate_distinctiveness` pasa de:

```
BETO -> fallback semántico -> heurística
```

a:

```
reglas (AI_GENERIC_TERMS) -> LLM (GGUF, anclado al DL 103/2025) -> BETO -> fallback semántico
```

## 2. Anclaje normativo (anti-alucinación de artículos)

El corpus legal fue verificado contra la Gaceta Oficial: **GOC-2026-348-O50,
Edición Ordinaria No. 50, 9 de junio de 2026** (Decreto-Ley 103/2025 del
Consejo de Estado, con el Decreto 151/2026 como Reglamento). Los artículos
relevantes para la distintividad, transcritos LITERALMENTE en
`apps/distinctiveness/legal_corpus.py`:

| Artículo | Contenido | Uso en el pipeline |
| --- | --- | --- |
| **Art. 2.1** | Definición de marca: signo que "sirva para distinguir productos o servicios de sus similares en el mercado" | Base de los niveles `MEDIUM`/`HIGH` |
| **Art. 16.1.b** | "consista exclusiva o esencialmente en signos o elementos que indiquen el género, o se hayan convertido en habituales en el lenguaje corriente o en las prácticas comerciales, o sea la designación técnica o científica" | Genérico → `NONE` |
| **Art. 16.1.c** | "elementos que sirvan en el comercio para indicar los propios productos o servicios, su especie o naturaleza, la calidad, la cantidad, el destino, el valor, la procedencia geográfica, la época de producción…" | Descriptivo → `LOW`. OJO: la procedencia geográfica (HABANA, CUBA) es descriptiva por inciso c), no genérica |
| **Art. 16.1.a/d/e** | No cumple la definición de marca; forma usual del producto/envase; ventaja meramente funcional | Carente → `NONE` |
| **Art. 16.2** | "No obstante lo previsto en los incisos a) y c)… el signo ha adquirido **aptitud distintiva** respecto de los productos o servicios" por uso en el país | Sugerencia de evaluación de uso al examinador |
| **Art. 29** | El examen sustantivo (el que automatiza este sistema) | Contexto operativo |

Triple mecanismo anti-alucinación:

1. **Prompt anclado**: el prompt del sistema incluye el texto literal
   (`legal_corpus.normative_block()`) y prohíbe citar artículos fuera de ese
   bloque; los criterios operativos del prompt están derivados de los incisos
   REALES (incluida la salvedad "exclusiva o esencialmente" para compuestos).
2. **Cita compuesta solo por código**: `normative_reference` del resultado
   sale SIEMPRE de `legal_corpus.normative_for(level, is_generic)` — el LLM
   jamás compone la referencia normativa.
3. **Corpus separado y auditable**: si cambia la norma (nuevo Decreto-Ley o el
   Reglamento 151/2026), se actualiza `legal_corpus.py` y el prompt queda
   alineado sin tocar la lógica del análisis.

## 3. Separación de responsabilidades (arquitectura)

```
apps/ai_engine/                    (motor: contrato y motores)
├── interfaces.py                  AIEngine + DTOs (SIN cambios)
├── real.py                        RealAIEngine (SIN cambios)
├── llama_engine.py                NUEVO: class LlamaAIEngine(LLMDistinctivenessMixin, RealAIEngine)
└── registry.py                    +1 línea en AI_ENGINE_ALLOWLIST

apps/distinctiveness/              (dominio: TODO el análisis de distintividad)
├── llm.py                         NUEVO: LLMDistinctivenessAnalyzer (reglas→LLM→validación→fusión)
│                                        + LLMDistinctivenessMixin (orquestación con BETO/fallback)
├── legal_corpus.py                NUEVO: texto literal DL 103/2025 + mapa normativo por nivel
└── tests/test_distinctiveness_llm.py  NUEVO: suite pytest con modelo falso
```

Flujo dentro del pipeline existente: `tasks.py` → `get_ai_engine()`
(`LlamaAIEngine`) → `evaluate_distinctiveness(ctx)` resuelto por el mixin →
`apps.distinctiveness.llm` → `services.save_distinctiveness(exam, result)` (sin cambios).

## 4. Reglas del pipeline

1. **Catálogo genérico primero** (`AI_GENERIC_TERMS`): acierto FUERTE (el
   signo completo es un término del catálogo, o monopalabra genérica:
   `"RON"`, `"CAFÉ"`) → resultado determinístico `NONE`, confianza 0.95, sin
   llamar al LLM, citando los incisos b) y c) del Art. 16.1. Acierto BLANDO
   (término dentro de un compuesto: `"RON Isla"`) → NO decide nada (la ley
   exige consistir "exclusiva o esencialmente" en tales elementos): se
   informa al prompt y al examinador.
2. **LLM primario** (modo `always`, por defecto): el GGUF evalúa con el
   marco normativo en el prompt y responde JSON forzado por gramática (GBNF).
3. **BETO como segunda opinión independiente**: no se inyecta en el prompt
   (con un 1B el anclaje domina). Fusión a posteriori: acuerdo de nivel →
   confianza `max(LLM, BETO) + 0.05`; discrepancia → gana el LLM con tope
   0.80 + sugerencia explícita de revisión humana.
4. **Degradación honesta**: sin lib, sin GGUF o salida no interpretable →
   BETO decorado o la cadena semántica original. Nada tumba el análisis del
   expediente.

Modos (`AI_DISTINCTIVENESS_LLM_MODE`): `always` (default) | `fallback` (BETO
manda si confía ≥ 0.55) | `off` (comportamiento actual exacto).

## 5. Instalación

1. **Dependencia** (venv del backend activo):

   ```bash
   pip install -r requirements-llm.txt        # CPU (wheel precompilado en PyPI)
   ```

   GPU NVIDIA opcional (mucho más rápido):

   ```bash
   pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu121
   ```

   En dev Windows, el wheel CPU de PyPI basta; no interfiere con el PATH de
   Tesseract ni requiere GTK (lección de WeasyPrint): el fallo de DLL nativas
   se captura como `OSError` y degrada con gracia.

2. **Modelo**: el GGUF que ya descargó. Por defecto
   `backend/ml_models/Llama-3.2-1B-Instruct-Q4_K_M.gguf`; ajústelo con:

   ```dotenv
   LLM_MODEL_PATH=D:\Modelos\Llama-3.2-1B-Instruct-Q4_K_M.gguf
   ```

3. **Settings**: pegue `config/settings_llm_snippet.py` en
   `config/settings/base.py` (sección "IA desacoplada").

4. **Allowlist** (mitigación RCE de `get_ai_engine()`): en
   `apps/ai_engine/registry.py` añada:

   ```python
   "apps.ai_engine.llama_engine.LlamaAIEngine",
   ```

5. **Activar el motor**:

   ```dotenv
   AI_ENGINE_CLASS=apps.ai_engine.llama_engine.LlamaAIEngine
   ```

6. **Reiniciar el worker de Celery**: la carga fallida se memoriza por
   proceso (por diseño). `worker_ready` ya llama a `warmup()` → el GGUF se
   mapea (mmap) una vez por worker y las páginas de solo lectura se
   comparten tras el fork.

## 6. Verificación

```bash
# Smoke sin pytest ni GGUF: 51 escenarios (corpus legal, reglas, contrato,
# coerción, matriz de consistencia, fusión BETO, degradación, MRO):
python scripts/verify_llm_distinctiveness.py

# Suite pytest (modelo FALSO: corre en cualquier entorno, incluida la suite
# con pgserver, sin red ni pesos):
pytest apps/distinctiveness/tests/test_distinctiveness_llm.py -v
```

Cobertura de la suite: anclaje del prompt al corpus (Art. 2.1, 16.1, 16.2
presentes y prohibición de citar fuera del marco), transcripción literal del
corpus, mapa normativo por nivel, reglas fuertes/blandas con tildes, escala
de confianza 0-1, coerción de tipos, matriz de consistencia, fusión
acuerdo/discrepancia, degradación sin LLM/GGUF, warmup idempotente,
orquestación del mixin en los 3 modos y un smoke REAL optativo con el GGUF
(skip silencioso si faltan lib o modelo — patrón de guardia de WeasyPrint).

Salida esperada del verificador standalone: `RESULTADO: 51 PASS, 0 FAIL`.

## 7. Salvaguardas de diseño (lo que NO puede salir mal)

- **JSON garantizado**: `response_format={"type": "json_object", "schema": ...}`
  compila el schema a gramática GBNF en llama.cpp; versiones sin soporte de
  `schema` caen automáticamente al camino por regex; si nada funciona, el
  resultado es `None` y el mixin cae a BETO/semántico.
- **Coerción defensiva**: `"true"` (string), `0/1`, confianza 0-1 o 0-100 —
  todo se normaliza. Escala de salida **0-1**, idéntica a `_evaluate_with_bert`,
  para que `draft_dictamen` y `compute_ai_confidence` sigan promediando fracciones.
- **Matriz de consistencia anclada a la ley**: genérico (16.1.b) → `NONE` +
  carente; descriptivo (16.1.c) → `LOW`; carente no puede ser `HIGH/MEDIUM`.
- **Normativa sin alucinaciones**: ver sección 2 — corpus literal + cita
  compuesta solo por código.
- **Prompt saneado**: nombre (200), descripción (600), productos (15 × 80
  chars) truncados; el expediente más grande no dispara el contexto del modelo.
- **Hilos y workers**: carga bajo lock + inferencia serializada por proceso;
  singleton por proceso (`get_distinctiveness_llm_analyzer`) para que el GGUF
  sobreviva a nuevas instancias de `get_ai_engine()`.

## 8. Expectativas realistas del 1B y siguientes pasos

- `Llama-3.2-1B-Instruct-Q4_K_M` (~0.8 GB, ~1 GB de RAM): con el corpus legal
  en el prompt es notablemente más fiable que sin él para clasificar
  genérico/descriptivo y fundar la explicación con los incisos correctos.
  En casos sutiles puede titubear: por eso la fusión con BETO y la revisión
  humana quedan en la salida.
- Latencia: ~1-3 s por evaluación en CPU (2-4 hilos), ~0.3 s en GPU, dentro
  de la tarea Celery `run_analysis` junto al resto del análisis.
- Subir de modelo NO exige tocar código: cualquier GGUF chat (Llama-3.2-3B,
  Qwen2.5-7B, …) funciona cambiando `LLM_MODEL_PATH` (y `LLM_N_GPU_LAYERS`
  si hay GPU).
- El ciclo de aprendizaje activo (`DistinctivenessFeedback`, pesos
  `AI_FEEDBACK_NEGATIVE/POSITIVE_WEIGHT`) sigue intacto: las correcciones del
  examinador alimentan el mismo pipeline de reentrenamiento de BETO.
- La validación legal definitiva sigue siendo del examinador: el sistema
  recomienda, nunca decide.
