"""Servicios de la app documents: OCR/validación del poder notarial."""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from apps.ai_engine.interfaces import AIEngine, PowerValidationResult, SignContext
from apps.common.pdf_text import extract_text
from apps.documents.models import PowerValidation
from apps.documents.power_extractors import extract_fields

if TYPE_CHECKING:
    from apps.exams.models import Exam

logger = logging.getLogger(__name__)


def _engine_is_stub(engine: AIEngine) -> bool:
    """True si el engine es el Stub (no OCR real).

    El StubAIEngine devuelve datos hardcodeados (holder "Xi'an Rescond...",
    power_date "1986-03-05", ocr_confidence 0.85) que NO corresponden al PDF
    del examen. Si el engine es stub, se ignoran sus campos y se usan
    exclusivamente los extraídos del PDF real vía `extract_fields`.

    La detección es por nombre de clase (no por isinstance) para no importar
    apps.ai_engine.stub desde services y mantener el desacoplamiento.
    """
    return engine.__class__.__name__ == "StubAIEngine"


def _locate_power_document(exam: "Exam") -> Path | None:
    """Localiza el PDF/imagen del poder asociado al examen.

    Prioridad:
      1. ``PowerValidation.document`` (subido directo al modelo, si aplica).
      2. ``ExamDocument(doc_type=POWER)`` más reciente (subido por
         ``POST /exams/<id>/documents``, ver ``ExamDocumentListView``).
    """
    pv = PowerValidation.objects.filter(exam=exam).only("document").first()
    if pv and pv.document:
        try:
            return Path(pv.document.path)
        except (ValueError, NotImplementedError):
            logger.warning(
                "PowerValidation.document no tiene 'path' local para %s; cayendo a ExamDocument.",
                exam.pk,
            )

    from apps.exams.models import ExamDocument, ExamDocumentType

    doc = (
        ExamDocument.objects.filter(exam=exam, doc_type=ExamDocumentType.POWER)
        .order_by("-created_at")
        .first()
    )
    if doc and doc.file:
        try:
            return Path(doc.file.path)
        except (ValueError, NotImplementedError):
            logger.warning("ExamDocument.file no tiene 'path' local para %s.", exam.pk)
    return None


def _sync_power_validation_document(exam: "Exam", instance: PowerValidation) -> None:
    """Copia la referencia al PDF desde ``ExamDocument`` a ``PowerValidation``.

    ``PowerValidation.document`` y ``ExamDocument.file`` apuntan al MISMO
    archivo físico: solo copiamos el ``name`` (ruta relativa a MEDIA_ROOT),
    sin duplicar bytes. Esto permite que el serializer devuelva
    ``documentUrl`` aunque la subida se haya hecho vía ``POST /documents``.
    """
    if instance.document:
        return

    from apps.exams.models import ExamDocument, ExamDocumentType

    doc = (
        ExamDocument.objects.filter(exam=exam, doc_type=ExamDocumentType.POWER)
        .order_by("-created_at")
        .first()
    )
    if doc is None or not doc.file:
        logger.warning(
            "_sync_power_validation_document: sin ExamDocument(POWER) para %s; "
            "documentUrl quedará vacío.",
            exam.pk,
        )
        return
    instance.document.name = doc.file.name
    instance.save(update_fields=["document"])


def _enrich_ctx(ctx: SignContext, pdf_path: Path | None, text: str) -> SignContext:
    """Devuelve un ctx con ``power_document_path`` y ``power_text`` rellenos."""
    try:
        return replace(
            ctx,
            power_document_path=str(pdf_path) if pdf_path else None,
            power_text=text,
        )
    except TypeError:
        return ctx


def run_power_validation(exam: "Exam", engine: AIEngine, ctx: SignContext) -> PowerValidation:
    """Ejecuta OCR del poder y persiste el resultado (idempotente).

    Flujo:
      1. Localiza el PDF (``PowerValidation.document`` o ``ExamDocument``).
      2. Extrae texto (nativo + OCR fallback) con ``apps.common.pdf_text``.
      3. Llama al engine con ``ctx`` enriquecido.
      4. **Si el engine es stub**, IGNORA sus campos/ocr_text/confianza y
         usa exclusivamente lo extraído del PDF real con ``extract_fields``.
         (El stub devuelve datos hardcodeados de otro documento, no del
         poder real del examen.)
      5. Si el engine es real, usa sus campos, con fallback a
         ``extract_fields`` para los que falten.
      6. Persiste ``PowerValidation`` y sincroniza ``document``.
    """
    pdf_path = _locate_power_document(exam)
    ocr_text, ocr_conf = ("", 0.0)
    if pdf_path is not None:
        try:
            ocr_text, ocr_conf = extract_text(pdf_path)
            logger.info(
                "run_power_validation: PDF %s extraído (%d chars, conf %.1f).",
                pdf_path.name,
                len(ocr_text),
                ocr_conf,
            )
        except Exception:
            logger.exception("run_power_validation: OCR falló para %s", pdf_path)
    else:
        logger.warning(
            "run_power_validation: sin PDF localizable para %s; documentUrl quedará vacío.", exam.pk
        )

    ctx = _enrich_ctx(ctx, pdf_path, ocr_text)
    result: PowerValidationResult = engine.ocr_power(ctx)

    # ------------------------------------------------------------------
    # Decidir la fuente de verdad de texto y campos.
    # ------------------------------------------------------------------
    is_stub = _engine_is_stub(engine)

    if is_stub:
        # El stub devuelve datos fake: ignorarlos y usar el PDF real.
        final_text = ocr_text
        final_conf = ocr_conf
        logger.info(
            "run_power_validation: engine es STUB; ignorando sus fields/"
            "ocr_text/ocr_confidence y usando el PDF real (%d chars).",
            len(final_text),
        )
    else:
        # Engine real: confiar en su texto/confianza, fallback al local.
        final_text = (result.ocr_text or "").strip() or ocr_text
        final_conf = result.ocr_confidence if result.ocr_confidence > 0 else ocr_conf
        if 0 < final_conf <= 1.0:
            final_conf = final_conf * 100.0

    # Normalizar confianza a 0-100 (el modelo valida 0-100).
    if 0 < final_conf <= 1.0:
        final_conf = final_conf * 100.0

    fields = result.fields
    issues: list[dict] = [
        {"field": i.field, "message": i.message, "severity": i.severity} for i in result.issues
    ]
    boxes: list[dict] = [
        {
            "field": b.field,
            "label": b.label,
            "x": b.x,
            "y": b.y,
            "width": b.width,
            "height": b.height,
            "confidence": b.confidence,
        }
        for b in result.bounding_boxes
    ]

    # Si el engine es stub O no extrajo campos, extraer del texto real.
    if is_stub or (not fields.holder_name and not fields.representative_name):
        extracted = extract_fields(final_text)
        if is_stub:
            # Con stub, los campos del stub se DESCARTAN por completo:
            # solo vale lo extraído del PDF.
            fields = type(fields)(
                holder_name=extracted.holder_name,
                representative_name=extracted.representative_name,
                power_number=extracted.power_number,
                power_date=extracted.power_date,
                valid_until=extracted.valid_until,
            )
            # Los issues del stub también son fake: reemplazar por los
            # del extractor real (que reporta WARNINGs de campos faltantes).
            issues = list(extracted.issues)
            boxes = []  # el stub no genera bounding boxes reales
        else:
            # Engine real: completar campos faltantes, conservar issues.
            fields = type(fields)(
                holder_name=extracted.holder_name or fields.holder_name or "",
                representative_name=extracted.representative_name
                or fields.representative_name
                or "",
                power_number=extracted.power_number or fields.power_number or "",
                power_date=extracted.power_date or fields.power_date,
                valid_until=extracted.valid_until or fields.valid_until,
            )
            issues.extend(extracted.issues)

    if not final_text:
        issues.append(
            {
                "field": "ocr_text",
                "message": (
                    "El OCR no extrajo texto del documento. Verifique que el "
                    "PDF no esté corrupto, que esté subido al expediente y "
                    "que Tesseract esté instalado (TESSERACT_CMD en .env)."
                ),
                "severity": "WARNING",
            }
        )

    instance, _ = PowerValidation.objects.update_or_create(
        exam=exam,
        defaults={
            "document_name": result.document_name or (pdf_path.name if pdf_path else ""),
            "ocr_text": final_text,
            "fields": {
                "holder_name": fields.holder_name or "",
                "representative_name": fields.representative_name or "",
                "power_number": fields.power_number or "",
                "power_date": fields.power_date,
                "valid_until": fields.valid_until,
            },
            "issues": issues,
            "bounding_boxes": boxes,
            "ocr_confidence": final_conf,
        },
    )
    _sync_power_validation_document(exam, instance)
    return instance
