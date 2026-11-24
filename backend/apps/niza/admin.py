"""Admin de la validación de Niza."""

from django.contrib import admin

from apps.niza.models import NizaValidation


@admin.register(NizaValidation)
class NizaValidationAdmin(admin.ModelAdmin):
    """Gestión de las validaciones de Niza."""

    list_display = ("exam", "overall_confidence", "created_at", "updated_at")
    search_fields = ("exam__file_number", "summary")
