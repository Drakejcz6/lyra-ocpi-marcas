"""Permisos por rol del sistema OCPI.

Roles (contrato del frontend): EXAMINER | SUPERVISOR | ADMIN.
Las apps pueden reexportar estas clases en su propio permissions.py.
"""

import hmac
from typing import TYPE_CHECKING

from django.conf import settings
from rest_framework.permissions import BasePermission

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request
    from rest_framework.views import APIView

ROLE_EXAMINER = "EXAMINER"
ROLE_SUPERVISOR = "SUPERVISOR"
ROLE_ADMIN = "ADMIN"

_FORBIDDEN_MSG = "No tiene permisos para realizar esta acción."


class IsAdmin(BasePermission):
    """Permite solo al rol ADMIN (re-entrenamiento, rollback, usuarios, auditoría)."""

    message = _FORBIDDEN_MSG

    def has_permission(self, request: "Request", view: "APIView") -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role == ROLE_ADMIN)


class IsSupervisorOrAdmin(BasePermission):
    """Permite a SUPERVISOR y ADMIN (monitoreo, versiones del modelo en lectura)."""

    message = _FORBIDDEN_MSG

    def has_permission(self, request: "Request", view: "APIView") -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role in (ROLE_SUPERVISOR, ROLE_ADMIN))


class IsExaminerOrAbove(BasePermission):
    """Permite a cualquier rol del sistema (EXAMINER, SUPERVISOR, ADMIN)."""

    message = _FORBIDDEN_MSG

    def has_permission(self, request: "Request", view: "APIView") -> bool:
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.role in (ROLE_EXAMINER, ROLE_SUPERVISOR, ROLE_ADMIN)
        )


class IsAdminOrInternalHealthToken(BasePermission):
    """GET /health/full (hallazgo P2.10): ADMIN autenticado o red interna.

    Los nodos de monitoreo de la intranet (Prometheus/Zabbix) no tienen usuario
    JWT: nginx les inyecta el header `X-Internal-Health-Token` (secreto
    compartido `HEALTH_INTERNAL_TOKEN`) al hacer proxy_pass. Comparación en
    tiempo constante (`hmac.compare_digest`) para no abrir un oráculo de
    timing sobre el token. Sin token configurado, queda solo la vía ADMIN.
    """

    message = _FORBIDDEN_MSG

    def has_permission(self, request: "Request", view: "APIView") -> bool:
        expected = getattr(settings, "HEALTH_INTERNAL_TOKEN", "")
        provided = request.headers.get("X-Internal-Health-Token", "")
        if expected and provided and hmac.compare_digest(provided.encode(), expected.encode()):
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.role == ROLE_ADMIN)


class IsExaminerOrSupervisor(BasePermission):
    """Permite solo a roles de negocio (EXAMINER, SUPERVISOR).

    ADMIN queda fuera: gestiona el sistema, no los expedientes. Si en el
    futuro hace falta que ADMIN "audite", debe leer el AuditLog, no la
    tabla de negocio.
    """

    message = _FORBIDDEN_MSG

    def has_permission(self, request: "Request", view: "APIView") -> bool:
        user = request.user
        return bool(
            user and user.is_authenticated and user.role in (ROLE_EXAMINER, ROLE_SUPERVISOR)
        )
