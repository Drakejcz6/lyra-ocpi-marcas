"""Modelo de usuario OCPI con roles del contrato del frontend."""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class Role(models.TextChoices):
    """Roles del sistema (enum del frontend)."""

    EXAMINER = "EXAMINER", _("Examinador")
    SUPERVISOR = "SUPERVISOR", _("Supervisor")
    ADMIN = "ADMIN", _("Administrador")


class User(AbstractUser):
    """Usuario OCPI: UUID público, rol único y email obligatorio único.

    Nota de seguridad: `email` es único y buscable (login/CRUD), por lo que no
    se cifra con AESGCM; la protección en reposo queda a nivel de BD/disco y
    se documenta en el README. La PII no consultable (Applicant) sí se cifra.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(_("correo"), unique=True)
    role = models.CharField(
        _("rol"), max_length=16, choices=Role.choices, default=Role.EXAMINER, db_index=True
    )

    class Meta:
        verbose_name = _("usuario")
        verbose_name_plural = _("usuarios")
        ordering = ["username"]

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"
