"""Servicios de feedback: persistencia del par (IA, humano), conteo pendiente
y retención/anonimización (hallazgo P2.5).

Concurrencia (hallazgo doble submit): la escritura corre en transacción
atómica con `select_for_update` sobre el examen, de modo que la lectura de la
última decisión y la creación del feedback son consistentes entre hilos. La
duplicación por reintentos de red la resuelve la capa de idempotencia
(Idempotency-Key obligatoria en POST /feedback) — ver apps/common/idempotency.py.
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import AuditAction, record_audit_event
from apps.common.retention import PurgeReport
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

# Texto que sustituye la justificación original al anonimizar (P2.5): marca
# estable y greppable de que el contenido de PII fue eliminado por retención.
PURGED_JUSTIFICATION = "[purged]"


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


@transaction.atomic
def purge_old_feedback(*, dry_run: bool = True, now: datetime | None = None) -> PurgeReport:
    """Anonimiza feedback antiguo ya consumido por el entrenamiento (P2.5).

    Política: Feedback con `used_in_training=True` y `created_at` anterior a
    RETENTION_FEEDBACK_DAYS (default 1825 días = 5 años) se ANONIMIZA
    (justification -> "[purged]" + marca `anonymized_at`) y NUNCA se borra:
    se conservan los agregados y la trazabilidad del entrenamiento aplicando
    minimización de datos personales. El feedback NO usado en entrenamiento
    se conserva completo (puede alimentar un futuro batch). AuditEvent es
    append-only: este servicio no lo toca jamás. Toda purga real genera el
    evento FEEDBACK_RETENTION_PURGED en la MISMA transacción; con
    dry_run=True (seguro por defecto) solo cuenta candidatos.
    """
    reference = now or timezone.now()
    days = getattr(settings, "RETENTION_FEEDBACK_DAYS", None)
    if days is None:
        return PurgeReport(
            scope="feedback",
            dry_run=dry_run,
            cutoff=None,
            candidates=0,
            affected=0,
            skipped_reason="RETENTION_FEEDBACK_DAYS=None (retención indefinida)",
        )
    cutoff = reference - timedelta(days=int(days))
    stale = Feedback.objects.filter(
        used_in_training=True,
        created_at__lte=cutoff,
        anonymized_at__isnull=True,
    )
    candidates = stale.count()
    if dry_run:
        return PurgeReport(
            scope="feedback",
            dry_run=True,
            cutoff=cutoff,
            candidates=candidates,
            affected=0,
        )
    if candidates == 0:
        return PurgeReport(
            scope="feedback",
            dry_run=False,
            cutoff=cutoff,
            candidates=0,
            affected=0,
        )
    affected = stale.update(justification=PURGED_JUSTIFICATION, anonymized_at=reference)
    record_audit_event(
        action=AuditAction.FEEDBACK_RETENTION_PURGED,
        resource_type="feedback",
        resource_id="retention",
        actor=None,
        target=f"feedback>{days}d",
        payload={
            "candidates": candidates,
            "anonymized": affected,
            "cutoff": cutoff.isoformat(),
        },
    )
    return PurgeReport(
        scope="feedback",
        dry_run=False,
        cutoff=cutoff,
        candidates=candidates,
        affected=affected,
    )
