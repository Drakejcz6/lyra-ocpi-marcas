"""Permisos de batch (reexportación de common)."""

from rest_framework.permissions import IsAuthenticated  # noqa: F401

from apps.common.permissions import (  # noqa: F401
    IsAdmin,
    IsExaminerOrAbove,
    IsExaminerOrSupervisor,
    IsSupervisorOrAdmin,
)
