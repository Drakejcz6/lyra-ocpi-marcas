from django.apps import AppConfig


class GlossaryConfig(AppConfig):
    """Configuración de la app glossary."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.glossary"
    verbose_name = "Glosario de Niza"
