"""Permisos de la app distinctiveness (reexport de los permisos comunes)."""

from apps.common.permissions import IsAdmin, IsExaminerOrAbove, IsSupervisorOrAdmin

__all__ = ("IsAdmin", "IsExaminerOrAbove", "IsSupervisorOrAdmin")
