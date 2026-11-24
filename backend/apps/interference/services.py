"""Servicios de persistencia de interferencias (consumidos por apps.exams.tasks)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction

from apps.ai_engine.interfaces import InterferenceItem, InterferenceResult
from apps.interference.models import Interference, InterferenceSource

if TYPE_CHECKING:
    from apps.exams.models import Exam


@transaction.atomic
def save_interferences(exam: Exam, result: InterferenceResult) -> None:
    """Reemplaza el conjunto completo de interferencias del examen.

    Idempotencia (regla pactada): DELETE + bulk_create en orden `-score`,
    con campo `orden` = 0..n para conservar el ranking del motor.
    """
    Interference.objects.filter(exam=exam).delete()
    ordered: list[InterferenceItem] = sorted(
        result.items, key=lambda item: item.score, reverse=True
    )
    Interference.objects.bulk_create(
        [
            Interference(
                exam=exam,
                orden=indice,
                trademark_name=item.trademark_name,
                holder=item.holder or "",
                niza_class=item.niza_class,
                similarity_types=list(item.similarity_types or []),
                score=item.score,
                explanation=item.explanation,
                source=item.source or InterferenceSource.NATIONAL,
                registration_number=item.registration_number or "",
                visual_similarity_url=item.visual_similarity_url or "",
            )
            for indice, item in enumerate(ordered)
        ]
    )
