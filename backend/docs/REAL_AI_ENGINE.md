# Guía de integración del modelo real (RealAIEngine)

Este documento es el contrato para el equipo de ML. **No se toca DRF ni los
serializadores**: el backend solo conoce la interfaz `AIEngine`.

## 1. Interfaz

`apps/ai_engine/interfaces.py` define la ABC y los DTOs (dataclasses congelados):

```python
class AIEngine(ABC):
    def analyze_interferences(self, ctx: SignContext) -> InterferenceResult: ...
    def validate_niza(self, ctx: SignContext) -> NizaValidationResult: ...
    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult: ...
    def ocr_power(self, ctx: SignContext) -> PowerValidationResult: ...
    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult: ...
```

- `SignContext` es el DTO del expediente (sin ORM): nombre del signo, tipo,
  clase Niza principal, productos, solicitante, fechas y datos del poder.
- Los resultados son dataclasses planos; las apps de dominio los persisten
  (`save_interferences`, `save_niza_validation`, `save_distinctiveness`,
  `run_power_validation`). El motor NUNCA escribe en la base de datos.

## 2. Registro del motor (allowlist obligatoria)

```bash
# .env
AI_ENGINE_CLASS=apps.ai_engine.real.RealAIEngine   # default: apps.ai_engine.stub.StubAIEngine
```

`apps.ai_engine.registry.get_ai_engine()` valida la ruta contra la allowlist
anti-RCE ANTES de importarla y luego comprueba que implemente `AIEngine`.
**Paso previo obligatorio de la integración**: añadir la ruta exacta de la
clase a la constante en `apps/ai_engine/registry.py` (PR de código; en
producción las variables de entorno NO pueden ampliar la lista):

```python
# apps/ai_engine/registry.py
AI_ENGINE_ALLOWLIST: Final[frozenset[str]] = frozenset(
    {
        "apps.ai_engine.stub.StubAIEngine",
        "apps.ai_engine.real.RealAIEngine",   # <- registrada por defecto
    }
)
```

Si `AI_ENGINE_CLASS` apunta a una ruta fuera de la allowlist, el arranque de
producción falla con `ImproperlyConfigured` (fail-fast en
`config/settings/prod.py`) y en runtime `get_ai_engine()` rechaza la ruta sin
importarla — esto es deliberado: `import_string` sobre una ruta manipulada del
`.env` es un vector de ejecución remota de código (RCE). Para dobles del motor
en pruebas existe `AI_ENGINE_ALLOWLIST_OVERRIDE` (coma-separada), pero solo se
honra con `DEBUG=true`. Detalles: README §11.1.

Recomendaciones:

- Crea el módulo `apps/ai_engine/real.py` (o un paquete aparte importable) con
  tu clase `RealAIEngine`.
- Carga los pesos desde `ML_MODEL_PATH`/`ML_MODEL_VERSION` (nuevas variables de
  entorno leídas en `config/settings/base.py` si hace falta; DRF no cambia).
- Las tareas Celery (`run_analysis`, `draft_dictamen`) son idempotentes y con
  retry/backoff: el motor debe ser tolerante a re-invocaciones.

## 3. Arquitectura sugerida del modelo (referencia tesis)

| Componente | Entrada | Salida |
|---|---|---|
| CNN/Siamesa visual | imágenes del signo y de marcas de referencia | score visual 0-100 |
| Transformer fonético | transliteración ES de signos | score fonético |
| Embeddings semánticos (SBERT ES) | descripción + productos | score semántico/conceptual |
| Clasificador Niza | término + descripción | clase sugerida + confianza |
| Clasificador de distintividad | signo + clase | HIGH/MEDIUM/LOW/NONE |
| OCR + NLP (Tesseract/Paddle + RegEx + LLM) | PDF del poder | campos + bounding boxes + issues |

`analyze_interferences` debe fusionar los tres scores de similitud
(pesos configurables) y devolver los top-K con explicación por criterio
(texto en español, sin jerga de IA: el examinador es usuario final).

## 4. Aprendizaje activo (regla 8)

- Cada decisión del examinador genera `Feedback` con snapshots (`ai_output`,
  `human_decision`) y tipo `accept/correct/reject`.
- Estrategia de sampling: **el feedback negativo (`correct`/`reject`) pesa
  `AI_FEEDBACK_NEGATIVE_WEIGHT`** (env, default `3.0`) frente al positivo que
  pesa `AI_FEEDBACK_POSITIVE_WEIGHT` (env, default `1.0`) — hallazgo P2.8:
  los pesos viven en settings, NO en el código (antes estaban 3x/1x
  hardcodeados en `StubAIEngine.sampling_weight`).
  **OBLIGACIÓN CONTRACTUAL**: `RealAIEngine` DEBE leer los MISMOS settings al
  construir el dataset de fine-tuning — nunca re-hardcodear los pesos — para
  que cambiar `AI_ENGINE_CLASS` no altere el balance del dataset
  (véase `StubAIEngine.sampling_weight` como referencia y la nota en la
  docstring de `AIEngine`, `apps/ai_engine/interfaces.py`).
- Beat ejecuta `check_pending_feedback` cada hora: con ≥100 feedback nuevos
  encola `retrain_model` (trigger `AUTO_100`); el ADMIN también puede lanzarlo
  manualmente. Al terminar, los feedback usados se marcan
  `used_in_training=True` con su `training_batch_id`.

## 5. Ciclo de vida de versiones y guardia de F1 (regla 4)

1. `retrain_model` evalúa contra el lote de validación y crea `ModelVersion`
   (estado `SHADOW`) con `metrics {precision, recall, f1, accuracy}`.
2. Si `F1(nueva) < 0.95 * F1(activa)` el despliegue se **aborta** (audit
   `MODEL_RETRAINED {deployment: aborted}`) y la versión queda en `SHADOW`.
3. Si pasa, se activa (`activate_version`): la activa anterior pasa a
   `ARCHIVED` y se emiten `MODEL_RETRAINED` + `MODEL_ACTIVATED`.
4. Rollback manual (solo ADMIN) a cualquier versión; la guardia de F1 solo
   aplica a versiones más nuevas que la activa.

## 6. Checklist de integración

- [ ] Clase `RealAIEngine` implementa los 5 métodos con type hints y docstrings.
- [ ] Ruta de la clase registrada en `AI_ENGINE_ALLOWLIST` (`apps/ai_engine/registry.py`) — sin este paso el arranque de prod falla con `ImproperlyConfigured` (README §11.1).
- [ ] Determinismo controlado: versiones del modelo fijadas por `MODEL_VERSION`.
- [ ] Latencia bajo control (el job reporta progreso al cache Redis).
- [ ] Explicaciones por criterio en español para cada interferencia y para Niza/distintividad.
- [ ] `ocr_power` respeta la regla: `fecha_otorgamiento >= fecha_presentacion` ⇒ issue `ERROR`.
- [ ] Tests de integración del motor (mockeando pesos) en `apps/ai_engine/tests/`.
- [ ] Cambio de entorno: solo se modifica `AI_ENGINE_CLASS` en `.env` — cero cambios DRF
      (la clase debe estar ya en la allowlist; ver §2 y README §11.1).
