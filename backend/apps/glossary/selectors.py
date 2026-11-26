"""Selectores de glossary: búsqueda de términos de Niza."""

from django.db.models import QuerySet

from apps.glossary.models import NizaGlossaryItem, fold_text


def search_terms(q: str) -> QuerySet[NizaGlossaryItem]:
    """Filtra por el texto denormalizado (term + descripción + sinónimos).

    La consulta se plega (sin acentos, minúsculas) para que 'cafe' encuentre
    'Café'. Con `q` vacío devuelve todos los términos ordenados alfabéticamente;
    el límite de resultados se aplica en la vista.
    """
    needle = fold_text(q or "").strip()
    qs = NizaGlossaryItem.objects.all()
    if needle:
        qs = qs.filter(search_text__icontains=needle)
    return qs.order_by("term")
