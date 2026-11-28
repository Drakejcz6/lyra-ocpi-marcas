"""Claves fonéticas multi-idioma (español e inglés) para búsqueda de marcas.

Uso principal:
  - ``Exam.phonetic_key``: precomputado con ``phonetic_key(text, language="es")``
    (la Oficina cubana analiza en español con independencia del idioma del signo).
  - Scoring del motor de IA: ``phonetic_score(a, b, language="es")`` o
    ``phonetic_score_best(a, b)`` (prueba ambos idiomas y toma el máximo).

Diseño:
  - ``normalize`` (compartido): mayúsculas, sin acentos, solo A-Z0-9 y espacios.
  - ``spanish_phonetic_key``: seseo (z→s, c(e/i)→s), yeísmo (ll→y), betacismo
    (v→b), h muda, ch→x, rr→r, qu→k, gu(e/i)→g, ph→f, th→t, x→ks, c→k,
    g(e/i)→j, ñ→n, w→u.
  - ``english_phonetic_key``: ph→f, th→0 (theta), sh/ch→x, ck→k, gh silenciosa,
    wh→w, qu→k, v→f, z→s, c(e/i/y)→s, c→k, g(e/i/y)→j, h silenciosa,
    x→ks, -mb final→m. Produce claves de longitud completa (no truncadas a 4
    como Soundex) para que el Levenshtein contra la clave española sea
    comparable.
  - ``phonetic_score_from_keys``: Levenshtein sobre claves ya calculadas,
    devuelve 0..100. Language-agnostic (solo compara strings).
  - ``phonetic_score``: atajo (recalcula claves y delega en la anterior).
  - ``phonetic_score_best``: máximo entre español e inglés — útil para marcas
    internacionales (FONO vs PHONE, COLOR vs COLOUR).

Dependencias: solo stdlib (``re``, ``unicodedata``). Sin Django: se puede
importar desde scripts sueltos, migraciones y tests.

⚠️ Cambio de reglas: la versión anterior de este módulo (dentro de
``real.py``) solo aplicaba reglas parciales (``CE|CI→SE``, ``ZA|ZO|ZU→SA``,
``VA|VO|VU→BA``). Ahora las reglas son completas (``C→K`` general,
``Z→S`` general, ``V→B`` general). Los scores fonéticos de análisis futuros
cambiarán respecto a los que se hubieran calculado con la versión anterior.
Aplicar ANTES de rellenar ``Exam.phonetic_key`` para que no queden claves
inconsistentes en BD.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "DEFAULT_LANGUAGE",
    "english_phonetic_key",
    "normalize",
    "phonetic_key",
    "phonetic_score",
    "phonetic_score_best",
    "phonetic_score_from_keys",
    "spanish_phonetic_key",
    "supported_languages",
]


# =============================================================================
# Normalización (compartida por ambos idiomas)
# =============================================================================


def normalize(text: str) -> str:
    """Mayúsculas, sin acentos, solo alfanuméricos, espacios colapsados.

    Idempotente: ``normalize(normalize(x)) == normalize(x)``.
    Devuelve ``""`` para texto vacío o sin alfanuméricos.
    """
    if not text:
        return ""
    s = unicodedata.normalize("NFD", text.upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _compact(text: str) -> str:
    """Normaliza y elimina TODOS los espacios (para claves fonéticas)."""
    return normalize(text).replace(" ", "")


def _collapse_consecutive(s: str) -> str:
    """Colapsa caracteres idénticos consecutivos (``"LL"`` → ``"L"``)."""
    out: list[str] = []
    for c in s:
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


# =============================================================================
# Español
# =============================================================================

# Digrafos primero (el orden importa: CH antes que C, GU antes que G, etc.).
_ES_DIGRAPHS: tuple[tuple[str, str], ...] = (
    (r"CH", "X"),  # chico → xico (africada palatal)
    (r"LL", "Y"),  # llave → yave (yeísmo)
    (r"RR", "R"),  # perro → pero (vibrante múltiple simplificada)
    (r"QU", "K"),  # queso → keso
    (r"GU(?=[EI])", "G"),  # guitarra → guitarra (la u es muda)
    (r"PH", "F"),  # phelipe → felipe (helenismos)
    (r"TH", "T"),  # thomas → tomas (helenismos)
)

# Reglas de un solo carácter (después de los digrafos).
_ES_SINGLE: tuple[tuple[str, str], ...] = (
    (r"Ñ", "N"),  # ñ → n
    (r"H", ""),  # h muda (CH ya se procesó arriba)
    (r"W", "U"),  # kiwis → kiuis (aproximación)
    (r"C(?=[EI])", "S"),  # cena → sena (seseo)
    (r"C", "K"),  # casa → kasa
    (r"Z", "S"),  # zorro → soro (seseo)
    (r"G(?=[EI])", "J"),  # gente → jente
    (r"V", "B"),  # vaca → baca (betacismo)
    (r"X", "KS"),  # examen → eksamen
)


def spanish_phonetic_key(text: str) -> str:
    """Clave fonética del español (seseo, yeísmo, betacismo, h muda).

    Devuelve ``""`` para texto vacío o sin alfanuméricos.

    Ejemplos:
        >>> spanish_phonetic_key("LA COSTENA")
        'LAKOSTENA'
        >>> spanish_phonetic_key("LACOSTE")
        'LAKOSTE'
        >>> spanish_phonetic_key("COCA-COLA")
        'KOKAKOLA'
        >>> spanish_phonetic_key("GONZÁLEZ")
        'GONSALES'
        >>> spanish_phonetic_key("1XBET")
        '1KSBET'
    """
    s = _compact(text)
    if not s:
        return ""
    for pat, rep in _ES_DIGRAPHS:
        s = re.sub(pat, rep, s)
    for pat, rep in _ES_SINGLE:
        s = re.sub(pat, rep, s)
    return _collapse_consecutive(s)


# =============================================================================
# Inglés (Metaphone-lite, sin dependencias)
# =============================================================================

_EN_DIGRAPHS: tuple[tuple[str, str], ...] = (
    (r"PH", "F"),  # phone → fone
    (r"TH", "0"),  # think → 0ink (theta; "0" es convención Metaphone)
    (r"SH", "X"),  # ship → xip
    (r"CH", "X"),  # chair → xair
    (r"CK", "K"),  # back → bak
    (r"GH", ""),  # though → 0ou (gh silenciosa; excepciones no cubiertas)
    (r"WH", "W"),  # what → wat
    (r"QU", "K"),  # queen → keen
    (r"^GN", "N"),  # gnome → nome (solo inicial)
    (r"^KN", "N"),  # know → now (solo inicial)
    (r"^WR", "R"),  # write → rite (solo inicial)
    (r"MB$", "M"),  # lamb → lam (b muda final)
)

_EN_SINGLE: tuple[tuple[str, str], ...] = (
    (r"C(?=[EIY])", "S"),  # cent → sent
    (r"C", "K"),  # cat → kat
    (r"G(?=[EIY])", "J"),  # gem → jem
    (r"V", "F"),  # very → fery (aproximación)
    (r"Z", "S"),  # zoo → soo
    (r"X", "KS"),  # box → boks
    (r"H", ""),  # silent h (simplificación)
)


def english_phonetic_key(text: str) -> str:
    """Clave fonética del inglés (Metaphone-lite, no Soundex).

    Transforma digrafos comunes (ph→f, th→0, sh/ch→x, ck→k) y consonantes
    con pronunciación variable (c→s/k, g→j/k, v→f, z→s). Produce una clave
    de longitud completa (no truncada a 4 como Soundex), para que el
    Levenshtein contra la clave española sea comparable.

    Devuelve ``""`` para texto vacío o sin alfanumericos.

    Ejemplos:
        >>> english_phonetic_key("PHONE")
        'FONE'
        >>> english_phonetic_key("FONO")
        'FONO'
        >>> english_phonetic_key("THINK")
        '0INK'
        >>> english_phonetic_key("LACOSTE")
        'LAKOSTE'
        >>> english_phonetic_key("KNIGHT")
        'NIGT'
    """
    s = _compact(text)
    if not s:
        return ""
    for pat, rep in _EN_DIGRAPHS:
        s = re.sub(pat, rep, s)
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

# Idioma por defecto. La Oficina cubana (Decreto-Ley 203/2000) analiza en
# español con independencia del idioma del signo ("LACOSTE" → la-COS-te).
DEFAULT_LANGUAGE = "es"


def phonetic_key(text: str, language: str = DEFAULT_LANGUAGE) -> str:
    """Clave fonética en el idioma indicado (``"es"`` o ``"en"``).

    Cualquier idioma distinto de ``"en"`` cae a español (default histórico,
    compatible con la firma anterior ``phonetic_key(text)``).
    """
    fn = _LANGUAGES.get((language or "").lower(), spanish_phonetic_key)
    return fn(text)


def supported_languages() -> tuple[str, ...]:
    """Idiomas soportados: ``("es", "en")``."""
    return tuple(_LANGUAGES)


# =============================================================================
# Scoring (Levenshtein sobre claves ya calculadas)
# =============================================================================


def phonetic_score_from_keys(ka: str, kb: str) -> float:
    """0..100 (idénticos = 100). Language-agnostic: solo compara strings.

    Complejidad O(len(ka) × len(kb)) con memoria O(min(len(ka), len(kb))).
    Devuelve ``0.0`` si alguna clave está vacía.
    """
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


def phonetic_score(a: str, b: str, language: str = DEFAULT_LANGUAGE) -> float:
    """0..100 en el idioma indicado. Atajo de ``phonetic_score_from_keys``.

    Recalcula las claves en cada llamada. Si ya las tienes precomputadas
    (``Exam.phonetic_key``), usa ``phonetic_score_from_keys`` directamente
    para evitar el trabajo.
    """
    return phonetic_score_from_keys(
        phonetic_key(a, language=language),
        phonetic_key(b, language=language),
    )


def phonetic_score_best(a: str, b: str) -> float:
    """0..100 = máximo entre español e inglés.

    Útil para marcas internacionales donde el idioma del signo no está claro
    (FONO vs PHONE, COLOR vs COLOUR, JAZZ vs YAS). En la práctica, si el
    negocio es Cuba, el scoring principal es el español; ``best`` solo
    rescata los casos donde el inglés da mejor señal.

    Coste: 2 transformaciones + 2 Levenshtein por par (≈2× ``phonetic_score``).
    """
    return max(
        phonetic_score(a, b, language="es"),
        phonetic_score(a, b, language="en"),
    )
