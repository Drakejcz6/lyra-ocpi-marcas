"""Admin de interferencias."""

from django.contrib import admin

from apps.interference.models import Interference


@admin.register(Interference)
class InterferenceAdmin(admin.ModelAdmin):
    """Gestión de interferencias persistidas por el análisis."""

    list_display = (
        "trademark_name",
        "holder",
        "niza_class",
        "score",
        "source",
        "orden",
        "exam",
    )
    list_filter = ("source",)
    search_fields = (
        "trademark_name",
        "holder",
        "registration_number",
        "exam__file_number",
    )
    ordering = ("-score",)
