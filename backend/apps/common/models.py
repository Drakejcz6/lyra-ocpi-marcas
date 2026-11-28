"""Modelos base abstractos reutilizados por las apps de dominio."""

import uuid

from django.db import models


class UUIDModel(models.Model):
    """Modelo abstracto con clave primaria UUID (contrato del frontend: id string)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """Modelo abstracto con marcas de tiempo de auditoría."""

    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        abstract = True
