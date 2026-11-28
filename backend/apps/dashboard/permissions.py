"""Permisos del dashboard (reexporta el permiso por rol del contrato)."""

from apps.common.permissions import IsExaminerOrSupervisor  # reexport público

__all__ = ["IsExaminerOrSupervisor"]
