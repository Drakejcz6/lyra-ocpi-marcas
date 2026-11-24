from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Configuración de la app dashboard."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"
    verbose_name = "Panel del examinador (agregaciones)"

    def ready(self) -> None:
        """Conecta la señal de invalidación de cache al ciclo de vida de Exam."""
        from apps.dashboard import signals  # noqa: F401  (registro de receivers)
