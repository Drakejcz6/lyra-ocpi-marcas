"""Integración end-to-end de run_analysis con Niza REAL (sin mocks).

Este test reemplaza al ``patched_infra`` de ``test_run_analysis_integration.py``
en lo que respecta a Niza: aquí SÍ se persiste ``NizaValidation`` real en la
base de datos, validando el flujo completo desde el motor hasta la BD.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from apps.ai_engine.interfaces import (
    DistinctivenessResult,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    PowerFields,
    PowerValidationResult,
)
from apps.distinctiveness.models import DistinctivenessResult as DistinctivenessModel
from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatus
from apps.niza.models import NizaValidation


class FakeAIEngine:
    """Motor falso: Niza devuelve un ítem válido y uno inválido."""

    model_version = "fake-niza-v1.0.0"

    def warmup(self) -> None:
        return None

    def analyze_interferences(self, ctx, progress_cb=None):
        return InterferenceResult(items=[])

    def validate_niza(self, ctx, progress_cb=None):
        return NizaValidationResult(
            items=[
                NizaItemResult(
                    term="zapatos",
                    current_class=25,
                    suggested_class=25,
                    confidence=1.0,
                    is_valid=True,
                    observation="OK",
                ),
                NizaItemResult(
                    term="software",
                    current_class=25,
                    suggested_class=9,
                    confidence=1.0,
                    is_valid=False,
                    observation="Reclasificar a 9",
                ),
            ],
            overall_confidence=1.0,
            summary="Validados 2 productos; 1 requieren revisión.",
        )

    def evaluate_distinctiveness(self, ctx) -> DistinctivenessResult:
        return DistinctivenessResult(
            level="LOW",
            is_generic=False,
            is_descriptive=True,
            is_lacking=True,
            confidence=0.85,
            explanation="x",
            normative_reference="Art. 16.1(c) Decreto-Ley 103/2025",
            suggestions=[],
        )

    def ocr_power(self, ctx) -> PowerValidationResult:
        return PowerValidationResult(
            document_name="",
            document_url="",
            ocr_text="",
            fields=PowerFields(holder_name="", representative_name="", power_number=""),
            issues=[],
            bounding_boxes=[],
            ocr_confidence=1.0,
        )

    def draft_dictamen(self, ctx, bundle):
        raise NotImplementedError


@pytest.fixture
def exam(db):
    applicant = Applicant.objects.create(name="Niza Real Corp", country="CU")
    e = Exam.objects.create(
        file_number="EXP-NIZA-REAL-001",
        trademark_name="Zapatos Deportivos",
        sign_type="WORD",
        sign_description="Calzado para correr",
        niza_class=25,
        applicant=applicant,
        filed_at="2026-01-01",
        status=ExamStatus.QUEUED,
    )
    ExamProduct.objects.create(exam=e, term="zapatos", niza_class=25)
    ExamProduct.objects.create(exam=e, term="software", niza_class=25)  # mal clasificado
    return e


@pytest.fixture
def patched_infra_with_real_niza(monkeypatch):
    """Mockea TODA la infraestructura externa EXCEPTO Niza."""
    # Motor falso
    monkeypatch.setattr("apps.exams.tasks.get_ai_engine", lambda: FakeAIEngine())

    # Lock Redis
    monkeypatch.setattr("apps.exams.tasks.acquire_lock", lambda *a, **kw: "test-token")
    monkeypatch.setattr("apps.exams.tasks.release_lock", lambda *a, **kw: None)
    monkeypatch.setattr("apps.exams.tasks.update_job", lambda *a, **kw: None)
    monkeypatch.setattr("apps.exams.tasks.record_audit_event", lambda **kw: None)

    # Cache dashboard
    monkeypatch.setattr("apps.dashboard.services.invalidate_dashboard_cache", lambda *a, **kw: None)

    # Interferencias mockeadas
    monkeypatch.setattr(
        "apps.exams.tasks.save_interferences",
        lambda exam, result, **kw: MagicMock(),
    )

    # Poder mockeado
    fake_power = MagicMock()
    fake_power.issues = []
    fake_power.ocr_confidence = 1.0
    monkeypatch.setattr(
        "apps.exams.tasks.run_power_validation", lambda exam, engine, ctx: fake_power
    )

    # Catálogos: glossary REAL desde BD, refs vacías
    monkeypatch.setattr("apps.exams.tasks._load_reference_trademarks_cached", lambda: ())
    # NO tocamos _load_glossary_cached: queremos que lea de la BD real


@pytest.mark.django_db
def test_run_analysis_with_real_niza(
    exam, nice_edition_current, nice_terms, patched_infra_with_real_niza
):
    """La task completa persiste NizaValidation real, DistinctivenessResult y cierra el examen."""
    from apps.exams.tasks import run_analysis

    result = run_analysis.apply(args=[str(exam.pk), "test-job-id", "test-lock-token"])
    assert result.successful(), f"run_analysis falló: {result.result!r}"

    # --- 1. NizaValidation REAL persistida ---
    runs = NizaValidation.objects.filter(exam=exam)
    assert runs.count() == 1
    run = runs.first()
    assert run.run_number == 1
    assert run.overall_confidence == pytest.approx(1.0)

    # --- 2. DistinctivenessResult persistida ---
    dist = DistinctivenessModel.objects.get(exam=exam)
    assert dist.level == "LOW"
    assert dist.is_descriptive is True

    # --- 3. Examen cerrado ---
    exam.refresh_from_db()
    assert exam.status == ExamStatus.AI_COMPLETED
    assert exam.ai_confidence is not None
    assert 0.0 <= exam.ai_confidence <= 1.0
