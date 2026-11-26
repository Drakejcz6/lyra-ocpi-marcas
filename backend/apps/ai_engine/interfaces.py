"""Interfaz abstracta del motor de IA y DTOs desacoplados del ORM.

El resto del sistema SOLO depende de `AIEngine` y de los dataclasses aquí
definidos. El contexto del examen se transfiere como `SignContext`, por lo
que el motor no conoce Django y puede vivir en cualquier proceso/proyecto.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class SignContext:
    """DTO de contexto de una solicitud de marca (built por apps.exams.services)."""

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
    confidence: float
    is_valid: bool
    observation: str = ""


@dataclass(frozen=True)
class NizaValidationResult:
    items: list[NizaItemResult] = field(default_factory=list)
    overall_confidence: float = 0.0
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

    Nota de aprendizaje activo (hallazgo P2.8): cualquier implementación que
    construya el dataset de fine-tuning DEBE leer los pesos de muestreo de
    `settings.AI_FEEDBACK_NEGATIVE_WEIGHT` (feedback CORRECT/REJECT) y
    `settings.AI_FEEDBACK_POSITIVE_WEIGHT` (feedback ACCEPT) — véase
    StubAIEngine.sampling_weight — para que el balance del dataset sea
    configurable y homogéneo entre motores.
    """

    @abstractmethod
    def analyze_interferences(self, ctx: SignContext) -> InterferenceResult:
        """Detecta interferencias visuales/fonéticas/semánticas/conceptuales."""

    @abstractmethod
    def validate_niza(self, ctx: SignContext) -> NizaValidationResult:
        """Valida los productos/servicios contra la Clasificación de Niza."""

    @abstractmethod
    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        """Evalúa distintividad, descriptividad y genéricidad del signo."""

    @abstractmethod
    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        """OCR/NLP del poder notarial con bounding boxes y validación de fechas."""

    @abstractmethod
    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        """Genera el borrador de dictamen a partir del bundle de análisis."""
