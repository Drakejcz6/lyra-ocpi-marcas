"""Serializadores del dashboard (contrato exacto de GET /dashboard/summary)."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.dashboard.selectors import DashboardSummaryData


class DashboardWeeklyPointSerializer(serializers.Serializer):
    """Punto de la serie semanal: {week, count} (claves literales del contrato)."""

    week = serializers.CharField(help_text="Semana ISO-8601, p. ej. '2025-W01'.")
    count = serializers.IntegerField(help_text="Solicitudes presentadas esa semana.")


# La clave reservada JSON "class" no puede escribirse con sintaxis de clase de
# Python; `type(...)` sí acepta atributos con nombres reservados.
DashboardNizaClassPointSerializer = type(
    "DashboardNizaClassPointSerializer",
    (serializers.Serializer,),
    {
        "class": serializers.IntegerField(help_text="Clase de Niza (1-45)."),
        "count": serializers.IntegerField(),
    },
)


class DashboardSummarySerializer(serializers.Serializer):
    """Resumen del panel: 4 métricas + serie semanal + top de clases Niza.

    Los campos son snake_case; el renderer camelCase del proyecto emite las
    claves del contrato (totalPending, weeklySeries, ...). Las listas internas
    usan claves literales ("week"/"count" y "class"/"count") sin guiones bajos,
    por lo que atraviesan el renderer intactas.
    """

    total_pending = serializers.IntegerField(min_value=0)
    total_in_analysis = serializers.IntegerField(min_value=0)
    total_low_confidence = serializers.IntegerField(min_value=0)
    avg_resolution_time_seconds = serializers.FloatField(min_value=0.0)
    weekly_series = serializers.SerializerMethodField()
    by_niza_class = serializers.SerializerMethodField()
    last_updated = serializers.CharField(read_only=True)

    @extend_schema_field(DashboardWeeklyPointSerializer(many=True))
    def get_weekly_series(self, obj: DashboardSummaryData) -> list[dict[str, Any]]:
        """[{week: '2025-W01', count: int}] (últimas 12 semanas)."""
        return [{"week": point["week"], "count": point["count"]} for point in obj["weekly_series"]]

    @extend_schema_field(DashboardNizaClassPointSerializer(many=True))
    def get_by_niza_class(self, obj: DashboardSummaryData) -> list[dict[str, Any]]:
        """[{class: int, count: int}] (top 10; 'class' es clave reservada del JSON)."""
        return [
            {"class": point["niza_class"], "count": point["count"]}
            for point in obj["by_niza_class"]
        ]


class DashboardSummaryEnvelopeSerializer(serializers.Serializer):
    """Sobre de respuesta del dashboard: {data: DashboardSummary}."""

    data = DashboardSummarySerializer()
