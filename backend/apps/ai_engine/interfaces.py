"""Interfaz abstracta del motor de IA y DTOs desacoplados del ORM.

El resto del sistema SOLO depende de `AIEngine` y de los dataclasses aquí
definidos. El contexto del examen se transfiere como `SignContext`, por lo
que el motor no conoce Django y puede vivir en cualquier proceso/proyecto.

Nota de hashabilidad: todos los dataclasses son ``frozen=True``, lo que
implica que ``__hash__`` se genera automáticamente. ``__hash__`` fallará en
runtime si algún campo es una ``list`` (p. ej. ``InterferenceItem.similarity_types``,
``DraftDictamenResult.legal_basis`` o ``DistinctivenessResult.reasoning_steps``).
En la práctica estas instancias NO se hashean (se pasan por argumento entre
procesos o se serializan); si en algún momento se hace ``set(items)`` o se
usan como clave de dict, ese hash fallará. Si eso ocurre, migrar los ``list``
a ``tuple`` es la solución.

Warmup del motor (fix cold-start): ``AIEngine.warmup()`` es un hook opcional
que las implementaciones pesadas (``RealAIEngine``) sobrescriben para cargar
eagerly torch, sentence_transformers, pesos y dependencias externas. El
worker de Celery lo invoca en ``worker_ready`` (una vez por worker) y la
tarea ``run_analysis`` lo invoca como red de seguridad (idempotente). El
``StubAIEngine`` y los mocks no lo sobrescriben: la base devuelve ``None``
sin coste.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable


# Tipo del callback de progreso. Recibe:
#   - pct: 0..100 (porcentaje global del job).
#   - stage: descripción humana de la etapa actual (p. ej. "Niza 45%").
# El motor NO conoce `job_id`; `tasks.py` se encarga de cerrar sobre él y
# llamar `update_job(job_id, progress=..., stage=...)`.
ProgressCallback = Callable[[int, str], None]


@dataclass(frozen=True)
class SignContext:
    """DTO de contexto de una solicitud de marca (built por apps.exams.services).

    Los campos marcados como "opcionales para motores avanzados" permiten que
    ``RealAIEngine`` acceda a datos que el ``StubAIEngine`` no necesita: rutas
    locales de imágenes/documentos y catálogos pre-cargados de marcas de
    referencia y glosario Niza. Si el builder no los rellena, el motor degrada
    de forma honesta (resultados vacíos, no inventados) en vez de fallar.

    Contrato de cada campo opcional:

    - ``sign_image_path``: ruta local al archivo de imagen del signo
      (``Exam.sign_image``). Si es ``None``, el motor no puede hacer
      comparación visual y lo reporta como issue, no como crash.

    - ``power_document_path``: ruta local al PDF/imagen del poder notarial
      (``ExamDocument(doc_type=POWER)``). Si es ``None``, el motor devuelve
      un ``PowerValidationResult`` con issue ERROR, no excepción.

    - ``power_text``: texto YA extraído del PDF del poder (nativo + OCR
      fallback) por ``apps.common.pdf_text.extract_text``. Lo rellena
      ``apps.documents.services.run_power_validation`` antes de llamar a
      ``engine.ocr_power(ctx)``. Si viene vacío (``None`` o ``""``), el
      motor es libre de extraerlo por su cuenta desde
      ``power_document_path``. Este campo evita que el engine repita el
      trabajo de OCR cuando el servicio ya lo hizo.

    - ``reference_trademarks``: marcas existentes contra las que comparar.
      Cada elemento debe exponer al menos ``name`` (o ``trademark_name``),
      ``niza_class``. Opcionales: ``description``, ``holder``,
      ``image_path``, ``registration_number``, ``source``. El motor usa
      ``_field`` (getattr/dict.get) para leerlos, así que sirven tanto
      dataclasses como dicts.

    - ``glossary``: términos del glosario Niza con su clase. Cada elemento
      debe exponer ``term`` y ``niza_class``. El motor compara los
      productos del examen contra este catálogo para sugerir
      reclasificaciones.

    Si ``reference_trademarks`` o ``glossary`` llegan vacíos, ``validate_niza``
    y ``analyze_interferences`` devuelven resultados vacíos pero válidos
    (lista vacía, confianza 0) — el motor NUNCA inventa datos.
    """

    # --- Datos sustantivos del expediente (todos los motores los usan) ---
    exam_id: str
    file_number: str
    trademark_name: str
    sign_type: str  # WORD | FIGURATIVE | MIXED | THREE_D | SOUND
    sign_description: str
    niza_class: int
    products: tuple[tuple[str, int], ...] = ()
    applicant_name: str = ""
    applicant_country: str = ""
    filed_at: date | None = None
    has_representative: bool = False
    representative_name: str = ""
    power_number: str = ""
    power_date: date | None = None

    # --- Opcionales para motores avanzados (RealAIEngine) ---
    # Rutas locales; el builder decide si las expone (disco compartido o
    # ya descargadas desde storage). Ver contrato en el docstring de la clase.
    sign_image_path: str | None = None
    power_document_path: str | None = None
    # Texto ya extraído (nativo + OCR) por apps.common.pdf_text. Si es None
    # o "", el motor puede extraerlo desde `power_document_path`. Rellenado
    # por apps.documents.services.run_power_validation antes de ocr_power().
    power_text: str | None = None

    # Catálogos pre-cargados (evitan que el motor consulte BD, que no conoce).
    reference_trademarks: tuple[Any, ...] = ()
    glossary: tuple[Any, ...] = ()


@dataclass(frozen=True)
class InterferenceItem:
    """Una marca de referencia que interfiere con el signo solicitado.

    `score` es el global fusionado (pesos visual/fonético/semántico) que se
    usa para el orden por defecto. Los `*_score` individuales permiten al
    frontend ordenar cada pestaña por SU criterio y mostrar el desglose al
    examinador. Son opcionales (None) para compatibilidad con resultados ya
    persistidos antes de existir estos campos.
    """

    trademark_name: str
    holder: str
    niza_class: int
    similarity_types: list[str]  # ["VISUAL", "PHONETIC", "SEMANTIC"] que superaron umbral
    score: float  # global fusionado 0-100
    explanation: str
    source: str
    registration_number: str | None = None
    visual_similarity_url: str | None = None
    # Scores individuales 0-100 (None si el enfoque no aplica a este ref:
    # p. ej. refs sin imagen no tienen visual_score).
    visual_score: float | None = None
    phonetic_score: float | None = None
    semantic_score: float | None = None


@dataclass(frozen=True)
class InterferenceResult:
    items: list[InterferenceItem] = field(default_factory=list)


@dataclass(frozen=True)
class NizaItemResult:
    term: str
    current_class: int
    suggested_class: int
    confidence: float  # 0.0-1.0
    is_valid: bool
    observation: str = ""


@dataclass(frozen=True)
class NizaValidationResult:
    items: list[NizaItemResult] = field(default_factory=list)
    overall_confidence: float = 0.0  # 0.0-1.0
    summary: str = ""


@dataclass(frozen=True)
class ReasoningStep:
    """Un paso del razonamiento que llevó a la decisión de distintividad.

    Traza AUDITABLE: ``title`` es la acción realizada y ``detail`` el
    resultado específico de esa acción para ESTE signo, con la evidencia
    citada. No es el monólogo crudo del LLM: texto controlado, determinista
    cuando lo genera ``distinctiveness_trace.build_trace``.

    Reglas de emisión (innegociables):
    - El ÚLTIMO paso SIEMPRE es la decisión + su fundamento
      (``normative_reference``).
    - La evidencia es específica (qué término, qué catálogo, qué clase);
      nunca opiniones genéricas tipo "la marca parece débil".
    - Si el motor no tiene evidencia para un paso, el paso se omite: la
      traza honesta es corta, no rellena.
    """

    title: str
    detail: str


@dataclass(frozen=True)
class DistinctivenessCriterion:
    """Criterio ponderado en la evaluación de distintividad, con veredicto.

    ``key`` es estable (para tests/i18n): GENERIC_TERM, DESCRIPTIVE_TERM,
    LAUDATORY_TERM, COINED_TERM, SUGGESTIVE, LACKING_DISTINCTIVENESS...
    ``impact``: STRENGTHENS (fortalece la distintividad) | WEAKENS (la
    debilita) | NEUTRAL (ponderado sin efecto decisivo).
    ``source``: origen de la evidencia (p. ej. "productos del expediente y
    glosario Niza", nombre del lexicón del motor). Vacío si no aplica.
    """

    key: str
    label: str
    impact: str = "NEUTRAL"  # STRENGTHENS | WEAKENS | NEUTRAL
    evidence: str = ""
    source: str = ""


@dataclass(frozen=True)
class DistinctivenessResult:
    """Evaluación de distintividad (regla de negocio: IA solo recomienda).

    Traza de decisión (por qué se llegó a ``level``): ``reasoning_steps`` y
    ``criteria`` son OPCIONALES para compatibilidad con resultados ya
    persistidos antes de existir estos campos — el serializador los omite si
    faltan y el frontend oculta las secciones correspondientes.
    ``model_version`` identifica el motor que emitió la traza (pie de la
    sección en el frontend).

    Persistencia: guardar el resultado COMPLETO (``dataclasses.asdict``), no
    campos seleccionados, para que la traza quede reproducible ante revisión
    o apelación (mismo principio append-only de la auditoría).
    """

    level: str = "MEDIUM"  # HIGH|MEDIUM|LOW|NONE
    is_generic: bool = False
    is_descriptive: bool = False
    is_lacking: bool = False
    confidence: float = 0.0
    explanation: str = ""
    normative_reference: str = ""
    suggestions: list[str] = field(default_factory=list)
    # --- Traza de decisión (opcional, backward compatible) ---
    reasoning_steps: list[ReasoningStep] = field(default_factory=list)
    criteria: list[DistinctivenessCriterion] = field(default_factory=list)
    model_version: str = ""


@dataclass(frozen=True)
class PowerIssue:
    field: str
    message: str
    severity: str = "WARNING"  # ERROR|WARNING


@dataclass(frozen=True)
class OcrBoundingBox:
    """Coordenadas en porcentaje (0-100) sobre el documento, contrato del frontend."""

    field: str
    label: str
    x: float
    y: float
    width: float
    height: float
    confidence: float


@dataclass(frozen=True)
class PowerFields:
    holder_name: str
    representative_name: str
    power_number: str
    power_date: str | None = None
    valid_until: str | None = None


@dataclass(frozen=True)
class PowerValidationResult:
    document_name: str
    document_url: str
    ocr_text: str
    fields: PowerFields
    issues: list[PowerIssue] = field(default_factory=list)
    bounding_boxes: list[OcrBoundingBox] = field(default_factory=list)
    ocr_confidence: float = 0.0


@dataclass(frozen=True)
class AnalysisBundle:
    """Resultado consolidado del análisis; entrada para draft_dictamen."""

    interferences: InterferenceResult
    niza: NizaValidationResult
    distinctiveness: DistinctivenessResult
    power: PowerValidationResult


@dataclass(frozen=True)
class DraftDictamenResult:
    conclusion: str
    legal_basis: list[str] = field(default_factory=list)
    analysis: str = ""
    recommendation: str = "OBSERVE"  # APPROVE|REJECT|OBSERVE
    confidence: float = 0.0


class AIEngine(ABC):
    """Interfaz abstracta del motor de IA del examen sustantivo.

    Contrato de integración del equipo de ML (docs/REAL_AI_ENGINE.md):
    implementar los 5 métodos y registrar la clase en AI_ENGINE_CLASS.

    `analyze_interferences` y `validate_niza` aceptan un `progress_cb`
    opcional para reportar progreso fino al job (0..100). Si es `None`, el
    motor no emite progreso (comportamiento actual, backward compatible).
    El motor no conoce `job_id`: `tasks.py` cierra sobre él y traduce el
    callback a `update_job(job_id, progress=..., stage=...)`.

    Traza de distintividad: ``evaluate_distinctiveness`` DEBE devolver un
    ``DistinctivenessResult`` con la traza rellena. La forma canónica es
    pasar el resultado por ``apps.ai_engine.distinctiveness_trace.build_trace``
    (determinista y auditable); un motor LLM con salida estructurada puede
    construir la traza él mismo — ``build_trace`` respeta una traza ya
    presente y no la sobreescribe.

    Nota de aprendizaje activo (hallazgo P2.8): cualquier implementación que
    construya el dataset de fine-tuning DEBE leer los pesos de muestreo de
    `settings.AI_FEEDBACK_NEGATIVE_WEIGHT` (feedback CORRECT/REJECT) y
    `settings.AI_FEEDBACK_POSITIVE_WEIGHT` (feedback ACCEPT) — véase
    StubAIEngine.sampling_weight — para que el balance del dataset sea
    configurable y homogéneo entre motores.

    Warmup (fix cold-start): ``warmup()`` es un hook opcional que las
    implementaciones pesadas sobrescriben para pagar el coste de importar
    torch/sentence_transformers y cargar los pesos UNA vez por proceso. La
    base lo define como no-op: ``StubAIEngine`` y mocks no necesitan
    implementarlo. Contrato: idempotente, thread-safe, y no debe lanzar
    excepciones que abortarían el arranque del worker (loguear y degradar).
    """

    def warmup(self) -> None:
        """Precarga eagerly los recursos pesados del motor. Idempotente.

        Implementación por defecto: no-op (motores ligeros no lo necesitan).
        ``RealAIEngine`` lo sobrescribe para cargar torch, sentence_transformers
        y los pesos. Se invoca desde:
          - ``config/celery.py`` (worker_ready): paga el cold start en el boot.
          - ``apps/exams/tasks.py`` (_warmup_engine_safe): red de seguridad.
          - ``scripts/bench_analisis.py`` (--clear-cache): cold start controlado.
        """
        return None

    @abstractmethod
    def analyze_interferences(
        self,
        ctx: SignContext,
        progress_cb: ProgressCallback | None = None,
    ) -> InterferenceResult:
        """Detecta interferencias visuales/fonéticas/semánticas/conceptuales.

        `progress_cb(pct, stage)` se llama periódicamente si no es `None`.
        """

    @abstractmethod
    def validate_niza(
        self,
        ctx: SignContext,
        progress_cb: ProgressCallback | None = None,
    ) -> NizaValidationResult:
        """Valida los productos/servicios contra la Clasificación de Niza.

        `progress_cb(pct, stage)` se llama periódicamente si no es `None`.
        """

    @abstractmethod
    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        # Import diferido: interfaces (contrato) no debe depender en top-level
        # de distinctiveness_trace (implementación). Rompe el ciclo.
        from .distinctiveness_trace import build_trace

        result = self._evaluate_distinctiveness(ctx)  # tu lógica actual, intacta
        return build_trace(ctx, result, model_version="stub-1.0")

    @abstractmethod
    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        """OCR/NLP del poder notarial con bounding boxes y validación de fechas."""

    @abstractmethod
    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        """Genera el borrador de dictamen a partir del bundle de análisis."""
