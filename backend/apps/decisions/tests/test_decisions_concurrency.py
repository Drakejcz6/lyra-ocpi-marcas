"""Pruebas de concurrencia de decisiones (hallazgo lost updates).

Escenario: dos examinadores deciden a la vez sobre el mismo examen. Garantías:
- Solo UNA Decision persiste (restricción UNIQUE unique_decision_per_exam +
  select_for_update como primera línea en PostgreSQL).
- El perdedor recibe 409 DECISION_ALREADY_TAKEN (nunca un 200 silencioso que
  sobrescriba la decisión del primero).
- La auditoría conserva exactamente los eventos de la decisión ganadora.

Nota de entorno: los hilos reintentan solo ante 500 transitorio de SQLite
shared-cache (ver apps/common/tests/concurrency.py); en PostgreSQL no ocurren.
"""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.common.tests.concurrency import make_client, post_concurrent, run_threads
from apps.decisions.models import Decision
from apps.exams.models import Exam, ExamStatus

pytestmark = pytest.mark.django_db(transaction=True)

DECISION_URL = "/api/v1/exams/{exam_id}/decision"


def test_concurrent_decisions_no_lost_update(
    examiner_user: User, supervisor_user: User, analyzed_exam: Exam
) -> None:
    """Dos hilos con barrier: una decisión, un 409 DECISION_ALREADY_TAKEN."""
    url = DECISION_URL.format(exam_id=analyzed_exam.pk)
    outcomes: list[tuple[int, dict]] = []

    def decidir(user: User) -> None:
        client = make_client(user)
        response = post_concurrent(client, url, {"decision": "accept"})
        outcomes.append((response.status_code, response.json()))

    run_threads([lambda: decidir(examiner_user), lambda: decidir(supervisor_user)])

    codes = sorted(code for code, _ in outcomes)
    assert codes == [200, 409], f"Outcomes inesperados: {outcomes}"
    winner = outcomes[[code for code, _ in outcomes].index(200)]
    assert winner[1] == {"ok": True}
    loser = outcomes[[code for code, _ in outcomes].index(409)][1]
    assert loser["code"] == "CONFLICT"
    assert loser["details"]["reason"] == "DECISION_ALREADY_TAKEN"

    # Invariante central del hallazgo: la decisión del primero no se pierde.
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.APPROVED
    assert (
        AuditEvent.objects.filter(
            resource_id=str(analyzed_exam.pk), action="DECISION_SUBMITTED"
        ).count()
        == 1
    )


def test_segunda_decision_secuencial_409(
    examiner_client: APIClient, supervisor_client: APIClient, analyzed_exam: Exam
) -> None:
    """Tras una decisión aceptada, re-decidir (misma o distinta clave) -> 409."""
    url = DECISION_URL.format(exam_id=analyzed_exam.pk)
    first = examiner_client.post(
        url, {"decision": "accept"}, format="json", headers={"Idempotency-Key": "k1"}
    )
    assert first.status_code == 200

    second = supervisor_client.post(
        url,
        {"decision": "reject", "justification": "Intento de re-decisión posterior."},
        format="json",
        headers={"Idempotency-Key": "k2"},
    )
    assert second.status_code == 409
    body = second.json()
    assert body["details"]["reason"] == "DECISION_ALREADY_TAKEN"
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.APPROVED


def test_unica_decision_por_examen_a_nivel_bd(analyzed_exam: Exam, examiner_user: User) -> None:
    """La restricción UNIQUE rechaza directamente una segunda fila Decision."""
    from django.db import IntegrityError, transaction

    from apps.decisions.services import submit_decision

    submit_decision(analyzed_exam, {"decision": "accept"}, examiner_user, request=None)

    with pytest.raises(IntegrityError), transaction.atomic():
        Decision.objects.create(
            exam=analyzed_exam,
            decision="REJECT",
            justification="Segunda decisión que viola unique_decision_per_exam.",
        )
