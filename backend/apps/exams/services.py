"""Servicios de exámenes: contexto del motor de IA, score y arranque del análisis."""

from typing import TYPE_CHECKING

from apps.ai_engine.interfaces import SignContext
from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import business_conflict
from apps.common.jobs import create_job, update_job
from apps.exams.models import Exam, ExamStatus

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request

    from apps.accounts.models import User


def build_engine_context(exam: Exam) -> SignContext:
    """Construye el DTO `SignContext` que consume el motor de IA.

    Nota de privacidad: la PII del solicitante (tax_id, domicilio, teléfono)
    NO viaja al motor; solo el nombre y el país.
    """
    products = tuple((product.term, product.niza_class) for product in exam.products.all())
    representative = exam.representative
    return SignContext(
        exam_id=str(exam.pk),
        file_number=exam.file_number,
        trademark_name=exam.trademark_name,
        sign_type=str(exam.sign_type),
        sign_description=exam.sign_description,
        niza_class=exam.niza_class,
        products=products,
        applicant_name=exam.applicant.name,
        applicant_country=exam.applicant.country,
        filed_at=exam.filed_at,
        has_representative=representative is not None,
        representative_name=representative.name if representative else "",
        power_number=representative.power_number if representative else "",
        power_date=representative.power_date if representative else None,
    )


def compute_ai_confidence(
    niza_overall: float, distinct_confidence: float, power_score: float, max_interference: float
) -> float:
    """Confianza global ponderada del análisis, acotada a [0, 100].

    Pesos: Niza 35%, distintividad 30%, poder 20% y ausencia de
    interferencias 15% (100 - max_interference).
    """
    weighted = (
        0.35 * niza_overall
        + 0.30 * distinct_confidence
        + 0.20 * power_score
        + 0.15 * (100 - max_interference)
    )
    return round(max(0.0, min(100.0, weighted)), 1)


def start_analysis(exam: Exam, user: "User", request: "Request") -> str:
    """Encola el análisis de IA del examen y devuelve el `job_id`.

    Reglas:
    - Si el examen ya está IN_ANALYSIS se rechaza con 409 CONFLICT.
    - Marca el examen como IN_ANALYSIS, registra el evento de estado y la
      auditoría, y despacha la tarea Celery `run_analysis`.
    """
    if exam.status == ExamStatus.IN_ANALYSIS:
        raise business_conflict("El análisis ya está en proceso.", "ANALYSIS_IN_PROGRESS")

    job_id = create_job("Análisis de IA")
    update_job(job_id, status="RUNNING", progress=0, stage="Iniciando")
    exam.status = ExamStatus.IN_ANALYSIS
    exam.add_status_event(ExamStatus.IN_ANALYSIS, actor=user.username)
    exam.save(update_fields=["status", "updated_at"])
    record_audit_event(
        action=AuditAction.ANALYSIS_STARTED,
        resource_type="exam",
        resource_id=str(exam.pk),
        actor=user,
        target=exam.file_number,
        payload={"jobId": job_id},
        request=request,
    )

    # Importación diferida: tasks.py importa services y evita el ciclo.
    from apps.exams import tasks

    tasks.run_analysis.delay(str(exam.pk), job_id)
    return job_id
