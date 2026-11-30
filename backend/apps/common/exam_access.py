"""Política ÚNICA de acceso a exámenes por rol.

Todas las vistas de detalle (niza, distintividad, interferencias, poder,
documentos, etc.) deben resolver el examen con `get_exam_for_user`, para que
la regla de visibilidad sea consistente entre apps. Antes cada app tenía su
propia copia (o ninguna), lo que provocaba que el mismo usuario viera
Interferencias y Distintividad pero recibiera 404 en Niza para el mismo
examen.

Política:
  - ADMIN:       403 (no accede a negocio).
  - SUPERVISOR:  todos los exámenes.
  - EXAMINER:    los asignados a él + los huérfanos (assigned_to IS NULL),
                 para que un examen recién importado no sea invisible hasta
                 que un SUPERVISOR lo asigne manualmente.
  - Sin rol / otros roles: 404 (no se filtra información de existencia).

Un EXAMINER recibe 404 tanto si el examen no existe como si existe pero es
ajeno: no debe poder distinguir ambos casos (evita enumeración de
expedientes).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db.models import Q

from apps.common.exceptions import ApiError

if TYPE_CHECKING:
    from apps.exams.models import Exam


# Alias locales: no acoplar este módulo a la app niza ni a accounts.
# Si el proyecto migra a un TextChoices canónico, basta con importarlo aquí.
ROLE_EXAMINER = "EXAMINER"
ROLE_SUPERVISOR = "SUPERVISOR"
ROLE_ADMIN = "ADMIN"


def get_exam_for_user(exam_id: Any, *, user: Any) -> "Exam":
    """Devuelve el examen visible para `user` o lanza ApiError 404/403."""
    from apps.exams.models import Exam

    if user is None or not getattr(user, "is_authenticated", False):
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404)

    role = getattr(user, "role", None)

    if role == ROLE_ADMIN:
        raise ApiError(
            "FORBIDDEN",
            "El rol ADMIN no accede al detalle de exámenes.",
            403,
        )

    qs = Exam.objects.all()

    if role == ROLE_SUPERVISOR:
        pass  # ve todos
    elif role == ROLE_EXAMINER:
        # Asignados a él + huérfanos (sin asignar). Los huérfanos son
        # exámenes importados que aún no tienen dueño; visibles para que
        # el examinador pueda trabajar en ellos sin esperar asignación.
        qs = qs.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    else:
        # Sin rol OCPI reconocido: no filtra información de existencia.
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404)

    try:
        return qs.get(pk=exam_id)
    except Exam.DoesNotExist:
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None
