"""Vistas de glossary: búsqueda incremental del glosario de Niza."""

from django.db.models import QuerySet
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.glossary.models import NizaGlossaryItem
from apps.glossary.selectors import search_terms
from apps.glossary.serializers import NizaGlossaryItemSerializer

SEARCH_LIMIT = 50


class GlossarySearchView(generics.ListAPIView):
    """GET /glossary/niza?q= -> NizaGlossaryItem[] (máximo 50, sin paginar)."""

    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = NizaGlossaryItemSerializer

    def get_queryset(self) -> QuerySet[NizaGlossaryItem]:
        """Resultados de búsqueda limitados a SEARCH_LIMIT elementos."""
        q = self.request.query_params.get("q", "")
        return search_terms(q)[:SEARCH_LIMIT]
