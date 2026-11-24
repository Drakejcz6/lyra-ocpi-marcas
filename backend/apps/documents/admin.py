"""Admin de la validación de poder."""

from django.contrib import admin

from apps.documents.models import PowerValidation


@admin.register(PowerValidation)
class PowerValidationAdmin(admin.ModelAdmin):
    """Gestión de las validaciones de poder."""

    list_display = (
        "exam",
        "document_name",
        "ocr_confidence",
        "has_error",
        "updated_at",
    )
    search_fields = ("exam__file_number", "document_name", "ocr_text")
