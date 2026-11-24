"""Permisos por rol del sistema OCPI.

Roles (contrato del frontend): EXAMINER | SUPERVISOR | ADMIN.
Las apps pueden reexportar estas clases en su propio permissions.py.
"""

from typing import TYPE_CHECKING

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
