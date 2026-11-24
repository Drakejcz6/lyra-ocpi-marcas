from django.apps import AppConfig


class ExamsConfig(AppConfig):
    """Configuración de la app exams."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.exams"
    verbose_name = "Exámenes de marcas"
