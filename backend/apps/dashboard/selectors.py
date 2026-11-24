"""Selectores del dashboard: agregación 100% en SQL (annotate/values/aggregate).

RNF1 (p95 de listados) y RNF03 (sin paginación infinita) prohiben materializar
200 000 expedientes en el cliente o en Python: TODAS las métricas se calculan
en el motor de base de datos y solo los cubos agregados (<= 12 + 10 filas)
llegan a la capa de aplicación.

Definiciones del contrato (pactadas con el frontend, ver openapi.yaml):
- ``total_pending``          -> Exam.status ∈ {PENDING, QUEUED} ("En cola o sin iniciar").
- ``total_in_analysis``      -> Exam.status == IN_ANALYSIS (jobs de IA en ejecución).
- ``total_low_confidence``   -> Exam.ai_confidence < 70 (NULL excluido por la lógica
  trivalente de SQL; paridad con el filtro `confidence=low` de GET /exams).
- ``avg_resolution_time_seconds`` -> promedio sobre exámenes RESUELTOS
  (APPROVED/REJECTED/OBSERVED) de (última Decision.timestamp − Exam.created_at);
  0.0 si no hay resueltos.
- ``weekly_series``          -> solicitudes nuevas por semana ISO (filed_at) de las
  últimas 12 semanas (actual incluida), etiqueta "YYYY-Wxx"; si existe actividad
  en la ventana se rellenan las semanas sin datos con 0 (gráfico continuo) y con
  la base vacía la serie es vacía.
- ``by_niza_class``          -> top 10 clases de Niza por número de exámenes
  (count desc, clase asc para desempate estable).
"""

from datetime import date, timedelta
from typing import TypedDict, cast

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, OuterRef, Q, Subquery
from django.db.models.functions import TruncWeek
from django.utils import timezone

from apps.decisions.models import Decision
from apps.exams.models import Exam, ExamStatus

CACHE_KEY = "dashboard:summary:v1"
CACHE_TTL_SECONDS = 60

WEEKS_IN_SERIES = 12
NIZA_CLASS_TOP = 10

RESOLVED_STATUSES: tuple[str, ...] = (
    ExamStatus.APPROVED,
    ExamStatus.REJECTED,
    ExamStatus.OBSERVED,
)

CONFIDENCE_LOW_THRESHOLD = 70.0


class WeekPoint(TypedDict):
    """Cubo semanal del contrato ({week, count})."""

    week: str
    count: int


class NizaClassPoint(TypedDict):
    """Cubo de clase Niza ({niza_class, count})."""

    niza_class: int
    count: int


class DashboardSummaryData(TypedDict):
    """Payload interno (snake_case) que consume el serializador."""

    total_pending: int
    total_in_analysis: int
    total_low_confidence: int
    avg_resolution_time_seconds: float
    weekly_series: list[WeekPoint]
    by_niza_class: list[NizaClassPoint]
    last_updated: str


def _start_of_iso_week(day: date) -> date:
    """Lunes de la semana ISO a la que pertenece `day`."""
    monday = day - timedelta(days=day.weekday())
    return monday


def _week_label(monday: date) -> str:
    """Etiqueta ISO-8601 de semana, p. ej. '2025-W01'."""
    iso_year, iso_week, _ = monday.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def _total_counts() -> dict[str, int]:
    """Conteos de estados/confianza en UNA sola consulta (COUNT FILTER)."""
    totals = Exam.objects.aggregate(
        total_pending=Count(
            "id",
            filter=Q(status__in=(ExamStatus.PENDING, ExamStatus.QUEUED)),
        ),
        total_in_analysis=Count("id", filter=Q(status=ExamStatus.IN_ANALYSIS)),
        total_low_confidence=Count(
            "id",
            # En SQL trivalente `ai_confidence < 70` ya excluye NULL.
            filter=Q(ai_confidence__lt=CONFIDENCE_LOW_THRESHOLD),
        ),
    )
    return {key: int(value) for key, value in totals.items()}


def _avg_resolution_time_seconds() -> float:
    """Promedio (segundos) entre la creación del expediente y su decisión final.

    La diferencia de datetimes se resuelve en SQL como DurationField (portable
    entre SQLite y PostgreSQL) y AVG ignora los NULL de expedientes resueltos
    sembrados sin decisión; la conversión a segundos es sobre el único valor
    agregado, nunca fila a fila.
    """
    resolved_at = Subquery(
        Decision.objects.filter(exam_id=OuterRef("pk"))
        .order_by("-timestamp")
        .values("timestamp")[:1]
    )
    resolved = Exam.objects.filter(status__in=RESOLVED_STATUSES).annotate(
        resolved_at=resolved_at,
    )
    rows = resolved.annotate(
        resolution=ExpressionWrapper(
            F("resolved_at") - F("created_at"), output_field=DurationField()
        ),
    )
    avg = rows.aggregate(avg_duration=Avg("resolution"))["avg_duration"]
    if avg is None:
        return 0.0
    duration = cast(timedelta, avg)
    return round(duration.total_seconds(), 1)


def _weekly_series() -> list[WeekPoint]:
    """Serie semanal de solicitudes nuevas (filed_at) de las últimas 12 semanas."""
    today = timezone.localdate()
    current_monday = _start_of_iso_week(today)
    window_start = current_monday - timedelta(weeks=WEEKS_IN_SERIES - 1)

    grouped = (
        Exam.objects.filter(filed_at__gte=window_start)
        .annotate(week=TruncWeek("filed_at"))
        .values("week")
        .annotate(count=Count("id"))
        .order_by("week")
    )
    counts = {row["week"]: int(row["count"]) for row in grouped}
    if not counts:
        return []

    series: list[WeekPoint] = []
    for offset in range(WEEKS_IN_SERIES):
        monday = window_start + timedelta(weeks=offset)
        series.append({"week": _week_label(monday), "count": counts.get(monday, 0)})
    return series


def _by_niza_class() -> list[NizaClassPoint]:
    """Top 10 clases de Niza por número de exámenes."""
    grouped = (
        Exam.objects.values("niza_class")
        .annotate(count=Count("id"))
        .order_by("-count", "niza_class")[:NIZA_CLASS_TOP]
    )
    return [{"niza_class": int(row["niza_class"]), "count": int(row["count"])} for row in grouped]


def get_dashboard_summary_data() -> DashboardSummaryData:
    """Construye el resumen completo del panel sin traer registros a Python.

    Ejecuta 4 consultas agregadas (conteos, promedio de resolución, serie
    semanal y top de clases); el costo es O(índices), no O(n).
    """
    counts = _total_counts()
    return DashboardSummaryData(
        total_pending=counts["total_pending"],
        total_in_analysis=counts["total_in_analysis"],
        total_low_confidence=counts["total_low_confidence"],
        avg_resolution_time_seconds=_avg_resolution_time_seconds(),
        weekly_series=_weekly_series(),
        by_niza_class=_by_niza_class(),
        last_updated=timezone.now().isoformat(),
    )
