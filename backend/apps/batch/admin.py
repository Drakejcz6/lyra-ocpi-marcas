"""Admin de batch."""

from django.contrib import admin

from apps.batch.models import BatchJob


@admin.register(BatchJob)
class BatchJobAdmin(admin.ModelAdmin):
    """Histórico de lotes con contadores y responsable."""

    list_display = (
        "pk",
        "status",
        "total_files",
        "processed_files",
        "failed_files",
        "created_by",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("pk", "created_by__username")
    readonly_fields = ("created_at", "updated_at", "finished_at")
