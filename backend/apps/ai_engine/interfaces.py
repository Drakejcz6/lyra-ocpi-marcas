"""Interfaz abstracta del motor de IA y DTOs desacoplados del ORM.

El resto del sistema SOLO depende de `AIEngine` y de los dataclasses aquí
definidos. El contexto del examen se transfiere como `SignContext`, por lo
que el motor no conoce Django y puede vivir en cualquier proceso/proyecto.

Nota de hashabilidad: todos los dataclasses son ``frozen=True``, lo que
implica que ``__hash__`` se genera automáticamente. ``__hash__`` fallará en
runtime si algún campo es una ``list`` (p. ej. ``InterferenceItem.similarity_types``
o ``DraftDictamenResult.legal_basis``). En la práctica estas instancias NO se
hashean (se pasan por argumento entre procesos o se serializan); si en algún
momento se hace ``set(items)`` o se usan como clave de dict, ese hash fallará.
Si eso ocurre, migrar los ``list`` a ``tuple`` es la solución.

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

    # Catálogos pre-cargados (evitan que el motor consulte BD, que no conoce).
    reference_trademarks: tuple[Any, ...] = ()
    glossary: tuple[Any, ...] = ()


@dataclass(frozen=True)
class InterferenceItem:
    """Candidato de interferencia detectado por el motor."""

    trademark_name: str
    holder: str
    niza_class: int
    similarity_types: list[str] = field(default_factory=list)  # VISUAL|PHONETIC|SEMANTIC|CONCEPTUAL
    score: float = 0.0  # 0-100
    explanation: str = ""
    source: str = "NATIONAL"  # NATIONAL|INTERNATIONAL
    registration_number: str | None = None
    visual_similarity_url: str | None = None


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
class DistinctivenessResult:
    """Evaluación de distintividad (regla de negocio: IA solo recomienda)."""

    level: str = "MEDIUM"  # HIGH|MEDIUM|LOW|NONE
    is_generic: bool = False
    is_descriptive: bool = False
    is_lacking: bool = False
    confidence: float = 0.0
    explanation: str = ""
    normative_reference: str = ""
    suggestions: list[str] = field(default_factory=list)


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
        """Evalúa distintividad, descriptividad y genéricidad del signo."""

    @abstractmethod
    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        """OCR/NLP del poder notarial con bounding boxes y validación de fechas."""

    @abstractmethod
    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        """Genera el borrador de dictamen a partir del bundle de análisis."""
