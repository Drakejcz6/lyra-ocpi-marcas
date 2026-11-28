"""Permisos específicos del módulo de Niza.

Regla de negocio OCPI: el dictamen de Niza solo es visible por:
  - el EXAMINER asignado al examen,
  - el SUPERVISOR (jefe de marcas).
ADMIN NO accede a negocio: gestiona el sistema, no expedientes.
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

ROLE_EXAMINER = "EXAMINER"
ROLE_SUPERVISOR = "SUPERVISOR"

_FORBIDDEN_MSG = "No tiene permisos para ver este dictamen de Niza."

# Ajustar si Exam usa otro nombre de campo para el examinador asignado.
EXAM_EXAMINER_FIELD = "assigned_to"


class CanViewNizaValidation(BasePermission):
    """Lectura del dictamen: solo examinador asignado o supervisor.

    `has_permission` filtra por rol (EXAMINER/SUPERVISOR). `has_object_permission`
    exige que el EXAMINER sea el asignado al examen. SUPERVISOR ve todos.
    """

    message = _FORBIDDEN_MSG

    def has_permission(self, request, view) -> bool:  # type: ignore[override]
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in (ROLE_EXAMINER, ROLE_SUPERVISOR)
        )

    def has_object_permission(self, request, view, obj) -> bool:  # type: ignore[override]
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == ROLE_SUPERVISOR:
            return True
        examiner_id = getattr(obj, f"{EXAM_EXAMINER_FIELD}_id", None)
        return examiner_id is not None and examiner_id == user.id
