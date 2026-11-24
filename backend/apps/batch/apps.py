from django.apps import AppConfig


class BatchConfig(AppConfig):
    """Configuración de la app batch."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.batch"
    verbose_name = "Procesamiento por lotes"
