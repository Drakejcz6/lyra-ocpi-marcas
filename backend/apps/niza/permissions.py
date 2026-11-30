"""Permisos específicos del módulo de Niza.

Regla de negocio OCPI (actualizada):

  - EXAMINER: ve los exámenes asignados a él **y** los huérfanos
    (`assigned_to IS NULL`). Los huérfanos son exámenes importados que aún
    no tienen dueño; deben ser visibles para que un examinador pueda
    trabajar en ellos sin esperar a que un SUPERVISOR los asigne.
    Coherente con la política única de `apps.common.exam_access`.
  - SUPERVISOR (jefe de marcas): ve todos.
  - ADMIN: NO accede a negocio. El 403 lo lanza `exam_access.get_exam_for_user`
    con mensaje explícito ("El rol ADMIN no accede al detalle de exámenes"),
    ANTES de llegar a esta permission.

`has_permission` solo filtra por rol. La pertenencia al examen concreto se
verifica en `has_object_permission`, que se ejecuta en la vista tras
resolver el examen con `get_exam_or_404(...)`.
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

ROLE_EXAMINER = "EXAMINER"
ROLE_SUPERVISOR = "SUPERVISOR"

_FORBIDDEN_MSG = "No tiene permisos para ver este dictamen de Niza."

# Ajustar si Exam usa otro nombre de campo para el examinador asignado.
EXAM_EXAMINER_FIELD = "assigned_to"


class CanViewNizaValidation(BasePermission):
    """Lectura del dictamen: solo examinador (asignado o huérfano) o supervisor.

    `has_permission` filtra por rol (EXAMINER/SUPERVISOR). `has_object_permission`
    exige que el EXAMINER sea el asignado al examen o que el examen sea
    huérfano. SUPERVISOR ve todos.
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
        role = getattr(user, "role", None)
        if role == ROLE_SUPERVISOR:
            return True
        if role != ROLE_EXAMINER:
            # ADMIN y otros roles: no acceden a negocio.
            return False
        examiner_id = getattr(obj, f"{EXAM_EXAMINER_FIELD}_id", None)
        # EXAMINER: ve los asignados a él + los huérfanos (assigned_to IS NULL).
        # Coherente con apps.common.exam_access.get_exam_for_user.
        return examiner_id is None or examiner_id == user.id
