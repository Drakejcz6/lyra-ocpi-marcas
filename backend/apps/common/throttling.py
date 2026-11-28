"""Throttling transversal de la API (límites y justificación: README §16.1).

Los scopes (`login`, `refresh`, `batch`, `retrain`, `rollback`, `jobs`) se
aplican por vista con `ScopedRateThrottle` de DRF; `anon`/`user` son los
globales. Este módulo solo agrega la variante por método HTTP que exige el
despachador `/batch` (una ruta, dos métodos).
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView


class MethodScopedRateThrottle(ScopedRateThrottle):
    """`ScopedRateThrottle` cuyo scope depende del método HTTP.

    Necesario en vistas despachadoras que comparten ruta con dos verbos
    (`BatchCollectionView`: POST crea lote, GET lista el histórico): el POST
    consume el scope de negocio (`batch`, 5/h) mientras el GET de lectura NO
    debe agotar la cuota de subida (el listado del panel de lotes respondería
    429 tras unas navegaciones). La vista declara el mapa:

        throttle_scope_map = {"POST": "batch", "GET": ""}

    Un método sin entrada (o con scope vacío) NO aplica límite scoped: se
    permite la petición (los límites globales anon/user quedan fuera porque
    `throttle_classes` sustituye los defaults de la vista).
    """

    def allow_request(self, request: Request, view: APIView) -> bool:
        scope_map: dict[str, str] = getattr(view, "throttle_scope_map", None) or {}
        self.scope = scope_map.get(request.method.upper(), getattr(view, "throttle_scope", None))
        if not self.scope:
            return True  # método de lectura sin cuota scoped
        return bool(super().allow_request(request, view))
