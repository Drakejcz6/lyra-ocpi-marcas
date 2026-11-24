"""Servicios del dashboard: cache Redis 60 s + invalidación por eventos.

La lógica de agregación vive en ``selectors.py``; aquí solo se orquesta la
cache (Redis en producción, LocMem en dev/test) con la key de contrato
``dashboard:summary:v1`` y el TTL de 60 s, y se expone la invalidación que
consumen la señal ``post_save`` de ``Exam`` y la tarea ``run_analysis``.
"""

from typing import Final, cast

from django.core.cache import cache

from apps.dashboard.selectors import (
    CACHE_KEY,
    CACHE_TTL_SECONDS,
    DashboardSummaryData,
    get_dashboard_summary_data,
)

CACHE_TTL: Final[int] = CACHE_TTL_SECONDS


def get_dashboard_summary() -> DashboardSummaryData:
    """Devuelve el resumen cacheado (60 s) o lo recalcula en SQL y lo guarda."""
    payload = cast("DashboardSummaryData | None", cache.get(CACHE_KEY))
    if payload is not None:
        return payload
    fresh = get_dashboard_summary_data()
    cache.set(CACHE_KEY, fresh, CACHE_TTL)
    return fresh


def invalidate_dashboard_cache() -> None:
    """Borra el resumen cacheado (señal post_save de Exam y fin de run_analysis)."""
    cache.delete(CACHE_KEY)
