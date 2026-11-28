"""Vistas de glossary: búsqueda incremental del glosario de Niza."""

from django.db.models import QuerySet
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.common.permissions import IsExaminerOrSupervisor
from apps.glossary.models import NizaGlossaryItem
from apps.glossary.selectors import search_terms
from apps.glossary.serializers import NizaGlossaryItemSerializer

SEARCH_LIMIT = 50


class GlossarySearchView(generics.ListAPIView):
    """GET /glossary/niza?q= -> NizaGlossaryItem[] (máximo 50, sin paginar).

    Negocio: ADMIN queda fuera. Si ADMIN necesita el glosario como
    herramienta de consulta, cambiar a `IsExaminerOrAbove`.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = None
    serializer_class = NizaGlossaryItemSerializer

    def get_queryset(self) -> QuerySet[NizaGlossaryItem]:
        q = self.request.query_params.get("q", "")
        return search_terms(q)[:SEARCH_LIMIT]
