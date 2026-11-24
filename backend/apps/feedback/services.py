"""Servicios de feedback: persistencia del par (IA, humano) y conteo pendiente.

Concurrencia (hallazgo doble submit): la escritura corre en transacción
atómica con `select_for_update` sobre el examen, de modo que la lectura de la
última decisión y la creación del feedback son consistentes entre hilos. La
duplicación por reintentos de red la resuelve la capa de idempotencia
(Idempotency-Key obligatoria en POST /feedback) — ver apps/common/idempotency.py.
"""

from typing import TYPE_CHECKING

from django.db import transaction

from apps.audit.services import AuditAction, record_audit_event
from apps.decisions.models import Decision
from apps.exams.models import Exam
from apps.feedback.models import Feedback

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request

    from apps.accounts.models import User

_AUDIT_ACTION_BY_DECISION: dict[str, str] = {
    "accept": AuditAction.FEEDBACK_ACCEPTED,
    "correct": AuditAction.FEEDBACK_CORRECTED,
    "reject": AuditAction.FEEDBACK_REJECTED,
}


@transaction.atomic
def submit_feedback(exam: Exam, payload: dict, user: "User", request: "Request") -> dict[str, bool]:
    """Persiste el feedback vinculado a la última decisión del examen.

    El snapshot humano guarda el payload tal cual; la auditoría usa
    FEEDBACK_ACCEPTED/CORRECTED/REJECTED según `decision_type`.
    """
    # Bloqueo pesimista sobre el examen: serializa submits simultáneos y
    # garantiza que la decisión enlazada no cambie a mitad de la escritura.
    locked_exam = Exam.objects.select_for_update().get(pk=exam.pk)
    decision_type = str(payload.get("decision", ""))
    latest_decision = Decision.objects.filter(exam=locked_exam).order_by("-timestamp").first()
    Feedback.objects.create(
        exam=locked_exam,
        decision=latest_decision,
        decision_type=decision_type,
        justification=payload.get("justification", "") or "",
        ai_output_snapshot=payload.get("ai_output") or {},
        human_decision_snapshot=payload.get("human_decision") or {},
    )
    record_audit_event(
        action=_AUDIT_ACTION_BY_DECISION.get(decision_type, AuditAction.FEEDBACK_CORRECTED),
        resource_type="exam",
        resource_id=str(locked_exam.pk),
        actor=user,
        target=locked_exam.file_number,
        payload={"usedInTraining": False},
        request=request,
    )
    return {"ok": True}


def pending_feedback_count(exam: Exam) -> int:
    """Feedback del examen aún no consumido por un batch de entrenamiento."""
    return Feedback.objects.filter(exam=exam, used_in_training=False).count()
