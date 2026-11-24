from django.apps import AppConfig


class CommonConfig(AppConfig):
    """Configuración de la app transversal common."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.common"
    verbose_name = "Utilidades comunes OCPI"
