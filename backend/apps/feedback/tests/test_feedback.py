"""Pruebas de feedback: registro (idempotente), conteo pendiente y AUTO_100.

POST /feedback exige el header Idempotency-Key desde el hallazgo de
idempotencia; cada POST de estos tests usa una clave nueva (uuid v4).
"""

import uuid

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.exams.models import Exam
from apps.feedback.models import Feedback

pytestmark = pytest.mark.django_db

FEEDBACK_URL = "/api/v1/exams/{exam_id}/feedback"
FEEDBACK_COUNT_URL = "/api/v1/exams/{exam_id}/feedback/count"


def _idem_key() -> str:
    """Clave Idempotency-Key nueva por llamada."""
    return str(uuid.uuid4())


def test_feedback_ok(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """POST /feedback -> {ok:true}; crea feedback con snapshots y auditoría."""
    response = examiner_client.post(
        FEEDBACK_URL.format(exam_id=analyzed_exam.pk),
        {
            "decision": "accept",
            "aiOutput": {"aiConfidence": 88.5, "interferences": []},
            "humanDecision": {"decision": "accept"},
        },
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    feedback = Feedback.objects.get(exam=analyzed_exam)
    assert feedback.decision_type == "accept"
    # El parser camelCase convierte también las claves del payload anidado:
    assert feedback.ai_output_snapshot == {"ai_confidence": 88.5, "interferences": []}
    assert feedback.human_decision_snapshot == {"decision": "accept"}
    assert feedback.used_in_training is False
    assert AuditEvent.objects.filter(
        resource_id=str(analyzed_exam.pk), action="FEEDBACK_ACCEPTED"
    ).exists()


def test_feedback_sin_decision_previa_queda_huerfano(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """Si el examen no tiene Decision previa, el feedback se guarda sin vínculo."""
    response = examiner_client.post(
        FEEDBACK_URL.format(exam_id=analyzed_exam.pk),
        {
            "decision": "reject",
            "justification": "No coincide con el registro previo.",
            "aiOutput": {},
            "humanDecision": {"decision": "reject"},
        },
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 200
    feedback = Feedback.objects.get(exam=analyzed_exam)
    assert feedback.decision is None


def test_feedback_vincula_ultima_decision(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """El feedback queda asociado a la decisión más reciente del examen."""
    from apps.decisions.services import submit_decision

    submit_decision(
        analyzed_exam,
        {"decision": "correct", "justification": "La clase indicada no corresponde al producto."},
        examiner_user,
        request=None,
    )
    examiner_client.post(
        FEEDBACK_URL.format(exam_id=analyzed_exam.pk),
        {
            "decision": "correct",
            "justification": "La clase indicada por la IA no corresponde al producto.",
            "aiOutput": {"aiConfidence": 80},
            "humanDecision": {"ok": True},
        },
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    feedback = Feedback.objects.get(exam=analyzed_exam)
    assert feedback.decision is not None
    assert feedback.decision.decision == "CORRECT"


def test_feedback_correct_justificacion_corta_400(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """correct/reject exigen justificación >=20 en el feedback también."""
    response = examiner_client.post(
        FEEDBACK_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "correct", "justification": "corto", "aiOutput": {}, "humanDecision": {}},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"


def test_count_refleja_pendientes(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """GET /feedback/count -> {pendingFeedbackCount} con los no consumidos."""
    assert examiner_client.get(FEEDBACK_COUNT_URL.format(exam_id=analyzed_exam.pk)).json() == {
        "pendingFeedbackCount": 0
    }
    examiner_client.post(
        FEEDBACK_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "accept", "aiOutput": {}, "humanDecision": {}},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert examiner_client.get(FEEDBACK_COUNT_URL.format(exam_id=analyzed_exam.pk)).json() == {
        "pendingFeedbackCount": 1
    }
    # Consumido por entrenamiento -> count vuelve a 0
    Feedback.objects.update(used_in_training=True)
    assert examiner_client.get(FEEDBACK_COUNT_URL.format(exam_id=analyzed_exam.pk)).json() == {
        "pendingFeedbackCount": 0
    }


def test_reentrenamiento_auto_100(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """Regla 3: 100 feedback pendientes -> task crea AUTO_100 y retrain EAGER consume."""
    from apps.admin_ops.models import RetrainJob
    from apps.feedback.tasks import check_pending_feedback

    Feedback.objects.bulk_create(
        Feedback(
            exam=analyzed_exam,
            decision_type="accept",
            ai_output_snapshot={"aiConfidence": 80.0},
            human_decision_snapshot={"decision": "accept"},
        )
        for _ in range(100)
    )
    assert Feedback.objects.filter(used_in_training=False).count() == 100

    check_pending_feedback()  # tarea ejecutada directamente (sin beat)

    job = RetrainJob.objects.filter(trigger="AUTO_100").first()
    assert job is not None
    assert job.status == "SUCCESS"
    assert job.model_version is not None
    assert job.model_version.status == "ACTIVE"
    assert not Feedback.objects.filter(used_in_training=False).exists()
    consumed = Feedback.objects.filter(used_in_training=True).first()
    assert consumed is not None
    assert str(consumed.training_batch_id) == str(job.pk)

    # Idempotencia: volver a llamar no crea un segundo job AUTO_100
    check_pending_feedback()
    assert RetrainJob.objects.filter(trigger="AUTO_100").count() == 1


def test_retrain_model_tarea_directa_idempotente(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """Llamar retrain_model 2x sobre el mismo job no duplica versiones ACTIVE."""
    from apps.admin_ops.models import RetrainJob
    from apps.admin_ops.tasks import retrain_model
    from apps.model_registry.models import ModelVersion

    job = RetrainJob.objects.create(trigger="MANUAL", reason="prueba")
    retrain_model(str(job.pk), "MANUAL")
    retrain_model(str(job.pk), "MANUAL")  # segundo call: job SUCCESS, no-op

    assert ModelVersion.objects.filter(status="ACTIVE").count() == 1
    job.refresh_from_db()
    assert job.status == "SUCCESS"
