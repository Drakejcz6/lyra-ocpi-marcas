"""Selectores de cuentas: consultas complejas encapsuladas."""

from django.db.models import Q, QuerySet

from apps.accounts.models import User


def list_users(*, search: str = "") -> QuerySet[User]:
    """Usuarios filtrados por término libre (username/email/nombre)."""
    qs = User.objects.all()
    if search:
        qs = qs.filter(
            Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
        )
    return qs.order_by("username")
