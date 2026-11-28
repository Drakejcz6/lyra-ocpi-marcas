from django.apps import AppConfig


class AiEngineConfig(AppConfig):
    """Configuración de la app ai_engine (sin modelos)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ai_engine"
    verbose_name = "Motor de IA"
