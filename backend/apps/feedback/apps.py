from django.apps import AppConfig


class FeedbackConfig(AppConfig):
    """Configuración de la app feedback."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.feedback"
    verbose_name = "Feedback de aprendizaje activo"
