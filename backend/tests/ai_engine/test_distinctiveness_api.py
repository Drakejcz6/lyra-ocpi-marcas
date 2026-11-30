"""Test del endpoint GET /api/v1/exams/{id}/distinctiveness."""

from __future__ import annotations

import pytest
from django.urls import NoReverseMatch, reverse
from rest_framework.test import APIClient

from apps.accounts.tests.factories import UserFactory
from apps.distinctiveness.models import DistinctivenessLevel, DistinctivenessResult
from apps.exams.models import Applicant, Exam, ExamProduct


def _distinctiveness_url(exam_id) -> str:
    """Resuelve la URL, con fallback robusto si el namespace no existe."""
    for name in ("exam-distinctiveness", "distinctiveness:exam-distinctiveness"):
        try:
            return reverse(name, kwargs={"exam_id": exam_id})
        except NoReverseMatch:
            continue
    return f"/api/v1/exams/{exam_id}/distinctiveness"


@pytest.fixture
def examiner_user(db):
    """Usuario con rol EXAMINER. Ajusta el campo si tu modelo usa otro nombre."""
    user = UserFactory()
    # Si el modelo usa un campo de rol explícito, ajústalo aquí:
    # user.role = "EXAMINER"; user.save()
    # Si usa grupos, asígnalo con Group.objects.add().
    return user


@pytest.fixture
def exam_with_distinctiveness(db):
    applicant = Applicant.objects.create(name="API Corp", country="CU")
    exam = Exam.objects.create(
        file_number="EXP-API-001",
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
        explanation="'Zapatos Deportivos' describe características.",
        normative_reference="Art. 16.1(c) Decreto-Ley 103/2025 (signos descriptivos).",
        suggestions=["Añadir fantasía", "Evaluar Art. 16.2 (uso adquirido)"],
    )
    return exam


@pytest.mark.django_db
class TestDistinctivenessEndpoint:
    def test_returns_200_with_camel_case_payload(self, examiner_user, exam_with_distinctiveness):
        client = APIClient()
        client.force_authenticate(user=examiner_user)
        url = _distinctiveness_url(exam_with_distinctiveness.pk)
        response = client.get(url)

        assert response.status_code == 200, response.content
        data = response.json()

        # Contrato camelCase (source=... en el serializer)
        assert data["level"] == "LOW"
        assert data["isGeneric"] is False
        assert data["isDescriptive"] is True
        assert data["isLackingDistinctiveness"] is True
        assert data["confidence"] == pytest.approx(0.85)
        assert "normativeReference" in data
        assert "Decreto-Ley 103/2025" in data["normativeReference"]
        assert isinstance(data["suggestions"], list)
        assert len(data["suggestions"]) >= 1

    def test_404_when_no_analysis_yet(self, examiner_user, db):
        applicant = Applicant.objects.create(name="Sin Análisis", country="CU")
        exam = Exam.objects.create(
            file_number="EXP-API-404",
            trademark_name="X",
            sign_type="WORD",
            niza_class=25,
            applicant=applicant,
            filed_at="2026-01-01",
        )
        client = APIClient()
        client.force_authenticate(user=examiner_user)
        response = client.get(_distinctiveness_url(exam.pk))
        assert response.status_code == 404
        body = response.json()
        # El contrato exige el formato ApiError con código NOT_FOUND
        assert "NOT_FOUND" in str(body)

    def test_requires_authentication(self, exam_with_distinctiveness):
        client = APIClient()  # sin login
        response = client.get(_distinctiveness_url(exam_with_distinctiveness.pk))
        assert response.status_code in (401, 403)
