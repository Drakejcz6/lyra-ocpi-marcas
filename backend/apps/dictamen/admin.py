"""Admin del dictamen."""

from django.contrib import admin

from apps.dictamen.models import DraftDictamen


@admin.register(DraftDictamen)
class DraftDictamenAdmin(admin.ModelAdmin):
    """Gestión de borradores de dictamen."""

    list_display = (
        "exam",
        "version",
        "recommendation",
        "confidence",
        "generated_by",
        "generated_at",
        "edited_by",
    )
    list_filter = ("recommendation", "generated_by")
    search_fields = ("exam__file_number", "conclusion", "analysis")
    readonly_fields = ("generated_at", "created_at", "updated_at")
