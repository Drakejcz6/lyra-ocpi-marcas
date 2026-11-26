"""Pruebas de las reglas de edición del dictamen (hallazgo P2.11).

- PATCH permitido en estados de revisión (AI_COMPLETED/IN_REVIEW/OBSERVED):
  el flujo del frontend (análisis -> borrador -> edición -> decisión) queda
  intacto.
- 409 DRAFT_LOCKED tras una decisión terminal: ACCEPT/REJECT congela el
  borrador (`is_frozen=True`) en la MISMA transacción de la decisión y el
  PATCH/regeneración quedan bloqueados (integridad legal del dictamen).
- Versionado: cada PATCH crea una NUEVA versión y archiva el historial
  completo en `DraftDictamenRevision` (v1 IA, v2..vN humanas).
"""

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.decisions.models import Decision
from apps.decisions.services import submit_decision
from apps.dictamen.models import DraftDictamen, DraftDictamenRevision, RevisionOrigin
from apps.exams.models import Exam, ExamStatus

pytestmark = pytest.mark.django_db

DRAFT_URL = "/api/v1/exams/{exam_id}/draft"


def _generate_draft(examiner_client: APIClient, exam: Exam) -> dict[str, Any]:
    """POST /draft y devuelve el body (201 esperado)."""
    response = examiner_client.post(DRAFT_URL.format(exam_id=exam.pk))
    assert response.status_code == 201
    return dict(response.json())


def test_patch_draft_allowed_in_revision(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """PATCH permitido en los estados de revisión del flujo normal.

    AI_COMPLETED (tras el análisis) e IN_REVIEW (tras un CORRECT que pide
    subsanar) aceptan PATCH con 200; el examen no-decidido no queda congelado
    (isFrozen=False).
    """
    body = _generate_draft(examiner_client, analyzed_exam)
    assert body["isFrozen"] is False

    primera = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Ajuste en revisión inicial."},
        format="json",
    )
    assert primera.status_code == 200
    assert primera.json()["isFrozen"] is False

    # CORRECT -> IN_REVIEW: el examen vuelve a revisión y sigue editable.
    submit_decision(
        analyzed_exam,
        {"decision": "correct", "justification": "Se solicitó subsanación al solicitante."},
        examiner_user,
        request=None,
    )
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.IN_REVIEW
    segunda = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"analysis": "Ajuste tras subsanación del solicitante."},
        format="json",
    )
    assert segunda.status_code == 200


def test_patch_draft_locked_after_decision(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """409 DRAFT_LOCKED tras ACCEPT: el draft queda congelado automáticamente."""
    _generate_draft(examiner_client, analyzed_exam)

    submit_decision(analyzed_exam, {"decision": "accept"}, examiner_user, request=None)
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.APPROVED

    draft = DraftDictamen.objects.get(exam=analyzed_exam)
    assert draft.is_frozen is True  # congelado en la transacción de la decisión

    respuesta = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Intento de edición posterior."},
        format="json",
    )
    assert respuesta.status_code == 409
    body = respuesta.json()
    assert body["code"] == "CONFLICT"
    assert body["details"]["reason"] == "DRAFT_LOCKED"

    # La regeneración (POST) también queda bloqueada: no se puede "refrescar"
    # el dictamen de un expediente ya decidido.
    regenerar = examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk))
    assert regenerar.status_code == 409
    assert regenerar.json()["details"]["reason"] == "DRAFT_LOCKED"

    # El contenido NO cambió (la edición fue rechazada).
    draft.refresh_from_db()
    assert draft.conclusion != "Intento de edición posterior."


def test_patch_draft_locked_after_reject_decision(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """REJECT también congela: 409 DRAFT_LOCKED y ninguna vía de edición."""
    _generate_draft(examiner_client, analyzed_exam)
    submit_decision(
        analyzed_exam,
        {
            "decision": "reject",
            "justification": "Se deniega por riesgo de confusión con signos anteriores.",
        },
        examiner_user,
        request=None,
    )

    respuesta = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"recommendation": "APPROVE"},
        format="json",
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["details"]["reason"] == "DRAFT_LOCKED"
    draft = DraftDictamen.objects.get(exam=analyzed_exam)
    assert draft.is_frozen is True
    assert draft.recommendation != "APPROVE"


def test_patch_draft_creates_version(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """Cada PATCH crea una NUEVA versión con historial completo (revisiones)."""
    ia_body = _generate_draft(examiner_client, analyzed_exam)
    conclusion_ia = ia_body["conclusion"]

    primera = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Versión humana 1.", "legalBasis": ["Decreto-Ley No. 68/1991, Art. 8."]},
        format="json",
    ).json()
    assert primera["version"] == 2
    assert primera["editedBy"] == examiner_user.username

    segunda = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Versión humana 2."},
        format="json",
    ).json()
    assert segunda["version"] == 3

    draft = DraftDictamen.objects.get(exam=analyzed_exam)
    assert draft.version == 3
    assert draft.conclusion == "Versión humana 2."

    # Historial completo e inmutable: v1 (IA), v2 y v3 (humanas).
    revisiones = {
        rev.version: rev
        for rev in DraftDictamenRevision.objects.filter(exam=analyzed_exam).order_by("version")
    }
    assert set(revisiones) == {1, 2, 3}
    assert revisiones[1].origin == RevisionOrigin.IA
    assert revisiones[1].conclusion == conclusion_ia
    assert revisiones[2].origin == RevisionOrigin.HUMANO
    assert revisiones[2].edited_by == examiner_user
    assert revisiones[2].conclusion == "Versión humana 1."
    assert revisiones[2].legal_basis == ["Decreto-Ley No. 68/1991, Art. 8."]
    assert revisiones[3].conclusion == "Versión humana 2."
    # El borrador vivo refleja EXACTAMENTE la última revisión.
    assert draft.conclusion == revisiones[3].conclusion


def test_regeneracion_archiva_historia_y_sigue_versionando(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """POST tras PATCH: versión continua (3) y autoría vuelve a IA.

    La regla previa (regenerar incrementa versión y restablece IA) se conserva
    CON el versionado por edición: el contador de versión es monótono.
    """
    _generate_draft(examiner_client, analyzed_exam)
    examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk), {"conclusion": "Editada"}, format="json"
    )
    regenerada = examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk)).json()
    assert regenerada["version"] == 3
    assert regenerada["editedBy"] is None

    assert set(
        DraftDictamenRevision.objects.filter(exam=analyzed_exam).values_list("version", flat=True)
    ) == {1, 2, 3}


def test_decision_correct_no_congela(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """CORRECT (vuelve a IN_REVIEW) NO congela el borrador: sigue editable."""
    _generate_draft(examiner_client, analyzed_exam)
    submit_decision(
        analyzed_exam,
        {"decision": "correct", "justification": "Se solicitó subsanación al solicitante."},
        examiner_user,
        request=None,
    )

    draft = DraftDictamen.objects.get(exam=analyzed_exam)
    assert draft.is_frozen is False
    respuesta = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Subsanación aplicada."},
        format="json",
    )
    assert respuesta.status_code == 200
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1
