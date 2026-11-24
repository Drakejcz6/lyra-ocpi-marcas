"""Modelo de marcas de referencia (corpus nacional/internacional del motor real)."""

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class ReferenceSource(models.TextChoices):
    """Origen del registro de referencia."""

    NATIONAL = "NATIONAL", "Nacional"
    INTERNATIONAL = "INTERNATIONAL", "Internacional"


class ReferenceTrademark(UUIDModel, TimeStampedModel):
    """Marca previamente registrada usada como referencia en interferencias."""

    name = models.CharField("denominación", max_length=255, db_index=True)
    holder = models.CharField("titular", max_length=255)
    niza_class = models.PositiveIntegerField("clase de Niza")
    source = models.CharField(
        "origen", max_length=16, choices=ReferenceSource.choices, default=ReferenceSource.NATIONAL
    )
    registration_number = models.CharField(
        "número de registro", max_length=64, blank=True, default=""
    )

    class Meta:
        verbose_name = "marca de referencia"
        verbose_name_plural = "marcas de referencia"
        ordering = ["name"]
        indexes = [models.Index(fields=["niza_class", "source"])]

    def __str__(self) -> str:
        return f"{self.name} (Cl. {self.niza_class}, {self.source})"
