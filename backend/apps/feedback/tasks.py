"""Tasks de feedback: regla 3 (re-entrenamiento automático cada 100 pendientes)."""

import logging

from celery import shared_task

from apps.feedback.models import Feedback

logger = logging.getLogger("ocpi.feedback")

FEEDBACK_THRESHOLD = 100


@shared_task(name="apps.feedback.tasks.check_pending_feedback")
def check_pending_feedback() -> None:
    """Programa un re-entrenamiento si hay >= 100 feedback pendientes.

    Idempotente: no dispara un nuevo job si ya existe un RetrainJob en
    RUNNING. Si apps.admin_ops aún no está disponible (orden de carga),
    registra la advertencia y conserva los feedback para el próximo ciclo.
    """
    pending = Feedback.objects.filter(used_in_training=False).count()
    if pending < FEEDBACK_THRESHOLD:
        return
    try:
        from apps.admin_ops.models import RetrainJob
        from apps.admin_ops.services import create_retrain_job
    except ImportError:
        logger.warning(
            "apps.admin_ops no está disponible; se omite el disparo de "
            "re-entrenamiento (pendientes=%s).",
            pending,
        )
        return

    if RetrainJob.objects.filter(status="RUNNING").exists():
        logger.info(
            "Ya existe un re-entrenamiento RUNNING; se omite el disparo (pendientes=%s).",
            pending,
        )
        return

    job, lock_token = create_retrain_job(
        trigger="AUTO_100",
        reason=f"Umbral de 100 feedback pendientes alcanzado ({pending})",
    )
    logger.info(
        "Job de re-entrenamiento %s creado por umbral de feedback (pendientes=%s).",
        job.pk,
        pending,
    )
    try:
        from apps.admin_ops.tasks import retrain_model

        retrain_model.delay(str(job.pk), "AUTO_100", lock_token)
    except ImportError:
        logger.warning(
            "apps.admin_ops.tasks.retrain_model no está disponible; "
            "el job %s quedó encolado sin tarea Celery asociada.",
            job.pk,
        )
        from apps.common.locks import release_lock

        # Nadie consumirá el job: liberar el candado para no bloquear 2 h.
        release_lock("retrain", lock_token)
