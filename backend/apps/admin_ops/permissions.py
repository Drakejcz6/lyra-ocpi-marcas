"""Permisos de admin_ops (reexportación de common)."""

from rest_framework.permissions import IsAuthenticated  # noqa: F401

from apps.common.permissions import IsAdmin, IsSupervisorOrAdmin  # noqa: F401
