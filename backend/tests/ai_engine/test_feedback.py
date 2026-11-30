"""Tests del modelo y servicio de feedback (ciclo de aprendizaje activo)."""

from __future__ import annotations

import pytest

from apps.distinctiveness.models import (
    DistinctivenessFeedback,
    DistinctivenessFeedbackType,
    DistinctivenessLevel,
    DistinctivenessResult,
)
from apps.distinctiveness.services import record_feedback
from apps.exams.models import Applicant, Exam, ExamProduct


@pytest.fixture
def exam_with_result(db):
    """Examen con DistinctivenessResult persistido."""
    applicant = Applicant.objects.create(name="Test Corp", country="CU")
    exam = Exam.objects.create(
        file_number="EXP-FB-001",
        trademark_name="Zapatos Deportivos",
        sign_type="WORD",
        sign_description="Calzado para correr",
        niza_class=25,
        applicant=applicant,
        filed_at="2026-01-01",
    )
    ExamProduct.objects.create(exam=exam, term="Zapatos deportivos", niza_class=25)
    DistinctivenessResult.objects.create(
        exam=exam,
        level=DistinctivenessLevel.LOW,
        is_generic=False,
        is_descriptive=True,
        is_lacking=True,
        confidence=0.85,
        explanation="Descriptivo",
        normative_reference="Art. 16.1(c) Decreto-Ley 103/2025",
        suggestions=["Añadir fantasía"],
    )
    return exam


@pytest.mark.django_db
class TestRecordFeedback:
    def test_accept_snapshots_prediction(self, exam_with_result):
        fb = record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.ACCEPT,
            corrected_level=DistinctivenessLevel.LOW,
            corrected_is_generic=False,
            corrected_is_descriptive=True,
            model_version="v1.4.2",
        )
        assert fb.predicted_level == DistinctivenessLevel.LOW
        assert fb.corrected_level == DistinctivenessLevel.LOW
        assert fb.model_version == "v1.4.2"
        assert fb.sampling_weight() == pytest.approx(1.0)  # ACCEPT → positivo

    def test_correct_changes_ground_truth(self, exam_with_result):
        fb = record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.MEDIUM,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )
        assert fb.predicted_level == DistinctivenessLevel.LOW
        assert fb.corrected_level == DistinctivenessLevel.MEDIUM
        assert fb.sampling_weight() == pytest.approx(3.0)  # CORRECT → negativo

    def test_reject_has_negative_weight(self, exam_with_result):
        fb = record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.REJECT,
            corrected_level=DistinctivenessLevel.NONE,
            corrected_is_generic=True,
            corrected_is_descriptive=False,
        )
        assert fb.sampling_weight() == pytest.approx(3.0)

    def test_accept_with_mismatch_raises(self, exam_with_result):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            record_feedback(
                exam=exam_with_result,
                examiner=None,
                feedback_type=DistinctivenessFeedbackType.ACCEPT,
                corrected_level=DistinctivenessLevel.MEDIUM,  # ≠ LOW
                corrected_is_generic=False,
                corrected_is_descriptive=True,
            )

    def test_exam_without_result_raises(self, db):
        applicant = Applicant.objects.create(name="Sin Resultado", country="CU")
        exam = Exam.objects.create(
            file_number="EXP-FB-002",
            trademark_name="X",
            sign_type="WORD",
            niza_class=25,
            applicant=applicant,
            filed_at="2026-01-01",
        )
        with pytest.raises(ValueError, match="no tiene evaluación"):
            record_feedback(
                exam=exam,
                examiner=None,
                feedback_type=DistinctivenessFeedbackType.CORRECT,
                corrected_level=DistinctivenessLevel.HIGH,
                corrected_is_generic=False,
                corrected_is_descriptive=False,
            )


@pytest.mark.django_db
class TestLatestFor:
    def test_returns_most_recent(self, exam_with_result):
        record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.MEDIUM,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )
        latest = record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.HIGH,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )
        assert DistinctivenessFeedback.latest_for(exam_with_result).pk == latest.pk

    def test_returns_none_when_no_feedback(self, exam_with_result):
        assert DistinctivenessFeedback.latest_for(exam_with_result) is None
