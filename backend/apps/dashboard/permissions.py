"""Permisos del dashboard (reexporta el permiso por rol del contrato)."""

from apps.common.permissions import IsExaminerOrAbove  # reexport público

__all__ = ["IsExaminerOrAbove"]
