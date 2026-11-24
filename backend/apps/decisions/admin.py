"""Admin de decisions."""

from django.contrib import admin

from apps.decisions.models import Decision


@admin.register(Decision)
class DecisionAdmin(admin.ModelAdmin):
    """Decisiones con filtros por tipo y trazabilidad de usuario."""

    list_display = ("exam", "decision", "user", "timestamp", "ip_address")
    list_filter = ("decision",)
    list_select_related = ("exam", "user")
    search_fields = ("exam__file_number", "exam__trademark_name", "user__username")
    date_hierarchy = "timestamp"
