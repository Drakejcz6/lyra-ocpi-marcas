"""Admin de la distintividad."""

from django.contrib import admin

from apps.distinctiveness.models import DistinctivenessResult


@admin.register(DistinctivenessResult)
class DistinctivenessResultAdmin(admin.ModelAdmin):
    """Gestión de los resultados de distintividad."""

    list_display = (
        "exam",
        "level",
        "is_generic",
        "is_descriptive",
        "is_lacking",
        "confidence",
        "updated_at",
    )
    list_filter = ("level", "is_generic", "is_descriptive", "is_lacking")
    search_fields = ("exam__file_number", "explanation")
