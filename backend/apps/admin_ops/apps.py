from django.apps import AppConfig


class AdminOpsConfig(AppConfig):
    """Configuración de la app admin_ops."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.admin_ops"
    verbose_name = "Operaciones administrativas"
