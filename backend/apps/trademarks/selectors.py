"""Selectores de marcas de referencia."""

from django.db.models import Q, QuerySet

from apps.trademarks.models import ReferenceTrademark


def list_reference_terms(q: str = "") -> QuerySet[ReferenceTrademark]:
    """Marcas de referencia ordenadas por denominación.

    Si `q` no está vacío, filtra con icontains sobre `name` y `holder`.
    """
    queryset = ReferenceTrademark.objects.all()
    if q:
        queryset = queryset.filter(Q(name__icontains=q) | Q(holder__icontains=q))
    return queryset.order_by("name")
