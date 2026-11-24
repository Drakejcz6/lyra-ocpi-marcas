"""Permisos de feedback (reexporta el catálogo común por rol)."""

from apps.common.permissions import IsAdmin, IsExaminerOrAbove, IsSupervisorOrAdmin

__all__ = ["IsAdmin", "IsExaminerOrAbove", "IsSupervisorOrAdmin"]
