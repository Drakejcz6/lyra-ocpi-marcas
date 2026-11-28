from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Configuración de la app accounts."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "Cuentas y roles"
