from datetime import date

import pytest

from apps.niza.models import (
    NiceEdition,
    NizaValidation,
    NizaValidationItem,
    NizaValidationStatus,
)


@pytest.fixture
def edition(db):
    return NiceEdition.objects.create(year=2025, effective_from=date(2025, 1, 1), is_current=True)


@pytest.mark.django_db
class TestNizaValidationItem:
    def test_effective_class_prefers_human(self, exam, edition):
        v = NizaValidation.objects.create(
            exam=exam,
            edition=edition,
            run_number=1,
            overall_confidence=0.9,
            summary="ok",
        )
        item = NizaValidationItem.objects.create(
            validation=v,
            term="software",
            suggested_class=9,
            human_suggested_class=42,
            confidence=0.8,
            is_valid=False,
        )
        assert item.effective_class == 42
        assert item.has_human_override is True

    def test_effective_class_falls_back_to_ai(self, exam, edition):
        v = NizaValidation.objects.create(
            exam=exam,
            edition=edition,
            run_number=1,
            overall_confidence=0.9,
            summary="ok",
        )
        item = NizaValidationItem.objects.create(
            validation=v,
            term="software",
            suggested_class=9,
            confidence=0.8,
            is_valid=True,
        )
        assert item.effective_class == 9
        assert item.has_human_override is False

    def test_confidence_out_of_range_rejected(self, exam, edition):
        from django.core.exceptions import ValidationError

        v = NizaValidation.objects.create(
            exam=exam,
            edition=edition,
            run_number=1,
            overall_confidence=0.9,
            summary="",
        )
        item = NizaValidationItem(
            validation=v,
            term="x",
            suggested_class=9,
            confidence=1.5,
        )
        with pytest.raises(ValidationError):
            item.full_clean()


@pytest.mark.django_db
class TestNizaValidationVersioning:
    def test_run_number_unique_per_exam(self, exam, edition):
        from django.db import IntegrityError

        NizaValidation.objects.create(exam=exam, edition=edition, run_number=1)
        with pytest.raises(IntegrityError):
            NizaValidation.objects.create(exam=exam, edition=edition, run_number=1)

    def test_status_default_is_pending(self, exam, edition):
        v = NizaValidation.objects.create(exam=exam, edition=edition, run_number=1)
        assert v.status == NizaValidationStatus.PENDING


@pytest.mark.django_db
class TestSaveNizaValidationService:
    def test_creates_new_run_and_items(self, exam, edition):
        from types import SimpleNamespace
        from apps.niza.services import save_niza_validation

        result = SimpleNamespace(
            overall_confidence=0.87,
            summary="ok",
            items=[
                SimpleNamespace(
                    term="software",
                    current_class=9,
                    suggested_class=42,
                    confidence=0.92,
                    is_valid=True,
                    observation="",
                ),
            ],
        )
        v1 = save_niza_validation(exam, result, edition=edition, model_name="glm-5.4")
        assert v1.run_number == 1
        assert v1.items.count() == 1
        assert v1.status == NizaValidationStatus.AI_COMPLETED

        v2 = save_niza_validation(exam, result, edition=edition)
        assert v2.run_number == 2
        assert v2.items.count() == 1
        assert NizaValidation.objects.filter(exam=exam).count() == 2

    def test_normalizes_100_scale(self, exam, edition):
        from types import SimpleNamespace
        from apps.niza.services import save_niza_validation

        result = SimpleNamespace(overall_confidence=87, summary="", items=[])
        v = save_niza_validation(exam, result, edition=edition)
        assert v.overall_confidence == pytest.approx(0.87)
