"""Admin de model_registry."""

from django.contrib import admin

from apps.model_registry.models import ModelVersion


@admin.register(ModelVersion)
class ModelVersionAdmin(admin.ModelAdmin):
    """Gestión de versiones del modelo (activar desde el servicio, no desde aquí)."""

    list_display = ("version", "status", "trained_at", "trained_by", "f1_display")
    list_filter = ("status",)
    search_fields = ("version", "notes")
    readonly_fields = ("trained_at", "created_at", "updated_at")

    @admin.display(description="F1")
    def f1_display(self, obj: ModelVersion) -> str:
        """Muestra el F1 de las métricas (— si aún no tiene)."""
        f1 = obj.metrics.get("f1") if obj.metrics else None
        return str(f1) if f1 is not None else "—"
