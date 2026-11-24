from django.apps import AppConfig


class AuditConfig(AppConfig):
    """Configuración de la app audit."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    verbose_name = "Auditoría"
