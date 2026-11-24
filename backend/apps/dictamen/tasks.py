"""Task Celery del dictamen: exportación PDF para uso futuro del worker."""

from __future__ import annotations

import logging
from typing import Any

from celery import shared_task

logger = logging.getLogger("ocpi.dictamen")


@shared_task(name="apps.dictamen.tasks.export_dictamen_pdf")
def export_dictamen_pdf(dictamen_id: Any) -> dict:
    """Genera y persiste el PDF de un dictamen (uso futuro del worker).

    Imports diferidos (models/services) para mantener el worker ligero y
    captura controlada de errores: los fallos de negocio no reintentan.
    """
    from apps.dictamen.models import DraftDictamen
    from apps.dictamen.services import export_pdf

    try:
        draft = DraftDictamen.objects.select_related("exam").get(pk=dictamen_id)
    except DraftDictamen.DoesNotExist:
        logger.warning("Dictamen %s no encontrado; no se genera PDF", dictamen_id)
        return {
            "ok": False,
            "dictamen_id": str(dictamen_id),
            "error": "Dictamen no encontrado.",
        }
    try:
        _, filename = export_pdf(draft.exam)
    except Exception as exc:  # noqa: BLE001: la tarea registra el fallo sin relanzar
        logger.exception("Fallo exportando el dictamen %s", dictamen_id)
        return {
            "ok": False,
            "dictamen_id": str(dictamen_id),
            "error": str(exc),
        }
    logger.info("PDF del dictamen %s generado: %s", dictamen_id, filename)
    return {"ok": True, "dictamen_id": str(dictamen_id), "filename": filename}
