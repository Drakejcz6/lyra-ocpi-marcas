"""Admin del dictamen: borrador vivo e historial de revisiones (hallazgo P2.11)."""

from django.contrib import admin

from apps.dictamen.models import DraftDictamen, DraftDictamenRevision


@admin.register(DraftDictamen)
class DraftDictamenAdmin(admin.ModelAdmin):
    """Gestión de borradores de dictamen."""

    list_display = (
        "exam",
        "version",
        "recommendation",
        "confidence",
        "generated_by",
        "is_frozen",
        "generated_at",
        "edited_by",
    )
    list_filter = ("recommendation", "generated_by", "is_frozen")
    search_fields = ("exam__file_number", "conclusion", "analysis")
    readonly_fields = ("generated_at", "created_at", "updated_at", "is_frozen")


@admin.register(DraftDictamenRevision)
class DraftDictamenRevisionAdmin(admin.ModelAdmin):
    """Historial INMUTABLE de versiones del borrador (trazabilidad legal).

    Solo lectura: las revisiones se archivan desde los servicios
    (`_snapshot_revision`); el historial del dictamen emitido no debe poder
    alterarse desde la administración.
    """

    list_display = (
        "exam",
        "version",
        "origin",
        "recommendation",
        "confidence",
        "edited_by",
        "created_at",
    )
    list_filter = ("origin", "recommendation")
    search_fields = ("exam__file_number", "conclusion", "analysis")
    readonly_fields = (
        "exam",
        "version",
        "conclusion",
        "legal_basis",
        "analysis",
        "recommendation",
        "confidence",
        "origin",
        "edited_by",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request) -> bool:  # type: ignore[no-untyped-def]
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False
