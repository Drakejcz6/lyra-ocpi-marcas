"""Pruebas del StubAIEngine: determinismo, reglas de poder y dictamen coherente."""

from datetime import date

import pytest

from apps.ai_engine.interfaces import (
    AnalysisBundle,
    DistinctivenessResult,
    InterferenceItem,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    OcrBoundingBox,
    PowerFields,
    PowerIssue,
    PowerValidationResult,
    SignContext,
)
from apps.ai_engine.registry import get_ai_engine
from apps.ai_engine.stub import StubAIEngine

pytestmark = pytest.mark.django_db


def _ctx(
    name: str = "SOL NUEVA", klass: int = 25, power_date: date | None = date(2024, 6, 1)
) -> SignContext:
    """Contexto de prueba determinista."""
    return SignContext(
        exam_id="e",
        file_number="OS-2025-0099",
        trademark_name=name,
        sign_type="WORD",
        sign_description="",
        niza_class=klass,
        products=(("Calzado deportivo", klass),),
        applicant_name="Solicitante S.A.",
        applicant_country="CU",
        filed_at=date(2025, 11, 1),
        has_representative=power_date is not None,
        representative_name="Apoderado",
        power_number="P-0001",
        power_date=power_date,
    )


def test_determinismo_total() -> None:
    """Misma llamada == mismo resultado (semilla derivada del nombre del signo)."""
    engine = StubAIEngine()
    ctx = _ctx("MARCA DETERMINISTA")
    r1 = engine.analyze_interferences(ctx)
    r2 = engine.analyze_interferences(ctx)
    assert r1 == r2
    assert engine.validate_niza(ctx) == engine.validate_niza(ctx)
    assert engine.evaluate_distinctiveness(ctx) == engine.evaluate_distinctiveness(ctx)
    assert engine.ocr_power(ctx) == engine.ocr_power(ctx)


def test_engine_registrado_implementa_interfaz() -> None:
    """get_ai_engine() instancia la clase de settings y cumple la interfaz."""
    engine = get_ai_engine()
    assert isinstance(engine, StubAIEngine)


def test_poder_posterior_a_presentacion_es_error() -> None:
    """Regla de negocio 5: power_date >= filed_at => issue severity ERROR."""
    engine = StubAIEngine()
    result = engine.ocr_power(_ctx(power_date=date(2025, 12, 1)))
    severities = [issue.severity for issue in result.issues]
    assert "ERROR" in severities
    mensaje = next(issue.message for issue in result.issues if issue.severity == "ERROR")
    assert "posterior" in mensaje.lower()


def test_poder_sin_documento_warning() -> None:
    """Sin representante -> issue WARNING (no bloquea accept)."""
    engine = StubAIEngine()
    result = engine.ocr_power(_ctx(power_date=None))
    assert result.issues and all(issue.severity == "WARNING" for issue in result.issues)


def test_poder_valido_sin_errores() -> None:
    """Poder anterior a la presentación y con fecha -> sin ERROR."""
    engine = StubAIEngine()
    result = engine.ocr_power(_ctx())
    assert all(issue.severity != "ERROR" for issue in result.issues)
    assert result.fields.power_date == "2024-06-01"
    assert result.bounding_boxes
    assert all(0 <= box.x <= 100 for box in result.bounding_boxes)


def test_interferencias_ordenadas_y_tipos() -> None:
    engine = StubAIEngine()
    result = engine.analyze_interferences(_ctx("CAFÉ CUBANO", klass=30))
    scores = [item.score for item in result.items]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= item.score <= 100 for item in result.items)
    assert all(
        set(item.similarity_types) <= {"VISUAL", "PHONETIC", "SEMANTIC", "CONCEPTUAL"}
        for item in result.items
    )


def test_niza_validacion_items() -> None:
    engine = StubAIEngine()
    result = engine.validate_niza(_ctx())
    assert result.items
    assert result.overall_confidence > 0
    assert result.summary
    for item in result.items:
        assert item.is_valid == (item.suggested_class == item.current_class)


def test_distintividad_generica() -> None:
    """Un término genérico del rubro => carente de distintividad (NONE)."""
    engine = StubAIEngine()
    result = engine.evaluate_distinctiveness(_ctx("ZAPATO MÁGICO", klass=25))
    assert result.is_generic is True
    assert result.level == "NONE"
    assert result.is_lacking is True
    assert result.suggestions


def test_draft_dictamen_reject_con_interferencia_alta() -> None:
    """Interferencia >=80 => REJECT con fundamentación legal."""
    engine = StubAIEngine()
    bundle = AnalysisBundle(
        interferences=InterferenceResult(
            items=[InterferenceItem(trademark_name="IGUAL", holder="X", niza_class=25, score=88.0)]
        ),
        niza=NizaValidationResult(
            items=[NizaItemResult("P", 25, 25, 95.0, True)], overall_confidence=95.0
        ),
        distinctiveness=DistinctivenessResult(level="HIGH", confidence=92.0),
        power=PowerValidationResult(
            document_name="p.pdf",
            document_url="",
            ocr_text="",
            fields=PowerFields("S.A.", "Apoderado", "P-1"),
        ),
    )
    result = engine.draft_dictamen(_ctx(), bundle)
    assert result.recommendation == "REJECT"
    assert result.conclusion and result.analysis
    assert any("Artículo 9" in base for base in result.legal_basis)


def test_draft_dictamen_observe_con_poder_error() -> None:
    """Poder con issue ERROR => OBSERVE (nunca APPROVE con poder inválido)."""
    engine = StubAIEngine()
    bundle = AnalysisBundle(
        interferences=InterferenceResult(items=[]),
        niza=NizaValidationResult(
            items=[NizaItemResult("P", 25, 25, 95.0, True)], overall_confidence=95.0
        ),
        distinctiveness=DistinctivenessResult(level="HIGH", confidence=92.0),
        power=PowerValidationResult(
            document_name="p.pdf",
            document_url="",
            ocr_text="",
            fields=PowerFields("S.A.", "Apoderado", "P-1"),
            issues=[PowerIssue(field="powerDate", message="Fecha posterior", severity="ERROR")],
        ),
    )
    result = engine.draft_dictamen(_ctx(), bundle)
    assert result.recommendation == "OBSERVE"
    assert any("apoderados" in base.lower() for base in result.legal_basis)


def test_draft_dictamen_approve_todo_ok() -> None:
    """Sin interferencias fuertes, Niza y distintividad OK y poder válido => APPROVE."""
    engine = StubAIEngine()
    bundle = AnalysisBundle(
        interferences=InterferenceResult(
            items=[InterferenceItem(trademark_name="LEJOS", holder="X", niza_class=45, score=42.0)]
        ),
        niza=NizaValidationResult(
            items=[NizaItemResult("P", 25, 25, 96.0, True)], overall_confidence=96.0
        ),
        distinctiveness=DistinctivenessResult(level="HIGH", confidence=93.0),
        power=PowerValidationResult(
            document_name="p.pdf",
            document_url="",
            ocr_text="",
            fields=PowerFields("S.A.", "Apoderado", "P-1"),
            bounding_boxes=[OcrBoundingBox("powerDate", "Fecha", 60, 28, 20, 5, 0.97)],
        ),
    )
    result = engine.draft_dictamen(_ctx(), bundle)
    assert result.recommendation == "APPROVE"
    assert 0 <= result.confidence <= 100


def test_sampling_weight_feedback_negativo_pesa_3x() -> None:
    """Regla 8 con los defaults de settings: correct/reject pesan 3x vs accept."""
    from django.conf import settings

    assert StubAIEngine.sampling_weight("accept") == settings.AI_FEEDBACK_POSITIVE_WEIGHT
    assert StubAIEngine.sampling_weight("correct") == settings.AI_FEEDBACK_NEGATIVE_WEIGHT
    assert StubAIEngine.sampling_weight("reject") == settings.AI_FEEDBACK_NEGATIVE_WEIGHT
    assert StubAIEngine.sampling_weight("otro") == settings.AI_FEEDBACK_POSITIVE_WEIGHT
    # Con los valores por defecto del proyecto: negativo 3x sobre positivo 1x.
    assert settings.AI_FEEDBACK_NEGATIVE_WEIGHT / settings.AI_FEEDBACK_POSITIVE_WEIGHT == 3.0


def test_sampling_weight_from_settings() -> None:
    """Hallazgo P2.8: los pesos se leen de settings, NO están hardcodeados.

    Con override de entorno (AI_FEEDBACK_NEGATIVE_WEIGHT /
    AI_FEEDBACK_POSITIVE_WEIGHT) el balance del dataset cambia sin tocar
    código; los tipos desconocidos se tratan como feedback positivo.
    """
    from django.test import override_settings

    with override_settings(AI_FEEDBACK_NEGATIVE_WEIGHT=5.0, AI_FEEDBACK_POSITIVE_WEIGHT=0.5):
        assert StubAIEngine.sampling_weight("correct") == 5.0
        assert StubAIEngine.sampling_weight("reject") == 5.0
        assert StubAIEngine.sampling_weight("accept") == 0.5
        assert StubAIEngine.sampling_weight("otro") == 0.5

    # Fuera del override vuelven los defaults (lectura en cada llamada).
    assert StubAIEngine.sampling_weight("correct") == 3.0
    assert StubAIEngine.sampling_weight("accept") == 1.0
