"""Normalización y parseo de términos de Niza.

Funciones puras, sin dependencias de Django. Se usan tanto en el ETL
(loader) como en el validador (services). Mantenerlas en un módulo aparte
garantiza que ambos usen exactamente la misma lógica.

Fix 2026-11: ``split_niza_description`` divide también por ``,`` (coma),
además de ``;`` y ``\\n``. El importador OCPI guarda las descripciones de
Niza separadas por coma en la mayoría de expedientes
(``CU.IP_MARK_NICE_CLASSES.NICE_CLASS_DESCRIPTION``); sin este fix, todos
los productos se trataban como un único término compuesto y Niza nunca
encontraba coincidencia exacta (falso negativo masivo).
"""

from __future__ import annotations

import re
import unicodedata


def normalize_term(text: str) -> str:
    """Normaliza un término para comparación determinista."""
    if not text:
        return ""
    text = text.lower().strip()
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    text = re.sub(r"\s+", " ", text)
    text = text.rstrip(".;,: ")
    return text


def extract_variants(raw: str) -> list[str]:
    """Extrae todas las variantes de un término Niza crudo."""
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
        for bracket in re.findall(r"\[([^\]]+)\]", part):
            bracket = bracket.strip()
            if bracket:
                variants.add(bracket)
        base = re.sub(r"\[[^\]]*\]", "", part).strip()
        if base:
            variants.add(base)

    return sorted(variants)


def split_niza_description(description: str) -> list[str]:
    """Divide una descripción de Niza en subtermos.

    Separadores: ``;``, ``\\n`` y ``,`` (en ese orden). Las comas internas
    de un término oficial se preservan: solo se dividen comas cuando
    separan productos, no cuando forman parte del nombre entre corchetes
    (``tortas [pasteles, dulces]`` NO se divide en ``tortas [pasteles`` y
    ``dulces]``).

    Ejemplos:
        >>> split_niza_description("Galletas, barquillos, chocolate")
        ['Galletas', 'barquillos', 'chocolate']
        >>> split_niza_description("Bombas contra incendios; extintores")
        ['Bombas contra incendios', 'extintores']
        >>> split_niza_description("Pasteles, tortas [pasteles], pan")
        ['Pasteles', 'tortas [pasteles]', 'pan']
    """
    if not description:
        return []

    # Separadores fuertes: ';' y '\n' (nunca internos).
    parts = re.split(r"[;\n]", description)

    result: list[str] = []
    for part in parts:
        # Proteger comas dentro de corchetes (variantes oficiales con coma).
        protected = re.sub(
            r"\[[^\]]*\]",
            lambda m: m.group(0).replace(",", "\x00"),
            part,
        )
        for sub in protected.split(","):
            cleaned = sub.replace("\x00", ",").strip().rstrip(".")
            if cleaned:
                result.append(cleaned)
    return result
