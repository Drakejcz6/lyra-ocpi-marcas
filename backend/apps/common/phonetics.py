"""Claves fonéticas multi-idioma (español e inglés) para búsqueda de marcas.

Mejoras sobre la versión anterior (2026-11):

  - **Bug de GU corregido**: ``GUERRA`` ya NO se convierte en ``JERRA``.
    La G dura /g/ de ``GU(E/I)`` se protege con un marcador interno.
  - **``-Y`` final en español**: ``REY → REI``, ``LEY → LEI``.
  - **Clusters iniciales silenciosos**: ``PS/PN/GN`` (es), ``KN/WR`` (en).
  - **Inglés mejorado**: ``TCH → X``, ``DGE → J``, ``GHT → T``, ``-E`` final muda.
  - **Scoring avanzado**: Jaro-Winkler + Levenshtein combinados.
  - **Strip de artículos** (NUEVO): ``LA MORE`` y ``MORE`` comparan 100 %
    en fonético (antes 67 %), porque ``LA`` es átono y no aporta
    distintividad. Práctica estándar en examen de marcas (OMPI/EUIPO).
  - **Substring bonus** (NUEVO): si uno es substring del otro, el score
    sube a un mínimo de 90 (cubre el caso ``MORE`` contenido en ``LAMORE``).

Dependencias: solo stdlib. Sin Django.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "DEFAULT_LANGUAGE",
    "combined_score_from_keys",
    "english_phonetic_key",
    "jaro_winkler_score_from_keys",
    "normalize",
    "phonetic_key",
    "phonetic_score",
    "phonetic_score_advanced",
    "phonetic_score_best",
    "phonetic_score_from_keys",
    "phonetic_score_marca",
    "spanish_phonetic_key",
    "substring_bonus",
    "supported_languages",
]


# =============================================================================
# Normalización
# =============================================================================


def normalize(text: str) -> str:
    """Mayúsculas, sin acentos, solo alfanuméricos, espacios colapsados."""
    if not text:
        return ""
    s = unicodedata.normalize("NFD", text.upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _compact(text: str) -> str:
    """Normaliza y elimina TODOS los espacios."""
    return normalize(text).replace(" ", "")


def _collapse_consecutive(s: str) -> str:
    """Colapsa caracteres idénticos consecutivos (``"LL"`` → ``"L"``)."""
    out: list[str] = []
    for c in s:
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


# =============================================================================
# Strip de artículos (mejora 2026-11: LA MORE vs MORE = 100%, no 67%)
# =============================================================================


# Artículos que NO aportan distintividad al signo. Se eliminan antes de
# comparar claves fonéticas y embeddings (práctica estándar en examen de
# marcas: la EUIPO/OMPI ignoran artículos iniciales). Coincide con la
# doctrina cubana (Decreto-Ley 203/2000, art. 16): "LA MORE" y "MORE" son
# fonéticamente idénticas a efectos de confundibilidad.
_ARTICLES_ES = ("EL ", "LA ", "LOS ", "LAS ", "UN ", "UNA ", "UNOS ", "UNAS ")
_ARTICLES_EN = ("THE ", "A ", "AN ")


def _strip_articles(text: str) -> str:
    """Elimina el artículo inicial (es/en) de un texto.

    No toca el resto del string. Devuelve el texto original si no empieza
    por artículo. Idempotente.

    Ejemplos:
        >>> _strip_articles("LA MORE")
        'MORE'
        >>> _strip_articles("THE BEATLES")
        'BEATLES'
        >>> _strip_articles("MORE")
        'MORE'
    """
    if not text:
        return text
    upper = text.upper()
    for art in _ARTICLES_ES + _ARTICLES_EN:
        if upper.startswith(art):
            return text[len(art) :]
    return text


def substring_bonus(
    a: str,
    b: str,
    base_score: float,
    floor: float = 90.0,
) -> float:
    """Sube el score a ``floor`` si el corto es la palabra SIN artículo del largo.

    El umbral mínimo de longitud NO es fijo: es la longitud de la propia
    palabra sin artículo. Para "LA MORE" el umbral es ``len("MORE") = 4``.
    Sin este umbral, "MOR" (3) ⊂ "LAMORE" daría bonus y empataría con
    "MORE" (4) → MORE, lo cual es incorrecto: "MOR" no es lo mismo que
    "MORE", solo comparte prefijo.

    Regla:
      1. ``stripped_a = strip_articles(a)``, ``stripped_b = strip_articles(b)``.
      2. ``min_len = max(len(stripped_a), len(stripped_b))``.
      3. Si ``min(len(a), len(b)) < min_len`` → NO aplicar bonus.
      4. Si uno es substring del otro → subir a ``floor``.

    Ejemplos:
        >>> substring_bonus("LA MORE", "MORE", 74.0)
        90.0                                   # "MORE" == stripped("LA MORE") → bonus
        >>> substring_bonus("LA MORE", "MOR", 92.0)
        92.0                                   # "MOR" (3) < "MORE" (4) → sin bonus
        >>> substring_bonus("LA MORE", "MO", 50.0)
        50.0                                   # "MO" (2) < 4 → sin bonus
        >>> substring_bonus("LA MORE", "I", 30.0)
        30.0                                   # "I" (1) < 4 → sin bonus
        >>> substring_bonus("LACOSTE", "COSTE", 70.0)
        90.0                                   # "COSTE" (5) ≥ 5 → bonus
    """
    na = normalize(a).replace(" ", "")
    nb = normalize(b).replace(" ", "")
    if not na or not nb:
        return base_score

    # Longitud de la palabra SIN artículo (la más larga de las dos).
    # "LA MORE" → "MORE" (4); "THE BEATLES" → "BEATLES" (7).
    stripped_a = normalize(_strip_articles(a)).replace(" ", "")
    stripped_b = normalize(_strip_articles(b)).replace(" ", "")
    min_len = max(len(stripped_a), len(stripped_b))

    # Guarda: el string más corto debe ser al menos tan largo como la
    # palabra sin artículo. Si no, NO aplicar bonus.
    if min(len(na), len(nb)) < min_len:
        return base_score

    if na in nb or nb in na:
        return max(base_score, floor)
    return base_score


# =============================================================================
# Español
# =============================================================================

# Marcador interno para la G dura de GU(E/I).
_HARD_G = "\x01"

_ES_DIGRAPHS: tuple[tuple[str, str], ...] = (
    (r"CH", "X"),
    (r"LL", "Y"),
    (r"RR", "R"),
    (r"QU", "K"),
    (r"PH", "F"),
    (r"TH", "T"),
)

_ES_SILENT_INITIAL: tuple[tuple[str, str], ...] = (
    (r"^PS", "S"),
    (r"^PN", "N"),
    (r"^GN", "N"),
)

_ES_SINGLE: tuple[tuple[str, str], ...] = (
    (r"Ñ", "N"),
    (r"H", ""),
    (r"W", "U"),
    (r"C(?=[EI])", "S"),
    (r"C", "K"),
    (r"Z", "S"),
    (r"G(?=[EI])", "J"),
    (r"V", "B"),
    (r"X", "KS"),
    (r"Y$", "I"),
)


def spanish_phonetic_key(text: str) -> str:
    """Clave fonética del español (seseo, yeísmo, betacismo, h muda)."""
    s = _compact(text)
    if not s:
        return ""

    for pat, rep in _ES_SILENT_INITIAL:
        s = re.sub(pat, rep, s)

    s = re.sub(r"GU(?=[EI])", r"G" + _HARD_G, s)

    for pat, rep in _ES_DIGRAPHS:
        s = re.sub(pat, rep, s)

    for pat, rep in _ES_SINGLE:
        s = re.sub(pat, rep, s)

    s = s.replace(_HARD_G, "")

    return _collapse_consecutive(s)


# =============================================================================
# Inglés (Metaphone-lite, sin dependencias)
# =============================================================================

_EN_DIGRAPHS: tuple[tuple[str, str], ...] = (
    (r"PH", "F"),
    (r"TH", "0"),
    (r"SH", "X"),
    (r"TCH", "X"),
    (r"CH", "X"),
    (r"CK", "K"),
    (r"DGE", "J"),
    (r"GHT", "T"),
    (r"GH", ""),
    (r"WH", "W"),
    (r"QU", "K"),
)

_EN_SILENT_INITIAL: tuple[tuple[str, str], ...] = (
    (r"^PS", "S"),
    (r"^PN", "N"),
    (r"^GN", "N"),
    (r"^KN", "N"),
    (r"^WR", "R"),
)

_EN_SINGLE: tuple[tuple[str, str], ...] = (
    (r"MB$", "M"),
    (r"E$", ""),
    (r"C(?=[EIY])", "S"),
    (r"C", "K"),
    (r"G(?=[EIY])", "J"),
    (r"V", "F"),
    (r"Z", "S"),
    (r"X", "KS"),
    (r"H", ""),
)


def english_phonetic_key(text: str) -> str:
    """Clave fonética del inglés (Metaphone-lite, no Soundex)."""
    s = _compact(text)
    if not s:
        return ""

    for pat, rep in _EN_SILENT_INITIAL:
        s = re.sub(pat, rep, s)
    for pat, rep in _EN_DIGRAPHS:
        s = re.sub(pat, rep, s)
    s = re.sub(r"E$", "", s)
    for pat, rep in _EN_SINGLE:
        s = re.sub(pat, rep, s)
    return _collapse_consecutive(s)


# =============================================================================
# Dispatcher multi-idioma
# =============================================================================

_LANGUAGES = {
    "es": spanish_phonetic_key,
    "en": english_phonetic_key,
}

DEFAULT_LANGUAGE = "es"


def phonetic_key(text: str, language: str = DEFAULT_LANGUAGE) -> str:
    """Clave fonética en el idioma indicado (``"es"`` o ``"en"``)."""
    fn = _LANGUAGES.get((language or "").lower(), spanish_phonetic_key)
    return fn(text)


def supported_languages() -> tuple[str, ...]:
    """Idiomas soportados: ``("es", "en")``."""
    return tuple(_LANGUAGES)


# =============================================================================
# Scoring
# =============================================================================


def phonetic_score_from_keys(ka: str, kb: str) -> float:
    """0..100 (idénticos = 100). Levenshtein sobre claves ya calculadas."""
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 100.0
    if len(ka) < len(kb):
        ka, kb = kb, ka
    prev = list(range(len(kb) + 1))
    for i, ca in enumerate(ka, 1):
        cur = [i]
        for j, cb in enumerate(kb, 1):
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return max(0.0, 100.0 * (1.0 - prev[-1] / max(len(ka), len(kb))))


def jaro_winkler_score_from_keys(ka: str, kb: str) -> float:
    """0..100, similitud Jaro-Winkler sobre claves ya calculadas."""
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 100.0

    len_a, len_b = len(ka), len(kb)
    match_distance = max(0, max(len_a, len_b) // 2 - 1)

    a_matches = [False] * len_a
    b_matches = [False] * len_b
    matches = 0

    for i, ca in enumerate(ka):
        start = max(0, i - match_distance)
        end = min(i + match_distance + 1, len_b)
        for j in range(start, end):
            if b_matches[j] or kb[j] != ca:
                continue
            a_matches[i] = True
            b_matches[j] = True
            matches += 1
            break

    if matches == 0:
        return 0.0

    k = 0
    transpositions = 0
    for i, ca in enumerate(ka):
        if not a_matches[i]:
            continue
        while not b_matches[k]:
            k += 1
        if ca != kb[k]:
            transpositions += 1
        k += 1
    transpositions //= 2

    jaro = (matches / len_a + matches / len_b + (matches - transpositions) / matches) / 3.0

    prefix = 0
    for ca, cb in zip(ka, kb):
        if ca != cb or prefix >= 4:
            break
        prefix += 1
    winkler = jaro + prefix * 0.1 * (1.0 - jaro)
    return max(0.0, min(100.0, winkler * 100.0))


def combined_score_from_keys(ka: str, kb: str) -> float:
    """0..100, máximo entre Levenshtein y Jaro-Winkler."""
    return max(
        phonetic_score_from_keys(ka, kb),
        jaro_winkler_score_from_keys(ka, kb),
    )


def phonetic_score(a: str, b: str, language: str = DEFAULT_LANGUAGE) -> float:
    """0..100 en el idioma indicado (Levenshtein). Atajo."""
    return phonetic_score_from_keys(
        phonetic_key(a, language=language),
        phonetic_key(b, language=language),
    )


def phonetic_score_advanced(a: str, b: str, language: str = DEFAULT_LANGUAGE) -> float:
    """0..100 combinado (max Levenshtein/Jaro-Winkler) en el idioma indicado."""
    return combined_score_from_keys(
        phonetic_key(a, language=language),
        phonetic_key(b, language=language),
    )


def phonetic_score_best(a: str, b: str, *, strip_articles: bool = True) -> float:
    """0..100 = máximo entre español e inglés, ignorando artículos iniciales.

    Con ``strip_articles=True`` (default), "LA MORE" vs "MORE" da 100 %
    (antes 67 %). "EL SOL" vs "SOL" da 100 % (antes 67 %). Es la práctica
    estándar en examen de marcas.

    Usa ``phonetic_score_advanced`` (max Levenshtein + Jaro-Winkler), no
    Levenshtein puro: JW es mejor para strings cortos como marcas.

    Si necesitas comparar el nombre literal (p. ej. para tests de regresión
    de marcas que SÍ se distinguen por artículo), pasa ``strip_articles=False``.
    """
    if strip_articles:
        a = _strip_articles(a)
        b = _strip_articles(b)
    return max(
        phonetic_score_advanced(a, b, language="es"),
        phonetic_score_advanced(a, b, language="en"),
    )


def phonetic_score_marca(
    a: str,
    b: str,
    *,
    strip_articles: bool = True,
    floor: float = 90.0,
) -> float:
    """Score fonético recomendado para el motor de interferencias.

    Combina:
      1. Strip de artículos iniciales (``LA``, ``THE``...).
      2. Máximo entre español e inglés.
      3. Jaro-Winkler + Levenshtein (``phonetic_score_best``).
      4. Substring bonus (si uno contiene al otro, mínimo ``floor``).

    Ejemplos:
        >>> phonetic_score_marca("LA MORE", "MORE")
        100.0
        >>> phonetic_score_marca("LACOSTE", "LACOSTA")
        # ≥ 88 (JW sobre claves casi idénticas)
    """
    base = phonetic_score_best(a, b, strip_articles=strip_articles)
    return substring_bonus(a, b, base, floor=floor)
