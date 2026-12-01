"""Glosario de la Clasificación de Niza (términos, clases y sinónimos).

`search_text` denormaliza term + class_description + synonyms SIN acentos y en
minúsculas, para permitir búsqueda incremental (`?q=`) tolerante a acentos con
un único icontains sin joins.
"""

import unicodedata
from collections.abc import Iterable

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.base import ModelBase

from apps.common.models import UUIDModel


def fold_text(value: str) -> str:
    """Minúsculas sin diacríticos ('Café' -> 'cafe') para búsqueda."""
    normalized = unicodedata.normalize("NFD", value or "")
    without_marks = "".join(c for c in normalized if not unicodedata.combining(c))
    return without_marks.lower()


class NizaGlossaryItem(UUIDModel):
    """Un término oficial (o sinónimo admitido) de la Clasificación de Niza."""

    niza_class = models.PositiveIntegerField(
        "clase de Niza", validators=[MinValueValidator(1), MaxValueValidator(45)]
    )
    term = models.CharField("término", max_length=500, db_index=True)
    class_description = models.CharField(
        "descripción de la clase", max_length=500, blank=True, default=""
    )
    synonyms = models.JSONField("sinónimos", default=list, blank=True)
    search_text = models.CharField(
        "texto de búsqueda", max_length=1000, blank=True, default="", editable=False
    )

    class Meta:
        ordering = ["term"]

    def __str__(self) -> str:
        return f"[{self.niza_class}] {self.term}"

    def save(
        self,
        *,
        force_insert: bool | tuple[ModelBase, ...] = False,
        force_update: bool = False,
        using: str | None = None,
        update_fields: Iterable[str] | None = None,
    ) -> None:
        """Recalcula el texto denormalizado de búsqueda antes de guardar."""
        synonyms = self.synonyms if isinstance(self.synonyms, list) else []
        self.search_text = fold_text(
            " ".join(
                [
                    self.term,
                    self.class_description,
                    *(str(synonym) for synonym in synonyms),
                ]
            )
        )[:1000]
        super().save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )
