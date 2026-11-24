from django.apps import AppConfig


class TrademarksConfig(AppConfig):
    """Configuración de la app trademarks.

    Sin endpoints REST: esta app solo alimenta el registro histórico de
    marcas de referencia que el motor real de IA consultará; no se registra
    ningún urls.py en config/urls.py por diseño.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.trademarks"
    verbose_name = "Marcas de referencia"
