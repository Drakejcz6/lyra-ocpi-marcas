"""Servicio de importación: ``ExtractedApplication`` → ``Exam`` y dependencias.

Idempotente por ``Exam.file_number`` (unique): re-importar el mismo PDF
actualiza el examen, no duplica. La co-titularidad se preserva en
``Exam.raw_source_data`` (JSONField) — el FK ``applicant`` apunta al primero.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from django.db import transaction

from apps.exams.import_extractors import ExtractedApplication
from apps.exams.models import (
    Applicant,
    Exam,
    ExamDocument,
    ExamDocumentType,
    ExamProduct,
    Representative,
)

if TYPE_CHECKING:  # pragma: no cover
    from django.core.files.uploadedfile import UploadedFile


def _to_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def import_application(
    extracted: ExtractedApplication,
    *,
    source_file: "UploadedFile | None" = None,
    created_by=None,
) -> Exam:
    """Crea o actualiza el ``Exam`` a partir del extractor. Idempotente."""
    if not extracted.file_number:
        raise ValueError("Import bloqueado: sin file_number.")
    if not extracted.applicants:
        raise ValueError("Import bloqueado: sin solicitante.")

    with transaction.atomic():
        primary = extracted.applicants[0]
        applicant, _ = Applicant.objects.get_or_create(
            name=primary.name,
            defaults={
                "country": primary.country,
                "address": primary.address,
                "tax_id": primary.tax_id,
            },
        )

        representative = None
        if extracted.representative_name:
            representative, _ = Representative.objects.get_or_create(
                name=extracted.representative_name,
                defaults={
                    "power_number": extracted.power_number,
                    "power_date": _to_date(extracted.power_date),
                },
            )

        exam, _ = Exam.objects.update_or_create(
            file_number=extracted.file_number,
            defaults={
                "trademark_name": extracted.trademark_name or None,
                "sign_type": extracted.sign_type,
                "sign_description": extracted.sign_description,
                "applicant": applicant,
                "representative": representative,
                "niza_class": extracted.niza_class,  # 0 si no hubo clase
                "filed_at": _to_date(extracted.filed_at) or date.today(),
                "created_by": created_by,
                "raw_source_data": {
                    "applicants": [
                        {
                            "name": a.name,
                            "country": a.country,
                            "address": a.address,
                            "tax_id": a.tax_id,
                        }
                        for a in extracted.applicants
                    ],
                    "products": [
                        {"term": p.term, "niza_class": p.niza_class} for p in extracted.products
                    ],
                    "issues": extracted.issues,
                },
            },
        )

        for p in extracted.products:
            ExamProduct.objects.update_or_create(
                exam=exam,
                term=p.term,
                niza_class=p.niza_class or exam.niza_class,
                defaults={},
            )

        if source_file is not None:
            ExamDocument.objects.create(
                exam=exam,
                doc_type=ExamDocumentType.APPLICATION,
                file=source_file,
                original_name=getattr(source_file, "name", "solicitud.pdf"),
            )

        return exam
