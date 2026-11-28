from django.apps import AppConfig


class ExamsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.exams"
    verbose_name = "Exámenes de marcas"

    def ready(self) -> None:
        # Registra los @receiver de apps/exams/signals.py. Sin esto, el
        # signal de phonetic_key no se dispara.
        from apps.exams import signals  # noqa: F401
