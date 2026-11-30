"""Integración end-to-end de run_analysis con un motor falso.

No carga modelos reales: monkeypatchea get_ai_engine por un FakeAIEngine y
mockea infraestructura externa (lock Redis, tracker de jobs, audit, cache).
Ejercita la lógica real de: save_interferences, save_niza_validation,
save_distinctiveness, transición de estado, cálculo de ai_confidence.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from apps.ai_engine.interfaces import (
    DistinctivenessResult,
    InterferenceResult,
    NizaValidationResult,
    PowerFields,
    PowerValidationResult,
)
from apps.distinctiveness.models import DistinctivenessResult as DistinctivenessModel
from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatus


# =============================================================================
# Fake engine
# =============================================================================


class FakeAIEngine:
    """Motor falso que devuelve DTOs válidos sin cargar pesos reales."""

    model_version = "fake-v1.0.0"

    def warmup(self) -> None:
        return None

    def analyze_interferences(self, ctx, progress_cb=None):
        if progress_cb:
            progress_cb(15, "Interferencias")
            progress_cb(45, "Interferencias OK")
        return InterferenceResult(items=[])

    def validate_niza(self, ctx, progress_cb=None):
        if progress_cb:
            progress_cb(45, "Niza")
            progress_cb(65, "Niza OK")
        return NizaValidationResult(items=[], overall_confidence=0.0, summary="Sin productos")

    def evaluate_distinctiveness(self, ctx) -> DistinctivenessResult:
        return DistinctivenessResult(
            level="LOW",
            is_generic=False,
            is_descriptive=True,
            is_lacking=True,
            confidence=0.85,
            explanation="'Zapatos Deportivos' describe características del producto.",
            normative_reference="Art. 16.1(c) Decreto-Ley 103/2025 (signos descriptivos).",
            suggestions=["Añadir fantasía", "Evaluar Art. 16.2 (uso adquirido)"],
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

    def draft_dictamen(self, ctx, bundle):  # no usado por run_analysis
        raise NotImplementedError


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def exam(db):
    applicant = Applicant.objects.create(name="Integration Corp", country="CU")
    e = Exam.objects.create(
        file_number="EXP-INT-001",
        trademark_name="Zapatos Deportivos",
        sign_type="WORD",
        sign_description="Calzado para correr",
        niza_class=25,
        applicant=applicant,
        filed_at="2026-01-01",
        status=ExamStatus.QUEUED,
    )
    ExamProduct.objects.create(exam=e, term="Zapatos deportivos", niza_class=25)
    return e


@pytest.fixture
def patched_infra(monkeypatch):
    """Silencia toda la infraestructura externa (Redis, audit, cache, Niza).

    El objeto de este test es verificar que ``run_analysis`` persiste la
    distintividad y cierra el examen. Niza, interferencias, OCR, audit y
    cache son DEPENDENCIAS que se mockean para que el test sea determinista
    y no dependa de datos semilla (p. ej. ``NiceEdition.is_current=True``).

    El test de integración REAL de Niza (con ``NiceEdition`` creada en fixture)
    debe ser otro test, no este.
    """
    # 1) Motor falso
    monkeypatch.setattr("apps.exams.tasks.get_ai_engine", lambda: FakeAIEngine())

    # 2) Lock Redis
    monkeypatch.setattr("apps.exams.tasks.acquire_lock", lambda *a, **kw: "test-token")
    monkeypatch.setattr("apps.exams.tasks.release_lock", lambda *a, **kw: None)

    # 3) Job tracker (Redis)
    monkeypatch.setattr("apps.exams.tasks.update_job", lambda *a, **kw: None)

    # 4) Audit
    monkeypatch.setattr("apps.exams.tasks.record_audit_event", lambda **kw: None)

    # 5) Cache dashboard (import local dentro de la task)
    monkeypatch.setattr("apps.dashboard.services.invalidate_dashboard_cache", lambda *a, **kw: None)

    # 6) Interferencias: mockear la persistencia para no tocar apps.interference
    fake_interferences = MagicMock()
    monkeypatch.setattr(
        "apps.exams.tasks.save_interferences",
        lambda exam, result, **kw: fake_interferences,
    )

    # 7) Niza: mockear la persistencia para NO requerir NiceEdition en BD.
    #    El fake debe exponer ``overall_confidence`` (float) porque la task lo lee.
    fake_niza = MagicMock()
    fake_niza.overall_confidence = 0.0
    monkeypatch.setattr(
        "apps.exams.tasks.save_niza_validation",
        lambda *args, **kwargs: fake_niza,
    )

    # 8) Poder: mockear la validación para no depender de apps.documents
    fake_power = MagicMock()
    fake_power.issues = []  # iterable vacío → _compute_power_score = 1.0
    fake_power.ocr_confidence = 1.0
    monkeypatch.setattr(
        "apps.exams.tasks.run_power_validation", lambda exam, engine, ctx: fake_power
    )

    # 9) Catálogos cacheados (evita tocar disco/DB en load)
    monkeypatch.setattr("apps.exams.tasks._load_glossary_cached", lambda: ())
    monkeypatch.setattr("apps.exams.tasks._load_reference_trademarks_cached", lambda: ())


# =============================================================================
# Test end-to-end
# =============================================================================


@pytest.mark.django_db
def test_run_analysis_persists_distinctiveness(exam, patched_infra):
    """La tarea completa debe persistir DistinctivenessResult y cerrar el examen."""
    from apps.exams.tasks import run_analysis

    # .apply() ejecuta en modo síncrono con bind correcto de self.
    result = run_analysis.apply(args=[str(exam.pk), "test-job-id", "test-lock-token"])
    assert result.successful(), f"run_analysis falló: {result.result!r}"

    # --- 1. Persistencia de la distintividad ---
    dist = DistinctivenessModel.objects.get(exam=exam)
    assert dist.level == "LOW"
    assert dist.is_descriptive is True
    assert dist.is_generic is False
    assert dist.is_lacking is True
    assert dist.confidence == pytest.approx(0.85)
    assert "Decreto-Ley 103/2025" in dist.normative_reference
    assert "203/2000" not in dist.normative_reference
    assert dist.suggestions  # no vacío

    # --- 2. Cierre del examen ---
    exam.refresh_from_db()
    assert exam.status == ExamStatus.AI_COMPLETED
    assert exam.last_analysis_at is not None
    assert exam.ai_confidence is not None
    assert 0.0 <= exam.ai_confidence <= 1.0
    # Con distintivo LOW (is_lacking=True), requiere revisión humana
    assert exam.requires_human_review is True

    # --- 3. Historial de estados ---
    events = list(exam.status_events.order_by("timestamp"))
    assert any(ev.status == ExamStatus.AI_COMPLETED for ev in events)
