"""Normalización y parseo de términos de Niza.

Funciones puras, sin dependencias de Django. Se usan tanto en el ETL
(loader) como en el validador (services). Mantenerlas en un módulo aparte
garantiza que ambos usen exactamente la misma lógica.
"""

from __future__ import annotations

import re
import unicodedata


def normalize_term(text: str) -> str:
    """Normaliza un término para comparación determinista.

    - lowercase
    - elimina acentos/diacríticos
    - colapsa espacios
    - quita puntuación final (.;,:) y espacios
    - conserva `/`, `[`, `]`, `-` para que el parseo de variantes funcione

    NO elimina `[` `]` ni `/`: eso lo hace `extract_variants` antes de
    normalizar cada variante por separado.
    """
    if not text:
        return ""
    text = text.lower().strip()
    # Eliminar diacríticos
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    # Colapsar whitespace
    text = re.sub(r"\s+", " ", text)
    # Quitar puntuación de cierre
    text = text.rstrip(".;,: ")
    return text


def extract_variants(raw: str) -> list[str]:
    """Extrae todas las variantes de un término Niza crudo.

    'cianuros [prusiatos] / prusiatos'  →  [
        'cianuros [prusiatos] / prusiatos',   # expresión completa
        'cianuros [prusiatos]',               # primera parte
        'prusiatos',                          # sinónimo en []
        'cianuros',                           # base sin []
        'prusiatos',                          # segunda parte
    ]

    Reglas:
      - split por '/'
      - dentro de cada parte, extraer el contenido de '[...]'
      - también incluir el texto sin los '[...]'
    """
    if not raw:
        return []
    variants: set[str] = set()
    raw = raw.strip()
    if not raw:
        return []
    variants.add(raw)

    for part in raw.split("/"):
        part = part.strip()
        if not part:
            continue
        variants.add(part)
        # Contenido de corchetes
        for bracket in re.findall(r"\[([^\]]+)\]", part):
            bracket = bracket.strip()
            if bracket:
                variants.add(bracket)
        # Texto sin corchetes
        base = re.sub(r"\[[^\]]*\]", "", part).strip()
        if base:
            variants.add(base)

    return sorted(variants)


def split_niza_description(description: str) -> list[str]:
    """Divide una descripción de Niza (varios términos) en subtermos.

    En la base OCPI, `ExamProduct.term` guarda la descripción completa de
    la clase tal cual viene de `CU.IP_MARK_NICE_CLASSES.NICE_CLASS_DESCRIPTION`:
    una lista de términos separados por ';'.

    Ejemplo:
      "Programación informática; diseño de software; alquiler de software."
      → ['Programación informática', 'diseño de software', 'alquiler de software']
    """
    if not description:
        return []
    parts = re.split(r";", description)
    return [p.strip().rstrip(".") for p in parts if p.strip()]
