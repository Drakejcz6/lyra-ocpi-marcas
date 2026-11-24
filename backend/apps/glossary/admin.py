"""Admin de glossary."""

from django.contrib import admin

from apps.glossary.models import NizaGlossaryItem


@admin.register(NizaGlossaryItem)
class NizaGlossaryItemAdmin(admin.ModelAdmin):
    """Gestión del glosario de Niza (carga/edición de términos)."""

    list_display = ("term", "niza_class", "class_description", "synonyms_count")
    list_filter = ("niza_class",)
    search_fields = ("term", "class_description", "search_text")

    @admin.display(description="Sinónimos")
    def synonyms_count(self, obj: NizaGlossaryItem) -> int:
        """Cantidad de sinónimos registrados para el término."""
        return len(obj.synonyms) if isinstance(obj.synonyms, list) else 0
