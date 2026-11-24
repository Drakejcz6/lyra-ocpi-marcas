"""Paginación DRF compatible con el contrato del frontend (Paginated<T>).

El frontend envía `page` y `pageSize` (camelCase); DRF devuelve
{count, next, previous, results}.
"""

from rest_framework.pagination import PageNumberPagination


class DefaultPagination(PageNumberPagination):
    """Paginación estándar del sistema OCPI."""

    page_size = 20
    page_size_query_param = "pageSize"
    max_page_size = 200
