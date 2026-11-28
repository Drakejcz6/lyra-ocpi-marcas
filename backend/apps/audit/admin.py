"""Admin de auditoría (solo lectura)."""

from django.contrib import admin

from apps.audit.models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    """Inspector de eventos sin edición (cadena de hash inmutable)."""

    list_display = ("timestamp", "action", "resource_type", "resource_id", "actor", "ip_address")
    list_filter = ("action", "resource_type")
    search_fields = ("resource_id", "target", "actor__username")
    readonly_fields = [f.name for f in AuditEvent._meta.get_fields()]

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False
