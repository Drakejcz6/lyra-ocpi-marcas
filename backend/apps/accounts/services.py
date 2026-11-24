"""Servicios de cuentas: lógica de negocio sin HTTP (capa Service)."""

from django.contrib.auth.models import update_last_login  # noqa: F401 (referencia)
from django.db import transaction

from apps.accounts.models import User


@transaction.atomic
def create_user(*, data: dict) -> User:
    """Crea un usuario con contraseña hasheada (Argon2) y rol válido."""
    from apps.accounts.serializers import UserWriteSerializer

    serializer = UserWriteSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    attrs = serializer.validated_data
    password: str = attrs.pop("password")
    user = User(**attrs)
    user.set_password(password)
    user.save()
    return user


@transaction.atomic
def update_user(*, user: User, data: dict) -> User:
    """Actualiza campos permitidos; si viene password, la re-hashea."""
    from apps.accounts.serializers import UserWriteSerializer

    serializer = UserWriteSerializer(instance=user, data=data, partial=True)
    serializer.is_valid(raise_exception=True)
    attrs = serializer.validated_data
    password: str | None = attrs.pop("password", None)
    for field, value in attrs.items():
        setattr(user, field, value)
    if password:
        user.set_password(password)
    user.save()
    return user


@transaction.atomic
def deactivate_user(*, user: User) -> None:
    """Borrado seguro: conserva FK de decisiones/auditoría (is_active=False)."""
    user.is_active = False
    user.save(update_fields=["is_active"])
