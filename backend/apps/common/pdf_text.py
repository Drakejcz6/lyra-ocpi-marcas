"""Extracción de texto de PDFs e imágenes (nativo + OCR fallback).

Estrategia:
  1. PDF con texto seleccionable (digital) → extraerlo con PyMuPDF (rápido,
     sin OCR). Confianza 100.
  2. PDF escaneado (sin texto o con < MIN_NATIVE_CHARS) → renderizar cada
     página a imagen y pasarla por Tesseract (pytesseract).
  3. Imagen (PNG/JPG) → OCR directo.

Sin dependencia de Poppler: PyMuPDF renderiza internamente. Solo requiere
Tesseract en el sistema (ya configurado vía settings.TESSERACT_CMD).
"""

from __future__ import annotations

import logging
from pathlib import Path

import pymupdf as fitz
import pytesseract
from django.conf import settings
from PIL import Image

logger = logging.getLogger(__name__)

# Umbral mínimo de caracteres para considerar que un PDF tiene texto nativo
# suficiente. Por debajo, se asume escaneado y se hace OCR.
MIN_NATIVE_CHARS = 80
# DPI de renderizado para OCR. 200 es el equilibrio calidad/velocidad.
OCR_DPI = 200


def _configure_tesseract() -> None:
    cmd = getattr(settings, "TESSERACT_CMD", "") or ""
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd


def _ocr_image(image: Image.Image, lang: str = "spa") -> tuple[str, float]:
    """OCR de una imagen PIL. Devuelve (texto, confianza 0-100)."""
    _configure_tesseract()
    data = pytesseract.image_to_data(image, lang=lang, output_type=pytesseract.Output.DICT)
    words: list[str] = []
    confidences: list[float] = []
    for word, conf in zip(data["text"], data["conf"]):
        if word.strip() and conf != "-1":
            words.append(word)
            confidences.append(float(conf))
    text = " ".join(words)
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return text, confidence


def _extract_native_text(doc: fitz.Document) -> str:
    """Texto nativo del PDF. Usa pymupdf4llm si está disponible.

    pymupdf4llm.to_markdown() preserva tablas y encabezados como markdown,
    lo que mejora la extracción de formularios OCPI (Sección VII, facturas).
    power_extractors._strip_markup limpia el markdown antes de los regex.
    """
    try:
        import pymupdf4llm

        # to_markdown acepta un Document fitz abierto o una ruta.
        return pymupdf4llm.to_markdown(doc)
    except ImportError:
        # Fallback: texto plano si pymupdf4llm no está instalado.
        return "\n".join(page.get_text("text") for page in doc)


def _extract_ocr_from_pdf(doc: fitz.Document, lang: str = "spa") -> tuple[str, float]:
    texts: list[str] = []
    confidences: list[float] = []
    for page in doc:
        pix = page.get_pixmap(dpi=OCR_DPI)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        text, conf = _ocr_image(img, lang=lang)
        texts.append(text)
        confidences.append(conf)
    full_text = "\n".join(texts).strip()
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return full_text, avg_conf


def extract_text(path: str | Path, *, lang: str = "spa") -> tuple[str, float]:
    """Extrae texto de un PDF o imagen. Devuelve (texto, confianza 0-100).

    - PDF digital: texto nativo, confianza 100.
    - PDF escaneado: OCR página a página, confianza = media Tesseract.
    - Imagen: OCR directo.
    - Archivo inexistente o ilegible: ("", 0.0).
    """
    p = Path(path)
    if not p.exists():
        logger.warning("extract_text: archivo no existe: %s", p)
        return "", 0.0

    suffix = p.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg"}:
        try:
            img = Image.open(p)
            return _ocr_image(img, lang=lang)
        except Exception:
            logger.exception("extract_text: error OCR imagen %s", p)
            return "", 0.0

    try:
        doc = fitz.open(str(p))
    except Exception:
        logger.exception("extract_text: no se pudo abrir PDF %s", p)
        return "", 0.0

    try:
        native = _extract_native_text(doc).strip()
        if len(native) >= MIN_NATIVE_CHARS:
            return native, 100.0
        ocr_text, ocr_conf = _extract_ocr_from_pdf(doc, lang=lang)
        if len(ocr_text) > len(native):
            return ocr_text, ocr_conf
        return native or ocr_text, (100.0 if native else ocr_conf)
    finally:
        doc.close()
