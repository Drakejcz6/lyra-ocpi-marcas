"""Admin de admin_ops."""

from django.contrib import admin

from apps.admin_ops.models import RetrainJob


@admin.register(RetrainJob)
class RetrainJobAdmin(admin.ModelAdmin):
    """Histórico de re-entrenamientos (solo lectura operativa)."""

    list_display = (
        "pk",
        "trigger",
        "status",
        "progress",
        "model_version",
        "started_at",
        "finished_at",
    )
    list_filter = ("trigger", "status")
    search_fields = ("reason", "error_message", "model_version__version")
    readonly_fields = ("created_at", "updated_at")
