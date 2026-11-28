"""Permisos de auditoría (solo lectura)."""

from rest_framework.permissions import IsAuthenticated  # noqa: F401

from apps.common.permissions import IsAdmin  # noqa: F401
