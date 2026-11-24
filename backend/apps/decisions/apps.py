from django.apps import AppConfig


class DecisionsConfig(AppConfig):
    """Configuración de la app decisions."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.decisions"
    verbose_name = "Decisiones humanas"
