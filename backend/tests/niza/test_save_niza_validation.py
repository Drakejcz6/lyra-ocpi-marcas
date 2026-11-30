"""Tests del servicio save_niza_validation (persistencia, run incremental)."""

from __future__ import annotations
from datetime import date

import pytest

from apps.ai_engine.interfaces import NizaItemResult, NizaValidationResult
from apps.exams.models import Applicant, Exam, ExamProduct
from apps.niza.models import NiceEdition, NizaValidation
from apps.niza.services import save_niza_validation


@pytest.fixture
def exam(db):
    applicant = Applicant.objects.create(name="Niza Corp", country="CU")
    exam = Exam.objects.create(
        file_number="EXP-NIZA-SVC-001",
        trademark_name="Test",
        sign_type="WORD",
        niza_class=25,
        applicant=applicant,
        filed_at="2026-01-01",
    )
    ExamProduct.objects.create(exam=exam, term="zapatos", niza_class=25)
    return exam


@pytest.fixture
def result_ok() -> NizaValidationResult:
    return NizaValidationResult(
        items=[
            NizaItemResult(
                term="zapatos",
                current_class=25,
                suggested_class=25,
                confidence=1.0,
                is_valid=True,
                observation="Término idéntico en la clase declarada.",
            ),
        ],
        overall_confidence=1.0,
        summary="Validados 1 productos; 0 requieren revisión.",
    )


# =============================================================================
# Persistencia
# =============================================================================


@pytest.mark.django_db
class TestSaveNizaValidation:
    def test_first_run_creates_run_1(self, exam, nice_edition_current, result_ok):
        run = save_niza_validation(exam, result_ok)

        assert isinstance(run, NizaValidation)
        assert run.exam == exam
        assert run.run_number == 1
        assert run.overall_confidence == pytest.approx(1.0)
        # Debe existir solo una corrida para este examen
        assert NizaValidation.objects.filter(exam=exam).count() == 1

    def test_second_run_increments_run_number(self, exam, nice_edition_current, result_ok):
        run1 = save_niza_validation(exam, result_ok)
        run2 = save_niza_validation(exam, result_ok)

        assert run1.run_number == 1
        assert run2.run_number == 2
        # Ambas persisten: el dictamen es auditable
        assert NizaValidation.objects.filter(exam=exam).count() == 2

    def test_uses_provided_edition(self, exam, nice_edition_old, result_ok):
        """Si se pasa edición explícita, no busca la vigente."""
        run = save_niza_validation(exam, result_ok, edition=nice_edition_old)
        assert run.edition_id == nice_edition_old.pk

    def test_raises_without_current_edition(self, exam, db, result_ok):
        """Sin NiceEdition.is_current y sin edition explícita → RuntimeError."""
        # Solo una edición NO vigente. NiceClass no es necesario aquí porque
        # el servicio aborta antes de leer el catálogo.
        NiceEdition.objects.create(
            year=2021,
            is_current=False,
            effective_from=date(2021, 1, 1),
        )
        with pytest.raises(RuntimeError, match="No hay edición de Niza vigente"):
            save_niza_validation(exam, result_ok)


# =============================================================================
# Normalización de confidence (0-1 vs 0-100)
# =============================================================================


@pytest.mark.django_db
class TestConfidenceNormalization:
    def test_confidence_already_in_0_1(self, exam, nice_edition_current):
        result = NizaValidationResult(items=[], overall_confidence=0.42, summary="x")
        run = save_niza_validation(exam, result)
        assert run.overall_confidence == pytest.approx(0.42)

    def test_confidence_in_0_100_is_normalized(self, exam, nice_edition_current):
        result = NizaValidationResult(items=[], overall_confidence=42.0, summary="x")
        run = save_niza_validation(exam, result)
        assert run.overall_confidence == pytest.approx(0.42)


# =============================================================================
# Item-level persistence
# =============================================================================


@pytest.mark.django_db
class TestItemPersistence:
    def test_items_are_persisted(self, exam, nice_edition_current):
        result = NizaValidationResult(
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
                    observation="Reclasificar",
                ),
            ],
            overall_confidence=1.0,
            summary="Validados 2 productos; 1 requieren revisión.",
        )
        run = save_niza_validation(exam, result)

        # El nombre del related manager depende del modelo.
        # Ajústalo si tu NizaValidation usa otro related_name.
        related_name = None
        for candidate in ("items", "niza_items", "validation_items"):
            if hasattr(run, candidate):
                related_name = candidate
                break
        assert related_name is not None, (
            "NizaValidation no expone un related_name conocido para sus ítems. "
            "Ajusta este test con el nombre real."
        )
        items = list(getattr(run, related_name).all())
        assert len(items) == 2
        assert {i.term for i in items} == {"zapatos", "software"}
