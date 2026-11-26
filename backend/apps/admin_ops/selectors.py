"""Selectores de admin_ops (consultas de solo lectura)."""

from django.db.models import QuerySet

from apps.admin_ops.models import RetrainJob, RetrainStatus


def list_retrain_jobs(*, limit: int = 20) -> QuerySet[RetrainJob]:
    """Histórico de re-entrenamientos, del más reciente al más antiguo."""
    return RetrainJob.objects.all().order_by("-created_at")[:limit]


def get_running_retrain_job() -> RetrainJob | None:
    """Devuelve el job RUNNING actual o None (regla: uno a la vez)."""
    return RetrainJob.objects.filter(status=RetrainStatus.RUNNING).first()
