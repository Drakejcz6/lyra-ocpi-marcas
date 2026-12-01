"""Extracción de campos de una solicitud de marca cubana (formulario OCPI).

Sigue el patrón de ``apps.documents.power_extractors``: regex sobre texto
plano (tras ``_strip_markup``), dataclass de salida, ``issues`` por campo
faltante. Reutiliza los helpers ``_clean`` / ``_parse_date`` / ``_strip_markup``
/ ``_try_patterns`` del extractor del poder (misma familia de documentos).

Co-titularidad: el formulario OCPI puede tener varios solicitantes (p. ej.
SOFTEL + INGENIUS SURL en ``1143536.pdf``). ``Exam.applicant`` es un único
FK; el servicio de importación asigna el primero y preserva la lista
completa en ``Exam.raw_source_data`` (ver ``import_service.py``).

Marcadores ``TODO(validate-1143536)``: patrones que deben confirmarse contra
el texto real del PDF. El extractor es defensivo: si un patrón no casa,
reporta ``issue`` con el campo y NO inventa valores.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from apps.documents.power_extractors import (
    _clean,
    _parse_date,
    _strip_markup,
    _try_patterns,
)


def _clean_form_text(text: str) -> str:
    """``_strip_markup`` + elimina pipes de tablas markdown (pymupdf4llm)."""
    text = _strip_markup(text)
    text = re.sub(r"\|+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# --- Número de expediente / solicitud ---------------------------------------
_RE_FILE_NUMBER = (
    re.compile(
        r"(?:expediente|solicitud|registro)\s*(?:n[uú]m(?:ero)?\.?|n[oº°]\.?)?"
        r"\s*[:\-]?\s*([A-Z]{0,4}[\s/\-]?[0-9]{4,}[/\-][0-9A-Z/\-]{2,20})",
        re.IGNORECASE,
    ),
    re.compile(r"\b(\d{4}[/\-][0-9]{2,6})\b"),
)

# --- Denominación de la marca -----------------------------------------------
_RE_TRADEMARK_NAME = (
    re.compile(
        r"(?:denominaci[oó]n|signo|marca)\s*(?:solicitad[oa]|de\s+la\s+marca)?"
        r"\s*[:\-]\s*([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9 .,&\-]{1,150})",
        re.IGNORECASE,
    ),
)

# --- Tipo de signo (si el formulario lo declara) ----------------------------
_SIGN_TYPE_WORDS = {
    "denominativ": "WORD",
    "figurativ": "FIGURATIVE",
    "mixt": "MIXED",
    "tridimensional": "THREE_D",
    "sonor": "SOUND",
}

# --- Solicitantes (co-titularidad; reusa el patrón del poder) ---------------
_RE_APPLICANT_NAME = re.compile(
    r"denominaci[oó]n\s+oficial\s+completa\.?\s*\)\s*\.?\s*"
    r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 .,&\-]{3,200}?)"
    r"(?=\s+(?:MIPYME|S\.?U\.?R\.?L|S\.?A\.?|C\.?S\.?|LTD|LLC|domicilio|"
    r"Domicilio|Nacionalidad|Tel[eé]fono|E-?mail|Firma|Secci[oó]n|"
    r"Solicitante|Cotitular)\b)",
    re.IGNORECASE | re.DOTALL,
)
_RE_APPLICANT_ADDRESS = re.compile(
    r"domicilio\s*(?:social|fiscal|legal|particular)?\s*[:\-]\s*"
    r"([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9 .,&\-#/\-]{5,200})",
    re.IGNORECASE,
)
_RE_APPLICANT_COUNTRY = re.compile(
    r"(?:nacionalidad|pa[ií]s)\s*[:\-]\s*([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ ]{2,60})",
    re.IGNORECASE,
)
_RE_APPLICANT_TAX_ID = re.compile(
    r"(?:NIT|N\.?I\.?T\.?|registro\s+tributario|RFC)\s*[:\-]\s*([0-9]{6,20}[\-0-9]*)",
    re.IGNORECASE,
)

# --- Representante ----------------------------------------------------------
_RE_REPRESENTATIVE = re.compile(
    r"Apellidos?\s+seguidos?\s+de\s+Nombre(?:\(s\))?\s*:\s*"
    r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ\s]{3,80})",
    re.IGNORECASE,
)

# --- Fecha de presentación --------------------------------------------------
_RE_FILED_AT_LABEL = re.compile(
    r"(?:fecha\s+de\s+(?:presentaci[oó]n|solicitud|dep[oó]sito))",
    re.IGNORECASE,
)


@dataclass
class ExtractedApplicant:
    name: str = ""
    tax_id: str = ""
    address: str = ""
    country: str = ""


@dataclass
class ExtractedProduct:
    term: str = ""
    niza_class: int = 0


@dataclass
class ExtractedApplication:
    file_number: str = ""
    trademark_name: str = ""
    sign_type: str = "WORD"
    sign_description: str = ""
    applicants: list[ExtractedApplicant] = field(default_factory=list)
    representative_name: str = ""
    representative_firm: str = ""
    power_number: str = ""
    power_date: str | None = None
    filed_at: str | None = None
    products: list[ExtractedProduct] = field(default_factory=list)
    niza_class: int = 0
    issues: list[dict] = field(default_factory=list)


def _extract_sign_type(clean: str) -> str:
    lowered = clean.lower()
    for stem, value in _SIGN_TYPE_WORDS.items():
        if stem in lowered:
            return value
    return "WORD"


def _extract_applicants(clean: str) -> list[ExtractedApplicant]:
    """Extrae TODOS los solicitantes (co-titularidad del formulario OCPI)."""
    applicants: list[ExtractedApplicant] = []
    matches = list(_RE_APPLICANT_NAME.finditer(clean))
    for i, m in enumerate(matches):
        name = _clean(m.group(1))
        if not name:
            continue
        block = clean[m.end() : (matches[i + 1].start() if i + 1 < len(matches) else len(clean))]
        addr = _RE_APPLICANT_ADDRESS.search(block)
        country = _RE_APPLICANT_COUNTRY.search(block)
        tax = _RE_APPLICANT_TAX_ID.search(block)
        applicants.append(
            ExtractedApplicant(
                name=name,
                address=_clean(addr.group(1)) if addr else "",
                country=_clean(country.group(1)) if country else "",
                tax_id=tax.group(1) if tax else "",
            )
        )
    return applicants


def _extract_products(clean: str) -> list[ExtractedProduct]:
    """Productos con su clase de Niza ("Clase N: term1; term2...")."""
    products: list[ExtractedProduct] = []
    markers = list(
        re.finditer(
            r"(?:clase|cl\.?)\s*(?:de\s+niza\s*)?(\d{1,2})\s*[:\-]",
            clean,
            re.IGNORECASE,
        )
    )
    for i, m in enumerate(markers):
        cls = int(m.group(1))
        block = clean[m.end() : (markers[i + 1].start() if i + 1 < len(markers) else m.end() + 500)]
        for stop in ("Prioridad", "Representante", "Sección", "Firma del solicitante"):
            idx = block.find(stop)
            if idx > 0:
                block = block[:idx]
        for term in re.split(r"[;,]\s*", block):
            term = _clean(term)
            if 3 <= len(term) <= 300:
                products.append(ExtractedProduct(term=term, niza_class=cls))
    return products


def _extract_principal_niza(products: list[ExtractedProduct]) -> int:
    counts: dict[int, int] = {}
    for p in products:
        if p.niza_class:
            counts[p.niza_class] = counts.get(p.niza_class, 0) + 1
    return max(counts.items(), key=lambda kv: kv[1])[0] if counts else 0


def _extract_filed_at(clean: str) -> str | None:
    m = _RE_FILED_AT_LABEL.search(clean)
    if not m:
        return _parse_date(clean)  # fallback: primera fecha del documento
    return _parse_date(clean[m.end() : m.end() + 80])


def extract_application(text: str) -> ExtractedApplication:
    """Extrae los campos estructurados de una solicitud de marca cubana.

    No lanza: reporta ``issues`` (``{field, message, severity}``) por campo
    faltante. El llamador decide si un ``ERROR`` bloquea la importación.
    """
    out = ExtractedApplication()
    if not text:
        out.issues.append(
            {"field": "*", "message": "Texto vacío: no hay nada que extraer.", "severity": "ERROR"}
        )
        return out

    clean = _clean_form_text(text)

    out.file_number = _try_patterns(_RE_FILE_NUMBER, clean)
    if not out.file_number:
        out.issues.append(
            {"field": "file_number", "message": "Sin número de expediente.", "severity": "ERROR"}
        )

    out.trademark_name = _try_patterns(_RE_TRADEMARK_NAME, clean)
    if not out.trademark_name:
        out.issues.append(
            {"field": "trademark_name", "message": "Sin denominación.", "severity": "WARNING"}
        )

    out.sign_type = _extract_sign_type(clean)

    out.applicants = _extract_applicants(clean)
    if not out.applicants:
        out.issues.append(
            {"field": "applicants", "message": "Sin solicitantes.", "severity": "ERROR"}
        )

    rep = _RE_REPRESENTATIVE.search(clean)
    if rep:
        out.representative_name = _clean(rep.group(1))
    else:
        out.issues.append(
            {"field": "representative_name", "message": "Sin representante.", "severity": "WARNING"}
        )

    out.filed_at = _extract_filed_at(clean)
    if not out.filed_at:
        out.issues.append(
            {
                "field": "filed_at",
                "message": "Sin fecha de presentación; se usará la de hoy.",
                "severity": "WARNING",
            }
        )

    out.products = _extract_products(clean)
    out.niza_class = _extract_principal_niza(out.products)
    if not out.products:
        out.issues.append({"field": "products", "message": "Sin productos.", "severity": "WARNING"})
    elif out.niza_class == 0:
        out.issues.append(
            {"field": "niza_class", "message": "Productos sin clase.", "severity": "WARNING"}
        )

    return out
