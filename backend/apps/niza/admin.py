"""Admin de la validación de Niza."""

from django.contrib import admin

from apps.niza.models import NiceEdition, NizaValidation, NizaValidationItem


@admin.register(NiceEdition)
class NiceEditionAdmin(admin.ModelAdmin):
    list_display = ("year", "effective_from", "is_current")
    list_filter = ("is_current",)
    ordering = ("-year",)


class NizaValidationItemInline(admin.TabularInline):
    model = NizaValidationItem
    extra = 0
    can_delete = False
    fields = (
        "term",
        "current_class",
        "suggested_class",
        "match_type",
        "confidence",
        "is_valid",
        "human_suggested_class",
        "human_observation",
    )
    readonly_fields = (
        "term",
        "current_class",
        "suggested_class",
        "match_type",
        "confidence",
        "is_valid",
    )
    show_change_link = True


@admin.register(NizaValidation)
class NizaValidationAdmin(admin.ModelAdmin):
    list_display = (
        "exam",
        "run_number",
        "status",
        "edition",
        "overall_confidence",
        "created_at",
    )
    list_filter = ("status", "edition")
    search_fields = ("exam__file_number", "summary")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "created_at"
    raw_id_fields = ("exam", "reviewed_by")
    inlines = [NizaValidationItemInline]


@admin.register(NizaValidationItem)
class NizaValidationItemAdmin(admin.ModelAdmin):
    """Vista de solo lectura para auditoría de ítems (la edición va por API)."""

    list_display = (
        "validation",
        "term",
        "current_class",
        "suggested_class",
        "confidence",
        "is_valid",
    )
    list_filter = ("is_valid", "match_type")
    search_fields = ("term",)
    raw_id_fields = ("validation",)
    readonly_fields = (
        "term",
        "current_class",
        "suggested_class",
        "match_type",
        "confidence",
        "is_valid",
        "observation",
    )
