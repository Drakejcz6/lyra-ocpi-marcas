"""Admin de trademarks."""

from django.contrib import admin

from apps.trademarks.models import ReferenceTrademark


@admin.register(ReferenceTrademark)
class ReferenceTrademarkAdmin(admin.ModelAdmin):
    """Registro de referencia con búsqueda por denominación/titular."""

    list_display = ("name", "holder", "niza_class", "source", "registration_number")
    list_filter = ("source", "niza_class")
    search_fields = ("name", "holder", "registration_number")
