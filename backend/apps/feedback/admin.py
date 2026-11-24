"""Admin de feedback."""

from django.contrib import admin

from apps.feedback.models import Feedback


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    """Feedback con filtro por uso en entrenamiento (regla 3)."""

    list_display = (
        "exam",
        "decision_type",
        "used_in_training",
        "training_batch_id",
        "created_at",
    )
    list_filter = ("decision_type", "used_in_training")
    list_select_related = ("exam",)
    search_fields = ("exam__file_number", "exam__trademark_name")
