"""Servicios de decisiones: reglas de negocio 9 (análisis completo) y 10 (poder).

Concurrencia (hallazgo lost updates): la decisión corre en una transacción
atómica con `select_for_update` sobre el examen (bloqueo pesimista de fila) y
una restricción UNIQUE de BD (`unique_decision_per_exam`) como última línea de
defensa; dos examinadores simultáneos producen un único 200 y un
409 DECISION_ALREADY_TAKEN, nunca dos decisiones.
"""

from typing import TYPE_CHECKING

from django.apps import apps
from django.db import IntegrityError, transaction

from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import business_conflict
from apps.common.middleware import get_client_ip, get_user_agent
from apps.decisions.models import Decision, DecisionType
from apps.exams.models import Exam, ExamStatus

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request

    from apps.accounts.models import User
    from apps.documents.models import PowerValidation
    from apps.niza.models import NizaValidation

# Modelos de resultados que el análisis de IA debe dejar (contrato con apps 3-a).
_RESULT_MODEL_REFS: tuple[tuple[str, str], ...] = (
    ("interference", "Interference"),
    ("niza", "NizaValidation"),
    ("distinctiveness", "DistinctivenessResult"),
    ("documents", "PowerValidation"),
)

STATUS_BY_DECISION: dict[str, str] = {
    DecisionType.ACCEPT: ExamStatus.APPROVED,
    DecisionType.CORRECT: ExamStatus.IN_REVIEW,
    DecisionType.REJECT: ExamStatus.REJECTED,
}

FEEDBACK_ACTION_BY_DECISION: dict[str, str] = {
    DecisionType.ACCEPT: AuditAction.FEEDBACK_ACCEPTED,
    DecisionType.CORRECT: AuditAction.FEEDBACK_CORRECTED,
    DecisionType.REJECT: AuditAction.FEEDBACK_REJECTED,
}


def _require_complete_analysis(exam: Exam) -> "PowerValidation":
    """Regla 9: exige las 4 piezas del análisis; devuelve la validación de poder.

    Los modelos de resultados exponen la FK `exam` hacia apps.exams.Exam
    (contrato entre apps); se resuelven en tiempo de ejecución con apps.get_model.
    """
    for app_label, model_name in _RESULT_MODEL_REFS:
        model = apps.get_model(app_label, model_name)
        if not model.objects.filter(exam=exam).exists():
            raise business_conflict(
                "El análisis de IA no está completo. Ejecute el análisis antes de decidir.",
                "ANALYSIS_INCOMPLETE",
            )
    power_model = apps.get_model("documents", "PowerValidation")
    power: PowerValidation | None = power_model.objects.filter(exam=exam).order_by("-id").first()
    if power is None:
        raise business_conflict(
            "El análisis de IA no está completo. Ejecute el análisis antes de decidir.",
            "ANALYSIS_INCOMPLETE",
        )
    return power


def _power_has_error(power: "PowerValidation") -> bool:
    """True si algún issue del poder tiene severity ERROR."""
    issues = power.issues or []
    return any(isinstance(issue, dict) and issue.get("severity") == "ERROR" for issue in issues)


def _niza_all_valid(niza: "NizaValidation | None") -> bool:
    """Determina si todos los productos pasaron la validación de Niza.

    Tolera ambas representaciones posibles del modelo de resultados (3-a):
    items como related manager de filas con `is_valid` o como JSONField.
    """
    if niza is None:
        return False
    direct = getattr(niza, "all_valid", None)
    if direct is not None:
        return bool(direct)
    items = getattr(niza, "items", None)
    if items is not None and hasattr(items, "all"):
        rows = list(items.all())
        return all(bool(getattr(row, "is_valid", True)) for row in rows) if rows else True
    if isinstance(items, (list, tuple)):
        return all(
            bool((item or {}).get("isValid", (item or {}).get("is_valid", True))) for item in items
        )
    return True


def _top_interferences(exam: Exam, limit: int = 5) -> list[dict]:
    """Top N interferencias por score con claves camelCase del contrato."""
    model = apps.get_model("interference", "Interference")
    rows = model.objects.filter(exam=exam).order_by("-score")[:limit]
    return [{"trademarkName": row.trademark_name, "score": float(row.score)} for row in rows]


def _build_ai_output_snapshot(exam: Exam, power: "PowerValidation") -> dict:
    """Snapshot del output de IA en el momento de decidir (claves camelCase)."""
    niza_model = apps.get_model("niza", "NizaValidation")
    distinctiveness_model = apps.get_model("distinctiveness", "DistinctivenessResult")
    niza = niza_model.objects.filter(exam=exam).order_by("-id").first()
    distinctiveness = distinctiveness_model.objects.filter(exam=exam).order_by("-id").first()
    return {
        "interferences": _top_interferences(exam),
        "niza": {
            "overallConfidence": (float(niza.overall_confidence) if niza is not None else None),
            "allValid": _niza_all_valid(niza),
        },
        "distinctiveness": {
            "level": distinctiveness.level if distinctiveness is not None else None,
            "confidence": (
                float(distinctiveness.confidence) if distinctiveness is not None else None
            ),
        },
        "power": {
            "isValid": not _power_has_error(power),
            "ocrConfidence": float(power.ocr_confidence or 0.0),
        },
        "aiConfidence": exam.ai_confidence,
    }


def submit_decision(exam: Exam, payload: dict, user: "User", request: "Request") -> dict[str, bool]:
    """Valida reglas 9/10, persiste la decisión y transiciona el estado del examen.

    Devuelve {"ok": True}; lanza 409 CONFLICT si el análisis está incompleto
    (ANALYSIS_INCOMPLETE), si se intenta aprobar con poder inválido
    (POWER_INVALID) o si el examen ya tiene decisión (DECISION_ALREADY_TAKEN).
    """
    try:
        with transaction.atomic():
            # Bloqueo pesimista: serializa examinadores concurrentes del mismo
            # examen; el pre-chequeo se evalúa con la fila ya bloqueada.
            locked_exam = Exam.objects.select_for_update().get(pk=exam.pk)
            if Decision.objects.filter(exam=locked_exam).exists():
                raise business_conflict(
                    "El examen ya tiene una decisión registrada.", "DECISION_ALREADY_TAKEN"
                )
            return _persist_decision(locked_exam, payload, user, request)
    except IntegrityError as exc:
        # SQLite ignora FOR UPDATE: la restricción UNIQUE es la que resuelve la
        # carrera; en PostgreSQL el pre-chequeo bajo lock ya la habría evitado.
        # Solo se traduce la violación de la restricción propia (no otras).
        if "unique_decision_per_exam" not in str(exc).lower():
            raise
        raise business_conflict(
            "El examen ya tiene una decisión registrada.", "DECISION_ALREADY_TAKEN"
        ) from None


def _persist_decision(
    exam: Exam, payload: dict, user: "User", request: "Request"
) -> dict[str, bool]:
    """Cuerpo de la transacción: reglas 9/10, decisión, estado y auditoría."""
    power = _require_complete_analysis(exam)

    decision_key = str(payload.get("decision", "")).lower()
    if decision_key == DecisionType.ACCEPT.value.lower() and _power_has_error(power):
        raise business_conflict(
            "No se puede aprobar: la documentación de poder es inválida.", "POWER_INVALID"
        )

    decision_type = DecisionType(decision_key.upper())
    decision = Decision.objects.create(
        exam=exam,
        decision=decision_type,
        justification=payload.get("justification", "") or "",
        corrected_data=payload.get("corrected_data"),
        ai_output=_build_ai_output_snapshot(exam, power),
        human_decision=payload,
        user=user,
        ip_address=get_client_ip(request) if request is not None else None,
        user_agent=get_user_agent(request) if request is not None else "",
    )

    new_status = STATUS_BY_DECISION[decision_type]
    exam.status = new_status
    exam.add_status_event(new_status, actor=user.username)
    exam.save(update_fields=["status", "updated_at"])

    # Hallazgo P2.11: SOLO las decisiones TERMINALES (ACCEPT/REJECT) congelan
    # el borrador del dictamen, en la MISMA transacción (integridad legal del
    # dictamen emitido): sin ventana con decisión registrada y borrador
    # editable. CORRECT (IN_REVIEW) deja el borrador vivo: el examen vuelve a
    # revisión. Import diferido para no acoplar el arranque de apps.
    draft_frozen = False
    if decision_type in (DecisionType.ACCEPT, DecisionType.REJECT):
        from apps.dictamen.services import freeze_draft_for_decision

        draft_frozen = freeze_draft_for_decision(exam)

    record_audit_event(
        action=AuditAction.DECISION_SUBMITTED,
        resource_type="exam",
        resource_id=str(exam.pk),
        actor=user,
        target=exam.file_number,
        payload={
            "decision": decision_key,
            "aiConfidence": exam.ai_confidence,
            "draftFrozen": draft_frozen,
        },
        request=request,
    )
    record_audit_event(
        action=FEEDBACK_ACTION_BY_DECISION[decision_type],
        resource_type="exam",
        resource_id=str(exam.pk),
        actor=user,
        target=exam.file_number,
        payload={"decisionId": str(decision.pk), "decision": decision_key},
        request=request,
    )
    return {"ok": True}
