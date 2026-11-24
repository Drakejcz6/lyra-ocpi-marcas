"""Servicios de admin_ops: creación de jobs de re-entrenamiento y métricas de monitoreo.

`build_monitoring_metrics` construye el contrato `MonitoringMetrics` del
frontend (claves snake_case: el renderer las cameliza automáticamente). Los
modelos de apps paralelas (exams/decisions/interference) se importan de forma
diferida para no acoplar el arranque al orden de creación de las apps.

Concurrencia (hallazgo doble trigger): el re-entrenamiento es GLOBAL (nunca
dos en paralelo). Se protege con candado lógico SETNX `retrain` (TTL 2 h)
adquirido en la creación del job y liberado por la tarea Celery al terminar,
más una restricción parcial UNIQUE sobre status=RUNNING a nivel de BD.
"""

import logging
from datetime import date, datetime, time

from django.db import transaction
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.common.exceptions import business_conflict
from apps.common.jobs import register_job
from apps.common.locks import acquire_lock, release_lock
from apps.model_registry.models import ModelVersion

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


def _avg_processing_days(exams) -> float:
    """Promedio de días entre created_at y last_analysis_at (1 decimal)."""
    deltas: list[int] = []
    for last, created in exams.filter(last_analysis_at__isnull=False).values_list(
        "last_analysis_at", "created_at"
    ):
        deltas.append((last - created).days)
    return round(sum(deltas) / len(deltas), 1) if deltas else 0.0


def _interferences_per_exam(exams, interference_model) -> float:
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
