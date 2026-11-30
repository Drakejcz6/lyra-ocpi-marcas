"""Extracción de campos estructurados del texto OCR del poder notarial.

Soporta tres formatos:
  1. Poder notarial tradicional (escritura pública, "poderdante", "otorgante").
  2. Formulario OCPI Cuba (Sección II Solicitante + Sección VI Representante).
  3. Resolución interna OCPI Cuba ("RESOLUCIÓN No. X/YYYY" + "Nombrar a ...").

Los regex se aplican sobre texto PLANO. Si el extractor recibe markdown/HTML
(p. ej. salida de pymupdf4llm), `_strip_markup` los elimina primero. Los
patrones nunca dependen de la estructura (encabezados, tablas) porque el OCR
puede alterarla; se apoyan solo en frases clave estables del documento.

`_try_patterns` prueba los patrones de cada campo en orden (más específico
primero) y devuelve el primer match limpio.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date


MONTHS_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DATE_DMY = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")
_DATE_LONG = re.compile(r"\b(\d{1,2})\s+de\s+([a-záéíóúñ]+)\s+de\s+(\d{4})\b", re.IGNORECASE)
# "Dada en La Habana, a los 4 días del mes de diciembre de 2023"
_DATE_OCPI = re.compile(
    r"a\s+los\s+(\d{1,2})\s+d[íi]as?\s+del\s+mes\s+de\s+([a-záéíóúñ]+)\s+de\s+(\d{4})",
    re.IGNORECASE,
)


def _strip_markup(text: str) -> str:
    """Elimina markdown/HTML antes de aplicar regexes.

    Los extractores (raw pymupdf) devuelven texto plano, pero si en algún
    momento se usa ``pymupdf4llm.to_markdown()`` el texto llega con tablas
    HTML (``<table>...``), negritas (``**...**``), encabezados (``## ...``) y
    marcadores de imagen (``[Image]``). Los regex esperan texto plano:
    limpiamos antes de buscar.
    """
    if not text:
        return ""
    # HTML (tablas del extractor de invoice, refs, etc.)
    text = re.sub(r"<[^>]+>", " ", text)
    # Markdown: headers, bold, italic, code, blockquotes
    text = re.sub(r"[#*_`>]+", " ", text)
    # Marcadores de imagen de pymupdf4llm
    text = re.sub(r"\[Image[^\]]*\]", " ", text, flags=re.IGNORECASE)
    # Marcadores de página
    text = re.sub(r"=====\s*Page\s+\d+\s*=====", " ", text)
    # Colapsar whitespace
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _parse_date(text: str) -> str | None:
    """Devuelve fecha ISO (YYYY-MM-DD) o None."""
    if not text:
        return None
    # Formato OCPI primero ("a los 4 días del mes de diciembre de 2023")
    m = _DATE_OCPI.search(text)
    if m:
        d, month_name, y = m.group(1), m.group(2).lower(), m.group(3)
        month = MONTHS_ES.get(month_name)
        if month:
            try:
                return date(int(y), month, int(d)).isoformat()
            except ValueError:
                pass
    m = _DATE_ISO.search(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = _DATE_DMY.search(text)
    if m:
        d, mo, y = m.group(1), m.group(2), m.group(3)
        if len(y) == 2:
            y = "20" + y
        try:
            return date(int(y), int(mo), int(d)).isoformat()
        except ValueError:
            return None
    m = _DATE_LONG.search(text)
    if m:
        d, month_name, y = m.group(1), m.group(2).lower(), m.group(3)
        month = MONTHS_ES.get(month_name)
        if month:
            try:
                return date(int(y), month, int(d)).isoformat()
            except ValueError:
                return None
    return None


@dataclass
class ExtractedFields:
    holder_name: str = ""
    representative_name: str = ""
    power_number: str = ""
    power_date: str | None = None
    valid_until: str | None = None
    issues: list[dict] = field(default_factory=list)


# =============================================================================
# Patrones por formato
# =============================================================================

# --- 1. Poder notarial tradicional ---
_RE_HOLDER_NOTARIAL = re.compile(
    r"(?:poderdante|otorgante|en\s+representaci[oó]n\s+de|representad[oa]\s+por)"
    r"\s*[:\-]?\s*([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9 .,&\-]{2,120})",
    re.IGNORECASE,
)
_RE_REPRESENTATIVE_NOTARIAL = re.compile(
    r"(?:apoderado|representante\s+legal|comparece(?:n)?\s+(?:el|la)\s+(?:sr|sra)\.?)"
    r"\s*[:\-]?\s*([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9 .,&\-]{2,120})",
    re.IGNORECASE,
)
_RE_POWER_NUMBER_NOTARIAL = re.compile(
    r"(?:poder|escritura|protocolo)\s+(?:especial\s+|notarial\s+)?"
    r"(?:n[uú]m(?:ero)?\.?|n[oº°]\.?)\s*[:\-]?\s*([A-Z0-9/\-]{3,40})",
    re.IGNORECASE,
)

# --- 2. Formulario OCPI Cuba (Sección II y VI) ---
# Tras el texto legal del formulario aparece la denominación oficial completa.
# Ejemplo: "...denominación oficial completa.) EMPRESA PRODUCTORA DE SOFTWARE..."
_RE_HOLDER_OCPI_FORM = re.compile(
    r"denominaci[oó]n\s+oficial\s+completa\.?\s*\)\s*\.?\s*"
    r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 .,&\-]{5,200}?)(?=\s+(?:MIPYME|S\.?U\.?R\.?L|"
    r"S\.?A\.?|C\.?S\.?|LTD|LLC|domicilio|Domicilio|Nacionalidad|"
    r"Tel[eé]fono|E-?mail|Firma|Secci[oó]n)\b)",
    re.IGNORECASE | re.DOTALL,
)
# "Apellidos seguidos de Nombre(s): TABARES SOSA YUDAYSI"
_RE_REPRESENTATIVE_OCPI_FORM = re.compile(
    r"Apellidos?\s+seguidos?\s+de\s+Nombre(?:\(s\))?\s*:\s*"
    r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ\s]{3,80})",
    re.IGNORECASE,
)

# --- 3. Resolución interna OCPI Cuba ---
# "RESOLUCIÓN No. 22/2023"
_RE_POWER_NUMBER_OCPI_RES = re.compile(
    r"RESOLUCI[OÓ]N\s+(?:No\.?|N[oº°]\.?)\s*([0-9/\-]{2,30})",
    re.IGNORECASE,
)
# "Nombrar a Yudaysi Tabares Sosa, Asesora Jurídica de la entidad, con..."
_RE_REPRESENTATIVE_OCPI_RES = re.compile(
    r"Nombrar\s+a\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,4})\s*,",
    re.IGNORECASE | re.DOTALL,
)

# Vigencia (solo si el poder la declara explícitamente)
_RE_VALID_UNTIL = re.compile(
    r"(?:v[aá]lid[oa]\s+hasta|vigencia\s+hasta|vence\s+el)\s*[:\-]?\s*([^\n]{4,40})",
    re.IGNORECASE,
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().rstrip(".,;")


def _try_patterns(patterns, text: str) -> str:
    """Prueba varios patrones en orden; devuelve el primer match limpio."""
    for pattern in patterns:
        m = pattern.search(text)
        if m:
            cleaned = _clean(m.group(1))
            if cleaned:
                return cleaned
    return ""


def extract_fields(text: str) -> ExtractedFields:
    """Extrae campos estructurados del texto OCR. Best-effort multi-formato."""
    if not text:
        return ExtractedFields()

    # Limpiar markdown/HTML: los regex asumen texto plano.
    clean_text = _strip_markup(text)
    out = ExtractedFields()

    # 1) Holder / poderdante / solicitante.
    holder = _try_patterns(
        [_RE_HOLDER_NOTARIAL, _RE_HOLDER_OCPI_FORM],
        clean_text,
    )
    if holder:
        out.holder_name = holder
    else:
        out.issues.append(
            {
                "field": "holder_name",
                "message": "No se pudo extraer el poderdante/solicitante del texto OCR.",
                "severity": "WARNING",
            }
        )

    # 2) Representante / apoderado.
    representative = _try_patterns(
        [
            _RE_REPRESENTATIVE_OCPI_RES,
            _RE_REPRESENTATIVE_OCPI_FORM,
            _RE_REPRESENTATIVE_NOTARIAL,
        ],
        clean_text,
    )
    if representative:
        out.representative_name = representative
    else:
        out.issues.append(
            {
                "field": "representative_name",
                "message": "No se pudo extraer el apoderado/representante del texto OCR.",
                "severity": "WARNING",
            }
        )

    # 3) Número de poder / resolución.
    power_number = _try_patterns(
        [_RE_POWER_NUMBER_OCPI_RES, _RE_POWER_NUMBER_NOTARIAL],
        clean_text,
    )
    if power_number:
        out.power_number = power_number
    else:
        out.issues.append(
            {
                "field": "power_number",
                "message": "No se pudo extraer el número de poder/resolución del texto OCR.",
                "severity": "WARNING",
            }
        )

    # 4) Fecha del poder.
    power_date = _parse_date(clean_text)
    if power_date:
        out.power_date = power_date
    else:
        out.issues.append(
            {
                "field": "power_date",
                "message": "No se pudo extraer la fecha del poder del texto OCR.",
                "severity": "WARNING",
            }
        )

    # 5) Vigencia (opcional).
    valid_m = _RE_VALID_UNTIL.search(clean_text)
    if valid_m:
        out.valid_until = _parse_date(valid_m.group(1))

    return out
