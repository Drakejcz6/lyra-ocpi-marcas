"""Tasks de admin_ops: re-entrenamiento simulado e idempotente del modelo.

Reglas implementadas:
- Regla 3: consumo del feedback acumulado (peso 3x para CORRECT/REJECT, simulado).
- Regla 4: guard de F1 — si el nuevo F1 degrada >5% respecto de la versión
  activa, la versión queda SHADOW y el despliegue se marca como abortado.
- Idempotencia: un job RUNNING/SUCCESS no se re-ejecuta (acks_late + reintentos).
"""

import logging
import random
import re
import uuid

from celery import Task, shared_task
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.admin_ops.services import notify_retrain_aborted
from apps.audit.services import AuditAction, record_audit_event
from apps.common.jobs import update_job
from apps.common.locks import release_lock
from apps.model_registry.models import ModelVersion, VersionStatus
from apps.model_registry.services import activate_version, get_active_version

logger = logging.getLogger("ocpi.admin_ops")

_SEMVER_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def _next_version_string(current: str) -> str:
    """Incrementa el patch del semver activo: v1.4.2 -> v1.4.3."""
    match = _SEMVER_RE.match(current)
    if not match:
        return "v1.0.0"
    major, minor, patch = (int(match.group(i)) for i in (1, 2, 3))
    return f"v{major}.{minor}.{patch + 1}"


def _next_free_version_string(active_version: str | None) -> str:
    """Primer semver libre incrementando el patch (evita choque con SHADOW).

    Si un despliegue previo fue abortado por la guardia de F1, la versión
    propuesta queda SHADOW y la activa NO avanza: el siguiente re-entrenamiento
    recalcularía el MISMO semver y chocaría con la restricción UNIQUE de
    `model_registry_modelversion.version` (500 detectado por schemathesis en
    el contract testing con workers concurrentes). Incrementa el patch hasta
    el primer valor libre; el candado global `retrain` serializa los
    re-entrenamientos, así que la ventana de carrera residual es nula y el
    IntegrityError de la restricción queda como backstop.
    """
    version = _next_version_string(active_version) if active_version else "v1.0.0"
    while ModelVersion.objects.filter(version=version).exists():
        version = _next_version_string(version)
    return version


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    acks_late=True,
    name="apps.admin_ops.tasks.retrain_model",
)
def retrain_model(self: Task, retrain_id: str, trigger: str, lock_token: str | None = None) -> str:
    """Entrena (simulado) una nueva versión y la activa si no degrada el F1.

    Idempotente: si el job ya está RUNNING o SUCCESS, no re-ejecuta nada.
    Es el dueño final del candado global `retrain` (creado por
    `create_retrain_job`): lo libera al terminar en cualquier estado; si el
    worker muere, el TTL (2 h) evita el candado huérfano.
    """
    job = RetrainJob.objects.get(pk=retrain_id)
    if job.status in (RetrainStatus.RUNNING, RetrainStatus.SUCCESS):
        return str(job.pk)

    try:
        _claim_running(job)
    except IntegrityError:
        # Backstop de BD (unique_retrainjob_single_running): otro job ganó la
        # transición RUNNING; este queda ABORTED y no compite en paralelo.
        job.refresh_from_db()
        job.status = RetrainStatus.ABORTED
        job.error_message = "Otro re-entrenamiento ya pasó a RUNNING (restricción de BD)."
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error_message", "finished_at", "updated_at"])
        update_job(str(job.pk), status="FAILED", error=job.error_message)
        return str(job.pk)

    try:
        _run_retrain(job, retrain_id, trigger)
        return str(job.pk)
    except Exception as exc:
        job.status = RetrainStatus.FAILED
        job.error_message = str(exc)[:500]
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error_message", "finished_at", "updated_at"])
        update_job(str(job.pk), status="FAILED", error=str(exc)[:300])
        logger.exception("Re-entrenamiento %s falló", retrain_id)
        raise
    finally:
        release_lock("retrain", lock_token)


def _claim_running(job: RetrainJob) -> None:
    """Transición PENDING -> RUNNING en transacción atómica con backstop de BD."""
    with transaction.atomic():
        job.status = RetrainStatus.RUNNING
        job.started_at = timezone.now()
        update_job(str(job.pk), status="RUNNING", progress=10, stage="Preparando dataset")
        job.save(update_fields=["status", "started_at", "updated_at"])
        # Regla dura: si la fila ya existe (otro job RUNNING), la BD rechaza
        # el segundo y la transacción se revierte (IntegrityError).


def _run_retrain(job: RetrainJob, retrain_id: str, trigger: str) -> None:
    """Cuerpo del entrenamiento simulado (reglas 3 y 4 + auditoría)."""
    active = get_active_version()
    from apps.feedback.models import Feedback  # import diferido (agente 2-a)

    feedback_pending = Feedback.objects.filter(used_in_training=False).count()
    base_f1 = float(active.metrics.get("f1", 0.80)) if active else 0.80

    # Pseudométricas deterministas (mismo retrain_id => mismas métricas).
    rng = random.Random(str(retrain_id))
    delta = rng.uniform(-0.02, 0.04)
    new_f1 = min(0.99, max(0.5, base_f1 + delta))
    metrics = {
        "precision": round(new_f1 + rng.uniform(0, 0.02), 4),
        "recall": round(new_f1 - rng.uniform(0, 0.02), 4),
        "f1": round(new_f1, 4),
        "accuracy": round(new_f1 + rng.uniform(-0.01, 0.01), 4),
    }

    update_job(str(job.pk), status="RUNNING", progress=40, stage="Entrenando (simulado)")
    version = _next_free_version_string(active.version if active else None)
    # Hallazgo P2.8: el peso negativo se reporta desde settings (no 3x fijo).
    negative_weight = float(settings.AI_FEEDBACK_NEGATIVE_WEIGHT)
    model_version = ModelVersion.objects.create(
        version=version,
        trained_by=None,  # el job no guarda usuario: entrenamiento del sistema
        notes=(
            f"Entrenamiento {trigger.lower()} con {feedback_pending} muestras de "
            f"feedback (peso {negative_weight:g}x para CORRECT/REJECT)."
        ),
        status=VersionStatus.SHADOW,
        metrics=metrics,
    )

    update_job(str(job.pk), status="RUNNING", progress=75, stage="Evaluando (simulado)")
    if active and new_f1 < base_f1 * 0.95:
        # Regla 4: guard de degradación de F1 -> despliegue abortado.
        model_version.notes += " Despliegue abortado: caída de F1 >5%."
        model_version.save(update_fields=["notes", "updated_at"])
        job.status = RetrainStatus.ABORTED
        job.error_message = f"F1 degradado {round(new_f1, 4)} < umbral {round(base_f1 * 0.95, 4)}"
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error_message", "finished_at", "updated_at"])
        record_audit_event(
            action=AuditAction.MODEL_RETRAINED,
            resource_type="model_version",
            resource_id=str(model_version.pk),
            actor=None,
            target=model_version.version,
            payload={
                "trigger": trigger,
                "deployment": "aborted",
                "f1": round(new_f1, 4),
                "activeF1": round(base_f1, 4),
            },
        )
        update_job(
            str(job.pk),
            status="FAILED",
            progress=100,
            stage="Despliegue abortado",
            error=f"F1 degradado {round(new_f1, 4)} < umbral {round(base_f1 * 0.95, 4)}",
        )
        # Hallazgo P2.6: alerta operativa del despliegue abortado (log JSON
        # WARNING event=MODEL_DEPLOY_ABORTED + email + webhook). Se envía
        # DESPUÉS de persistir el AuditEvent (primero evidencia, luego
        # notificación) y es idempotente vía RetrainJob.alert_sent_at: un
        # reintento del task nunca duplica la alerta.
        notify_retrain_aborted(
            retrain_job_id=str(job.pk),
            new_f1=round(new_f1, 4),
            threshold=round(base_f1 * 0.95, 4),
        )
        return

    activate_version(
        model_version,
        demote_note=f"Reemplazada por {model_version.version} (re-entrenamiento {trigger})",
    )
    Feedback.objects.filter(used_in_training=False).update(
        used_in_training=True, training_batch_id=uuid.UUID(retrain_id)
    )
    job.status = RetrainStatus.SUCCESS
    job.model_version = model_version
    job.progress = 100
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "model_version", "progress", "finished_at", "updated_at"])
    record_audit_event(
        action=AuditAction.MODEL_RETRAINED,
        resource_type="model_version",
        resource_id=str(model_version.pk),
        actor=None,
        target=model_version.version,
        payload={"trigger": trigger, "deployment": "activated", "f1": round(new_f1, 4)},
    )
    update_job(
        str(job.pk),
        status="DONE",
        progress=100,
        stage="Completado",
        result={"modelVersion": model_version.version, "status": "active"},
    )
