"""Pruebas de POST /exams/{id}/decision: reglas 2, 9 y 10 + auditoría.

El header Idempotency-Key es obligatorio en este endpoint desde el hallazgo
de idempotencia; cada POST de estos tests usa una clave nueva (uuid v4).
"""

import uuid

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.decisions.models import Decision
from apps.exams.models import Exam, ExamStatus

pytestmark = pytest.mark.django_db

DECISION_URL = "/api/v1/exams/{exam_id}/decision"


def _idem_key() -> str:
    """Clave Idempotency-Key nueva por llamada (cada test decide una vez)."""
    return str(uuid.uuid4())


def test_decision_sin_analisis_409(examiner_client: APIClient, exam: Exam) -> None:
    """Regla 9: sin análisis completo -> 409 {details.reason: ANALYSIS_INCOMPLETE}."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=exam.pk),
        {"decision": "accept"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CONFLICT"
    assert body["details"]["reason"] == "ANALYSIS_INCOMPLETE"


def test_decision_correct_justificacion_corta_400(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """Regla 2: correct/reject exigen justificación de 20+ caracteres -> 400."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "correct", "justification": "muy corta"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert "justification" in body["details"]


def test_accept_200_exam_aprobado(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """accept (poder válido) -> {ok:true}, examen APPROVED, auditoría generada."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "accept"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.APPROVED
    decision = Decision.objects.get(exam=analyzed_exam)
    assert decision.decision == "ACCEPT"
    assert decision.ai_output["niza"]["overallConfidence"] is not None
    assert decision.ai_output["interferences"]
    assert decision.user == examiner_user
    assert AuditEvent.objects.filter(
        resource_id=str(analyzed_exam.pk), action="DECISION_SUBMITTED"
    ).exists()


def test_reject_200_exam_rechazado(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """reject con justificación >=20 -> examen REJECTED."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {
            "decision": "reject",
            "justification": "Rechazada por interferencia clara con marca anterior.",
        },
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.REJECTED
    assert Decision.objects.get(exam=analyzed_exam).decision == "REJECT"


def test_correct_200_exam_in_review(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """correct con justificación >=20 y correctedData -> examen IN_REVIEW."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {
            "decision": "correct",
            "justification": "La clase de Niza solicitada no corresponde con los productos.",
            "correctedData": {"nizaClass": 33},
        },
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.IN_REVIEW
    decision = Decision.objects.get(exam=analyzed_exam)
    assert decision.decision == "CORRECT"
    # El parser camelCase convierte también las claves del payload anidado.
    assert decision.corrected_data == {"niza_class": 33}


def test_accept_con_poder_invalido_409(examiner_client: APIClient, bad_power_exam: Exam) -> None:
    """Regla 10: accept con issue ERROR en el poder -> 409 POWER_INVALID."""
    from apps.common.jobs import create_job
    from apps.exams.tasks import run_analysis

    run_analysis(str(bad_power_exam.pk), create_job("Análisis"))
    bad_power_exam.refresh_from_db()
    power = bad_power_exam.power_validation
    assert any(issue["severity"] == "ERROR" for issue in power.issues)

    response = examiner_client.post(
        DECISION_URL.format(exam_id=bad_power_exam.pk),
        {"decision": "accept"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CONFLICT"
    assert body["details"]["reason"] == "POWER_INVALID"
    bad_power_exam.refresh_from_db()
    assert bad_power_exam.status != ExamStatus.APPROVED


def test_reject_permitido_con_poder_invalido(
    examiner_client: APIClient, bad_power_exam: Exam
) -> None:
    """El poder inválido solo bloquea accept (rechazar/corregir sigue permitido)."""
    from apps.common.jobs import create_job
    from apps.exams.tasks import run_analysis

    run_analysis(str(bad_power_exam.pk), create_job("Análisis"))
    response = examiner_client.post(
        DECISION_URL.format(exam_id=bad_power_exam.pk),
        {"decision": "reject", "justification": "Se rechaza pese al problema documental."},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    bad_power_exam.refresh_from_db()
    assert bad_power_exam.status == ExamStatus.REJECTED


def test_decision_404_examen_inexistente(examiner_client: APIClient) -> None:
    response = examiner_client.post(
        DECISION_URL.format(exam_id=uuid.uuid4()),
        {"decision": "accept"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_decision_decision_invalida_400(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """Un valor fuera de accept/correct/reject -> 400 VALIDATION."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "approve"},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"
