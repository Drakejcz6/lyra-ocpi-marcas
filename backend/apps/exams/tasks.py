"""Tarea Celery del análisis de IA completo (idempotente, con reintentos)."""

import logging
from typing import TYPE_CHECKING

from celery import Task, shared_task
from django.utils import timezone

from apps.ai_engine.registry import get_ai_engine
from apps.audit.services import AuditAction, record_audit_event
from apps.common.jobs import update_job
from apps.common.locks import acquire_lock, release_lock
from apps.distinctiveness.services import save_distinctiveness
from apps.documents.services import run_power_validation
from apps.exams.models import Exam, ExamStatus
from apps.exams.services import (
    ANALYSIS_LOCK_TTL_SECONDS,
    build_engine_context,
    compute_ai_confidence,
)
from apps.interference.services import save_interferences
from apps.niza.services import save_niza_validation

if TYPE_CHECKING:  # pragma: no cover
    from apps.distinctiveness.models import DistinctivenessResult
    from apps.documents.models import PowerValidation
    from apps.niza.models import NizaValidation

logger = logging.getLogger("ocpi.exams")

REVIEW_THRESHOLD = 70.0


def _compute_power_score(power: "PowerValidation") -> float:
    """Puntaje del poder: 100 salvo issues ERROR (entonces OCR x 0.5)."""
    issues = power.issues or []
    has_error = any(
        isinstance(issue, dict) and issue.get("severity") == "ERROR" for issue in issues
    )
    if not has_error:
        return 100.0
    return float(power.ocr_confidence or 0.0) * 0.5


def _revert_exam_on_failure(exam_id: str) -> None:
    """Devuelve el examen a PENDING si el análisis falló en IN_ANALYSIS/QUEUED."""
    exam = Exam.objects.filter(pk=exam_id).first()
    if exam is None:
        return
    if exam.status in (ExamStatus.IN_ANALYSIS, ExamStatus.QUEUED):
        exam.status = ExamStatus.PENDING
        exam.add_status_event(ExamStatus.PENDING, actor="sistema", note="Análisis fallido")
        exam.save(update_fields=["status", "updated_at"])


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    acks_late=True,
    name="apps.exams.tasks.run_analysis",
)
def run_analysis(self: Task, exam_id: str, job_id: str, lock_token: str | None = None) -> None:
    """Ejecuta las 4 etapas del motor de IA y consolida el score del examen.

    Idempotente: re-ejecutar sobrescribe los resultados (los save_* de las
    apps de resultados hacen delete+bulk_create/update_or_create). Ante error,
    marca el job FAILED, revierte el estado y relanza para el reintento.

    Candado lógico `analysis:{exam_id}` (SETNX TTL 600 s): cuando la invocación
    proviene de `start_analysis` el token viaja en los argumentos (la web ya
    adquirió el candado y transfiere la propiedad); una invocación directa
    (batch o reenvío del worker con acks_late) lo adquiere aquí y, si otro
    proceso lo posee, omite la ejecución en silencio (nunca duplica análisis).
    """
    lock_name = f"analysis:{exam_id}"
    if not lock_token:
        lock_token = acquire_lock(lock_name, ANALYSIS_LOCK_TTL_SECONDS)
        if lock_token is None:
            logger.warning(
                "Análisis duplicado para el examen %s: otro proceso lo ejecuta; se omite.",
                exam_id,
            )
            return
    try:
        update_job(job_id, status="RUNNING", progress=5, stage="Cargando expediente")
        exam = (
            Exam.objects.select_related("applicant", "representative", "assigned_to")
            .prefetch_related("products")
            .get(pk=exam_id)
        )
        ctx = build_engine_context(exam)
        engine = get_ai_engine()

        update_job(job_id, progress=15, stage="Interferencias")
        result_int = engine.analyze_interferences(ctx)
        save_interferences(exam, result_int)

        update_job(job_id, progress=45, stage="Clasificación de Niza")
        result_niza = engine.validate_niza(ctx)
        niza: NizaValidation = save_niza_validation(exam, result_niza)

        update_job(job_id, progress=65, stage="Distintividad")
        result_dist = engine.evaluate_distinctiveness(ctx)
        dist: DistinctivenessResult = save_distinctiveness(exam, result_dist)

        update_job(job_id, progress=80, stage="Documentación de poder")
        power: PowerValidation = run_power_validation(exam, engine, ctx)

        power_score = _compute_power_score(power)
        max_interference = min(max((item.score for item in result_int.items), default=0.0), 100.0)
        exam.ai_confidence = compute_ai_confidence(
            niza_overall=float(niza.overall_confidence),
            distinct_confidence=float(dist.confidence),
            power_score=power_score,
            max_interference=max_interference,
        )
        exam.requires_human_review = exam.ai_confidence < REVIEW_THRESHOLD
        exam.status = ExamStatus.AI_COMPLETED
        exam.last_analysis_at = timezone.now()
        exam.add_status_event(ExamStatus.AI_COMPLETED, actor="sistema")
        exam.save(
            update_fields=[
                "ai_confidence",
                "requires_human_review",
                "status",
                "last_analysis_at",
                "updated_at",
            ]
        )
        # Invalidación explícita del panel (belt & braces): el save ya dispara
        # la señal post_save de apps.dashboard; se refuerza por contrato RNF.
        from apps.dashboard.services import invalidate_dashboard_cache

        invalidate_dashboard_cache()
        record_audit_event(
            action=AuditAction.ANALYSIS_COMPLETED,
            resource_type="exam",
            resource_id=str(exam.pk),
            actor=None,
            target=exam.file_number,
            payload={
                "aiConfidence": exam.ai_confidence,
                "requiresHumanReview": exam.requires_human_review,
            },
        )
        update_job(
            job_id,
            status="DONE",
            progress=100,
            stage="Completado",
            result={"examId": str(exam.pk), "aiConfidence": float(exam.ai_confidence)},
        )
    except Exception as exc:
        logger.exception("El análisis de IA falló para el examen %s.", exam_id)
        update_job(job_id, status="FAILED", error=str(exc)[:300])
        _revert_exam_on_failure(exam_id)
        raise
    finally:
        # La tarea es la dueña final del candado del análisis: lo libera en
        # éxito y en fallo (los reintentos lo readquieren); si el worker muere,
        # el TTL de 600 s evita el candado huérfano.
        release_lock(lock_name, lock_token)
