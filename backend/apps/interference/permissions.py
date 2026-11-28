"""Permisos de la app interference (reexport de los permisos comunes)."""

from apps.common.permissions import IsAdmin, IsExaminerOrAbove, IsSupervisorOrAdmin

__all__ = ("IsAdmin", "IsExaminerOrAbove", "IsSupervisorOrAdmin")
