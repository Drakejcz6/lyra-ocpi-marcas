from django.apps import AppConfig


class ModelRegistryConfig(AppConfig):
    """Configuración de la app model_registry."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.model_registry"
    verbose_name = "Versiones del modelo de IA"
