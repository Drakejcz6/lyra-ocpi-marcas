"""Pruebas de visibilidad por rol y del detalle completo del examen."""

from typing import cast

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.exams.models import Exam
from apps.exams.tests.factories import ExamFactory

pytestmark = pytest.mark.django_db

EXAMS_URL = "/api/v1/exams"

DETAIL_KEYS = {
    "id",
    "fileNumber",
    "trademarkName",
    "signType",
    "applicantName",
    "nizaClass",
    "status",
    "aiConfidence",
    "filedAt",
    "updatedAt",
    "assignedTo",
    "sign",
    "applicant",
    "representative",
    "products",
    "notes",
    "lastAnalysisAt",
    "history",
}


def test_examiner_ve_asignados_y_sin_asignar(
    examiner_client: APIClient, examiner_user: User
) -> None:
    """EXAMINER ve SOLO los suyos y los sin asignar (bandeja compartida)."""
    ExamFactory(trademark_name="SIN ASIGNAR", products=[("P", 25)])
    ExamFactory(trademark_name="ASIGNADA A MI", assigned_to=examiner_user, products=[("P", 25)])
    ExamFactory(
        trademark_name="DE OTRO EXAMINADOR",
        assigned_to=UserFactory(role=Role.EXAMINER, username="otro_examinador"),
        products=[("P", 25)],
    )
    results = examiner_client.get(EXAMS_URL).json()["results"]
    names = {item["trademarkName"] for item in results}
    assert names == {"SIN ASIGNAR", "ASIGNADA A MI"}


def test_examiner_no_ve_detalle_de_otros(examiner_client: APIClient, examiner_user: User) -> None:
    """GET /exams/{id} de otro examinador -> 404 (no filtración)."""
    otro = cast(
        Exam,
        ExamFactory(
            assigned_to=UserFactory(role=Role.EXAMINER, username="pepe_examinador"),
            products=[("P", 25)],
        ),
    )
    response = examiner_client.get(f"{EXAMS_URL}/{otro.pk}")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("client_fixture", ["supervisor_client", "admin_client"])
def test_supervisor_y_admin_ven_todos(client_fixture: str, request: pytest.FixtureRequest) -> None:
    client: APIClient = request.getfixturevalue(client_fixture)
    ExamFactory(trademark_name="A", products=[("P", 25)])
    ExamFactory(
        trademark_name="B",
        assigned_to=UserFactory(role=Role.EXAMINER, username="x1"),
        products=[("P", 25)],
    )
    assert client.get(EXAMS_URL).json()["count"] == 2


def test_detalle_completo(examiner_client: APIClient, exam: Exam) -> None:
    """GET /exams/{id} -> ExamDetail con sign/applicant/representative/products/history."""
    exam.add_status_event("PENDING", actor="sistema", note="Ingreso de solicitud")
    response = examiner_client.get(f"{EXAMS_URL}/{exam.pk}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == DETAIL_KEYS

    assert set(body["sign"]) == {"name", "type", "figurativeUrl", "description"}
    assert body["sign"]["name"] == exam.trademark_name
    assert body["sign"]["type"] == "WORD"
    assert body["sign"]["figurativeUrl"] is None

    assert set(body["applicant"]) == {"name", "taxId", "address", "country", "phone", "email"}
    assert body["applicant"]["name"] == exam.applicant.name
    assert body["applicant"]["taxId"].startswith("CU-")  # PII descifrada al vuelo

    assert body["representative"] is not None
    assert exam.representative is not None
    assert set(body["representative"]) == {"name", "documentId", "firm", "powerNumber", "powerDate"}
    assert body["representative"]["powerDate"] == str(exam.representative.power_date)

    assert len(body["products"]) == 2
    assert {"term": "Calzado deportivo", "nizaClass": 25} in body["products"]

    assert isinstance(body["history"], list)
    assert body["history"][0]["status"] == "PENDING"
    assert set(body["history"][0]) == {"status", "timestamp", "actor", "note"}


def test_detalle_con_representante_nulo(examiner_client: APIClient) -> None:
    """Sin representante el detalle expone representative=null (contrato)."""
    from apps.exams.tests.factories import build_exam_without_representative

    sin_poder = build_exam_without_representative(
        trademark_name="SIN APODERADO", products=[("P", 25)]
    )
    body = examiner_client.get(f"{EXAMS_URL}/{sin_poder.pk}").json()
    assert body["representative"] is None


def test_detalle_404_inexistente(examiner_client: APIClient) -> None:
    import uuid

    response = examiner_client.get(f"{EXAMS_URL}/{uuid.uuid4()}")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
