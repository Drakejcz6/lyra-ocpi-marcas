"""Servicios de admin_ops: creación de jobs de re-entrenamiento, métricas de
monitoreo y alertas operativas (hallazgo P2.6).

`build_monitoring_metrics` construye el contrato `MonitoringMetrics` del
frontend (claves snake_case: el renderer las cameliza automáticamente). Los
modelos de apps paralelas (exams/decisions/interference) se importan de forma
diferida para no acoplar el arranque al orden de creación de las apps.

Concurrencia (hallazgo doble trigger): el re-entrenamiento es GLOBAL (nunca
dos en paralelo). Se protege con candado lógico SETNX `retrain` (TTL 2 h)
adquirido en la creación del job y liberado por la tarea Celery al terminar,
más una restricción parcial UNIQUE sobre status=RUNNING a nivel de BD.
"""

import json
import logging
import urllib.request
from datetime import date, datetime, time
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.common.exceptions import business_conflict
from apps.common.jobs import register_job
from apps.common.locks import acquire_lock, release_lock
from apps.model_registry.models import ModelVersion

if TYPE_CHECKING:  # pragma: no cover
    from django.db.models import Manager

    from apps.exams.models import Exam
    from apps.interference.models import Interference

logger = logging.getLogger("ocpi.admin_ops")

MONTHS_WINDOW = 6  # ventana de meses para la tasa de aceptación
VERSIONS_WINDOW = 10  # últimas versiones en byVersion

_RETRAIN_LOCK_NAME = "retrain"
# Cubre un re-entrenamiento completo; si el worker muere, el TTL evita el
# candado huérfano y el sistema acepta un nuevo disparo.
RETRAIN_LOCK_TTL_SECONDS = 2 * 60 * 60

_LOW_CONFIDENCE_THRESHOLD = 70
_ACCEPTANCE_THRESHOLD = 70
_LOW_CONFIDENCE_RATE_THRESHOLD = 30
_INTERFERENCES_THRESHOLD = 3

# ---------------------------------------------------------------- alertas --
# Identificadores estables para el monitoreo (hallazgo P2.6): el log
# estructurado emite UNA línea JSON por alerta (consumible por Loki) y los
# fallos de canal se marcan con event=ALERT_SEND_FAILED (ver DEPLOYMENT §5.2).
MODEL_DEPLOY_ABORTED_EVENT = "MODEL_DEPLOY_ABORTED"
ALERT_SEND_FAILED_EVENT = "ALERT_SEND_FAILED"
WEBHOOK_TIMEOUT_SECONDS = 5


def create_retrain_job(trigger: str, reason: str = "") -> tuple[RetrainJob, str]:
    """Crea un RetrainJob PENDING y su job cache; devuelve (job, token del candado).

    Lanza business_conflict (409, RETRAIN_IN_PROGRESS) si ya hay un
    re-entrenamiento en curso (candado tomado o job RUNNING): nunca debe haber
    dos a la vez. El token del candado viaja a la tarea Celery, que lo libera
    al terminar; el llamador solo lo libera si falla el despacho.
    """
    lock_token = acquire_lock(_RETRAIN_LOCK_NAME, RETRAIN_LOCK_TTL_SECONDS)
    if lock_token is None:
        raise business_conflict("Ya existe un re-entrenamiento en curso.", "RETRAIN_IN_PROGRESS")
    try:
        with transaction.atomic():
            # Red de seguridad si la cache se degradó (Redis caído): el
            # chequeo RUNNING corre en la transacción de creación.
            if RetrainJob.objects.filter(status=RetrainStatus.RUNNING).exists():
                raise business_conflict(
                    "Ya existe un re-entrenamiento en curso.", "RETRAIN_IN_PROGRESS"
                )
            job = RetrainJob.objects.create(trigger=trigger, reason=reason)
        register_job(str(job.pk), stage="Re-entrenamiento")
        return job, lock_token
    except Exception:
        release_lock(_RETRAIN_LOCK_NAME, lock_token)
        raise


def _acceptance_rate_by_month() -> list[dict]:
    """Tasa de aceptación (%) por mes con decisiones; últimos 6 meses con datos.

    rate = accept / (accept + correct + reject) * 100. Los meses sin datos se
    omiten. Si el modelo Decision no expone los campos esperados (apps en
    desarrollo paralelo), devuelve [] sin romper el endpoint.
    """
    from apps.decisions.models import Decision  # import diferido (agente 2-a)

    field_names = {f.name for f in Decision._meta.get_fields()}
    # El modelo Decision marca la fecha con `timestamp`; se admite también
    # `created_at` por si el modelo cambia en el futuro.
    date_field = "created_at" if "created_at" in field_names else "timestamp"
    if "decision" not in field_names or date_field not in field_names:
        logger.warning("Decision no expone 'decision'/'%s'; se omite acceptance_rate.", date_field)
        return []

    start = _start_of_month_window(timezone.localdate(), months=MONTHS_WINDOW)
    start_aware = timezone.make_aware(datetime.combine(start, time.min))
    rows = (
        Decision.objects.filter(**{f"{date_field}__gte": start_aware})
        .annotate(month=TruncMonth(date_field))
        .values("month", "decision")
    )
    counters: dict[date, dict[str, int]] = {}
    for row in rows:
        bucket = counters.setdefault(row["month"].date(), {"accept": 0, "correct": 0, "reject": 0})
        decision = str(row["decision"]).lower()
        if decision in bucket:
            bucket[decision] += 1

    result: list[dict] = []
    for month in sorted(counters):
        counts = counters[month]
        total = counts["accept"] + counts["correct"] + counts["reject"]
        if total == 0:
            continue
        result.append(
            {"month": month.strftime("%Y-%m"), "rate": round(counts["accept"] / total * 100, 1)}
        )
    return result


def _start_of_month_window(today: date, *, months: int) -> date:
    """Primer día del mes inicial de una ventana de `months` hacia atrás."""
    year, month = today.year, today.month
    for _ in range(months - 1):
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return date(year, month, 1)


def _avg_processing_days(exams: "Manager[Exam]") -> float:
    """Promedio de días entre created_at y last_analysis_at (1 decimal)."""
    deltas: list[int] = []
    for last, created in exams.filter(last_analysis_at__isnull=False).values_list(
        "last_analysis_at", "created_at"
    ):
        # Defensa tipada: el filtro excluye los NULL (last_analysis_at) y
        # created_at es NOT NULL; el guard no cambia el comportamiento.
        if last is None or created is None:
            continue
        deltas.append((last - created).days)
    return round(sum(deltas) / len(deltas), 1) if deltas else 0.0


def _interferences_per_exam(
    exams: "Manager[Exam]", interference_model: "type[Interference]"
) -> float:
    """Promedio de interferencias detectadas por examen analizado (1 decimal).

    Si el modelo Interference expone el FK `exam` (agente 2-a), cuenta solo las
    interferencias de exámenes ya analizados; si no, usa el total.
    """
    analyzed = exams.filter(last_analysis_at__isnull=False).count()
    if analyzed == 0:
        return 0.0
    field_names = {f.name for f in interference_model._meta.get_fields()}
    if "exam" in field_names:
        total = interference_model.objects.filter(exam__last_analysis_at__isnull=False).count()
    else:
        total = interference_model.objects.count()
    return round(total / analyzed, 1)


def build_monitoring_metrics() -> dict:
    """Métricas del monitoreo del modelo (contrato MonitoringMetrics, camelizado)."""
    from apps.exams.models import Exam  # import diferido (agente 2-a)
    from apps.interference.models import Interference  # import diferido (agente 2-a)

    by_version = [
        {
            "version": version.version,
            "precision": float(version.metrics.get("precision", 0.0)),
            "recall": float(version.metrics.get("recall", 0.0)),
            "f1": float(version.metrics.get("f1", 0.0)),
        }
        for version in reversed(
            list(ModelVersion.objects.order_by("-trained_at")[:VERSIONS_WINDOW])
        )
    ]
    acceptance_rate = _acceptance_rate_by_month()

    total_exams = Exam.objects.count()
    low_confidence_cases = Exam.objects.filter(
        ai_confidence__isnull=False, ai_confidence__lt=_LOW_CONFIDENCE_THRESHOLD
    ).count()
    low_confidence_rate = round(low_confidence_cases / total_exams * 100, 1) if total_exams else 0.0

    avg_processing_time_days = _avg_processing_days(Exam.objects)
    interferences_per_exam = _interferences_per_exam(Exam.objects, Interference)
    current_acceptance = acceptance_rate[-1]["rate"] if acceptance_rate else 0.0

    drift = [
        {
            "metric": "acceptance_rate",
            "value": current_acceptance,
            "threshold": _ACCEPTANCE_THRESHOLD,
            "unit": "%",
            "flagged": current_acceptance < _ACCEPTANCE_THRESHOLD,
        },
        {
            "metric": "low_confidence_rate",
            "value": low_confidence_rate,
            "threshold": _LOW_CONFIDENCE_RATE_THRESHOLD,
            "unit": "%",
            "flagged": low_confidence_rate > _LOW_CONFIDENCE_RATE_THRESHOLD,
        },
        {
            "metric": "interferences_per_exam",
            "value": interferences_per_exam,
            "threshold": _INTERFERENCES_THRESHOLD,
            "unit": "count",
            "flagged": interferences_per_exam > _INTERFERENCES_THRESHOLD,
        },
    ]
    return {
        "by_version": by_version,
        "acceptance_rate": acceptance_rate,
        "low_confidence_cases": low_confidence_cases,
        "avg_processing_time_days": avg_processing_time_days,
        "interferences_per_exam": interferences_per_exam,
        "drift": drift,
        "generated_at": timezone.now().isoformat(),
    }


def notify_retrain_aborted(
    *,
    retrain_job_id: str,
    new_f1: float | None = None,
    threshold: float | None = None,
) -> bool:
    """Alerta operativa de despliegue abortado (hallazgo P2.6), IDEMPOTENTE.

    Canales (todos best-effort: un fallo de canal se registra como WARNING
    ALERT_SEND_FAILED y NO revierte el estado ni revienta la tarea):

    1. Log estructurado: UNA línea JSON WARNING con event=MODEL_DEPLOY_ABORTED
       (Loki/ELK).
    2. Email a ADMIN_ALERT_EMAIL (si está configurado; SMTP en prod, console
       en dev).
    3. POST JSON a ADMIN_ALERT_WEBHOOK (si está configurado; timeout 5 s;
       Slack/Teams pueden requerir el adaptador {"text": ...} del cuerpo).

    Idempotencia: el envío se RECLAMA con un UPDATE condicional atómico
    (status=ABORTED AND alert_sent_at IS NULL); solo un ejecutor gana el
    reclamo, así que un reintento del task o una doble llamada nunca duplican
    la alerta. Devuelve True si ESTA llamada reclamó y ejecutó el envío;
    False si el job no está ABORTED o la alerta ya se envió.
    """
    claimed = RetrainJob.objects.filter(
        pk=retrain_job_id,
        status=RetrainStatus.ABORTED,
        alert_sent_at__isnull=True,
    ).update(alert_sent_at=timezone.now())
    if claimed == 0:
        logger.info(
            "Alerta %s omitida para %s (no ABORTED o ya enviada).",
            MODEL_DEPLOY_ABORTED_EVENT,
            retrain_job_id,
        )
        return False

    payload: dict[str, object] = {
        "event": MODEL_DEPLOY_ABORTED_EVENT,
        "retrain_job_id": str(retrain_job_id),
        "reason": "F1_GUARD_FAILED",
        "new_f1": new_f1,
        "threshold": threshold,
    }
    # Canal 1: log estructurado (una línea JSON por alerta).
    logger.warning(json.dumps(payload, ensure_ascii=False, default=str))

    job = RetrainJob.objects.get(pk=retrain_job_id)
    channels: list[str] = []
    if settings.ADMIN_ALERT_EMAIL and _send_aborted_email(job=job, payload=payload):
        channels.append("email")
    if settings.ADMIN_ALERT_WEBHOOK and _send_aborted_webhook(payload=payload):
        channels.append("webhook")
    if not channels:
        logger.warning(
            "%s emitido sin canales configurados (ADMIN_ALERT_EMAIL/ADMIN_ALERT_WEBHOOK).",
            MODEL_DEPLOY_ABORTED_EVENT,
        )
    return True


def _send_aborted_email(*, job: RetrainJob, payload: dict[str, object]) -> bool:
    """Canal email: send_mail al operador; fallo SMTP no se propaga."""
    subject = f"[OCPI] Despliegue de modelo abortado (RetrainJob {str(job.pk)[:8]})"
    body = (
        "Se abortó el despliegue del modelo reentrenado por la guardia de F1.\n"
        f"Job: {job.pk}\n"
        f"Motivo: {job.error_message}\n"
        f"F1 nuevo: {payload['new_f1']} (umbral: {payload['threshold']})\n"
        f"Instante: {timezone.now().isoformat()}\n"
        "Acción: revisar Admin -> Re-entrenamiento y los logs con "
        f"event={MODEL_DEPLOY_ABORTED_EVENT}."
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[settings.ADMIN_ALERT_EMAIL],
            fail_silently=False,
        )
        return True
    except Exception:
        logger.warning("%s channel=email job=%s", ALERT_SEND_FAILED_EVENT, job.pk, exc_info=True)
        return False


def _send_aborted_webhook(*, payload: dict[str, object]) -> bool:
    """Canal webhook: POST JSON con timeout corto; fallo de red no se propaga.

    Cuerpo genérico {"event": ...}: para Slack/Teams incoming webhooks puede
    requerirse el adaptador {"text": "..."} — ver DEPLOYMENT §5.2.
    """
    request = urllib.request.Request(
        settings.ADMIN_ALERT_WEBHOOK,
        data=json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=WEBHOOK_TIMEOUT_SECONDS) as response:
            status = int(getattr(response, "status", 0))
        if not 200 <= status < 300:
            logger.warning("%s channel=webhook http=%s", ALERT_SEND_FAILED_EVENT, status)
            return False
        return True
    except Exception:
        logger.warning("%s channel=webhook", ALERT_SEND_FAILED_EVENT, exc_info=True)
        return False
