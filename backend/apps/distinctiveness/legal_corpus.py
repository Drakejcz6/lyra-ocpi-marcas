"""Corpus normativo curado del Decreto-Ley 103/2025 para la distintividad.

Fuente de verdad VERIFICADA contra la Gaceta Oficial (transcripción literal,
de-hifenizada del PDF): Decreto-Ley 103/2025 "De marcas y nombres comerciales",
del Consejo de Estado (GOC-2026-348-O50, Gaceta Oficial de la República de
Cuba, Edición Ordinaria No. 50, La Habana, 9 de junio de 2026).

Propósito (separación de responsabilidades): TODO lo jurídico del análisis de
distintividad vive AQUÍ y no en la lógica del analizador LLM
(`apps/distinctiveness/llm.py`), de modo que:

  1. El LLM recibe los artículos LITERALES en el prompt (anclaje normativo):
     no puede citar artículos que no estén en el texto ni inventar incisos —
     se le prohíbe explícitamente en `llm.py`.
  2. `normative_reference` del resultado sale SIEMPRE de este módulo (mapa
     estático por nivel), nunca del modelo.
  3. Si cambia la norma (nuevo Decreto-Ley/Reglamento), se actualiza este
     archivo y el prompt queda alineado sin tocar la lógica del análisis.

Artículos relevantes para la evaluación de distintividad:

  - Art. 2.1      definición de marca (aptitud para distinguir) -> niveles MEDIUM/HIGH.
  - Art. 16.1.b   signos que indican el GÉNERO / habituales / designación
                  técnica o científica -> genéricos -> nivel NONE.
  - Art. 16.1.c   elementos que indican especie, calidad, cantidad, destino,
                  valor, procedencia geográfica, época -> descriptivos -> LOW.
  - Art. 16.1.a/d/e  no cumple la definición de marca; forma usual del producto;
                  ventaja meramente funcional -> carente -> NONE.
  - Art. 16.1.f   signos ENGAÑOSOS (inducen a error sobre procedencia,
                  naturaleza, cualidades...): NOTA DE ALCANCE — el engaño es
                  una causal de denegación SEPARADA de la distintividad, por
                  eso NO tiene salida en `normative_for` ni altera el nivel:
                  el examen de engaño lo hace el examinador por otra vía. El
                  prompt pide al LLM que, si aprecia indicios de engaño, los
                  mencione en `explanation` sin tocar `level` ni las banderas.
  - Art. 16.2     aptitud distintiva ADQUIRIDA POR USO en el país (excepción a
                  los incisos a) y c)) -> nota sugerida al examinador.
                  OJO: NO alcanza al inciso b) (genérico de género) — por eso
                  el camino de reglas SOLO añade esta nota en el inciso c).

INTEGRIDAD DEL CORPUS (pin de hash): `CORPUS_SHA256_EXPECTED` fija el SHA-256
de la concatenación de los tres artículos. La verificación
(`scripts/verify_llm_distinctiveness.py`, sección 0) revienta si el texto
cambia aunque sea un espacio: el corpus es inmutable por construcción y
cualquier edición (p. ej. una nueva norma) exige REGENERAR el pin de forma
consciente, como checkpoint de revisión. Para regenerarlo, una sola vez y
desde la máquina del proyecto (venv activo, desde backend/):

    python -c "from apps.distinctiveness import legal_corpus as lc, hashlib; \\
print(hashlib.sha256('\\n'.join([lc.ART_2_1, lc.ART_16_1, lc.ART_16_2]).encode()).hexdigest())"

Si el pin y el digest actual difieren, NO se "arregla" el test a mano: se
revisa el diff del texto contra la Gaceta, se corrige, y entonces sí se
regenera el pin.
"""

from __future__ import annotations

import hashlib

# ------------------------------------------------- identidad de la norma (DRY)
# Única fuente de verdad de la identificación legal: título, cita de Gaceta y
# forma corta de citación se DERIVAN de estas dos constantes (antes había tres
# literales independientes: LAW_TITLE, LAW_SOURCE y _NORM_LAW podían
# divergir por un descuido en el archivo más sensible legalmente del módulo).
LAW_TITLE = "Decreto-Ley 103/2025 'De marcas y nombres comerciales'"
LAW_CITE = "GOC-2026-348-O50"
LAW_SOURCE = f"{LAW_CITE}, Gaceta Oficial de la República de Cuba No. 50, 9 de junio de 2026"
_NORM_LAW = f"{LAW_TITLE} ({LAW_CITE})"

# ------------------------------------------------------- texto oficial (literal)

ART_2_1 = (
    "Artículo 2.1. Se entiende por marca cualquier signo o combinación de signos "
    "susceptible de representación, que sirva para distinguir productos o servicios "
    "de sus similares en el mercado, en particular: a) Las palabras, incluidos los "
    "nombres de personas; b) las letras, los números; c) los elementos figurativos; "
    "d) un color delimitado por una forma, o una combinación de colores; e) la forma "
    "de los productos o de su presentación, sus envases o envolturas; y f) los "
    "sonidos y las combinaciones de sonidos."
)

ART_16_1 = (
    "Artículo 16.1. No puede registrarse como marca un signo que: "
    "a) No cumpla con la definición de marca establecida en el Artículo 2, apartado 1; "
    "b) consista exclusiva o esencialmente en signos o elementos que indiquen el "
    "género, o se hayan convertido en habituales en el lenguaje corriente o en las "
    "prácticas comerciales, o sea la designación técnica o científica del producto o "
    "servicio; "
    "c) se componga exclusiva o esencialmente de elementos que sirvan en el comercio "
    "para indicar los propios productos o servicios, su especie o naturaleza, la "
    "calidad, la cantidad, el destino, el valor, la procedencia geográfica, la época "
    "de producción de los productos o de la prestación de los servicios, u otras "
    "características de los productos o servicios; "
    "d) consista en la forma usual del producto o de su envase o acondicionamiento, o "
    "en una forma necesaria o impuesta por la naturaleza o la función del producto o "
    "su envase, o el servicio al cual se aplique; "
    "e) consista en una forma que otorgue una ventaja meramente funcional o técnica "
    "al producto o al servicio al cual se aplique; "
    "f) sea susceptible de causar engaño e inducir a error al público sobre la "
    "procedencia geográfica, la naturaleza, el modo de fabricación de los productos o "
    "de prestación de los servicios, las cualidades, la aptitud para el empleo o el "
    "consumo, la cantidad o alguna otra característica del producto o servicio al "
    "cual se aplique."
)

ART_16_2 = (
    "Artículo 16.2. No obstante lo previsto en los incisos a) y c) del apartado 1, un "
    "signo se puede registrar como marca cuando el solicitante lo hubiese estado "
    "usando en el país y por efecto de tal uso el signo ha adquirido aptitud "
    "distintiva respecto de los productos o servicios a los cuales se aplica."
)

# ------------------------------------------------- pin de integridad (SHA-256)
# Valor calculado UNA vez sobre la transcripción verificada (ver docstring de
# cabecera para el procedimiento de regeneración). NO editar a mano: si este
# pin y corpus_digest() difieren, la suite FALLA hasta revisar el texto.
CORPUS_SHA256_EXPECTED = "0870e9cfde6e3c9eecde9cb636699d94063b63d7117c78dd70ba3ae9b670166c"


def corpus_digest() -> str:
    """SHA-256 (hex) de la concatenación de los tres artículos literales.

    Es la función que la verificación compara contra ``CORPUS_SHA256_EXPECTED``:
    cualquier edición del texto (merge que lo pise, "arreglo" de una coma)
    cambia el digest y revienta la sección 0 de la suite.
    """
    return hashlib.sha256("\n".join((ART_2_1, ART_16_1, ART_16_2)).encode("utf-8")).hexdigest()


# ------------------------------------------------- referencias por nivel (salida)

NORMATIVE_GENERIC = (
    f"Art. 16.1, inciso b), {_NORM_LAW}: signos que indican el género del producto o "
    "servicio, se han convertido en habituales en el lenguaje corriente o son su "
    "designación técnica o científica."
)
NORMATIVE_DESCRIPTIVE = (
    f"Art. 16.1, inciso c), {_NORM_LAW}: elementos que indican los propios productos "
    "o servicios, su especie, calidad, cantidad, destino, valor, procedencia "
    "geográfica u otras características."
)
NORMATIVE_LACKING = (
    f"Art. 16.1, incisos a), d) y e), {_NORM_LAW}: el signo no cumple la definición "
    "de marca (Art. 2.1, apartado 1), es la forma usual del producto o otorga una "
    "ventaja meramente funcional."
)
# Acierto FUERTE del catálogo GENÉRICO (inciso b) SOLO: antes esta referencia
# citaba "incisos b) y c)" como paraguas para un catálogo que mezclaba género
# y procedencia; con el catálogo dividido cada categoría cita SU inciso.
NORMATIVE_RULE_HIT = (
    f"Art. 16.1, inciso b), {_NORM_LAW}: término del catálogo oficial de términos "
    "genéricos (indica el género del producto/servicio, es habitual en el lenguaje "
    "corriente o es su designación técnica o científica)."
)
# Acierto FUERTE del catálogo GEOGRÁFICO (inciso c): procedencia geográfica u
# otra característica. Es la categoría a la que el Art. 16.2 SÍ puede salvar.
NORMATIVE_GEOGRAPHIC_HIT = (
    f"Art. 16.1, inciso c), {_NORM_LAW}: término del catálogo oficial que indica "
    "procedencia geográfica u otra característica de los productos o servicios."
)
NORMATIVE_DEFINITION = (
    f"Art. 2.1, apartado 1, {_NORM_LAW}: el signo sirve para distinguir productos o "
    "servicios de sus similares en el mercado."
)

# Nota sugerida al examinador (reutilizada por el motor y por el LLM).
# SOLO para niveles/categorías que el Art. 16.2 alcanza (descriptivo, inciso
# c): NO se añade a los genéricos de género (inciso b), que la norma no salva.
USE_ACQUIRED_NOTE = (
    "Nota: evaluar si el signo ha adquirido aptitud distintiva por uso en Cuba "
    "(Art. 16.2, Decreto-Ley 103/2025)."
)


def normative_for(level: str, is_generic: bool = False) -> str:
    """Referencia normativa verificada para un resultado de distintividad.

    El dataclass del contrato exige SIEMPRE una `normative_reference` no
    vacía: esta función es la única fuente (el LLM nunca la compone).

    Nota: el inciso f) (engaño) NO tiene salida aquí a propósito — el engaño
    se examina por separado de la distintividad (ver docstring de cabecera).
    """
    if level == "NONE":
        return NORMATIVE_GENERIC if is_generic else NORMATIVE_LACKING
    if level == "LOW":
        return NORMATIVE_DESCRIPTIVE
    return NORMATIVE_DEFINITION


def normative_block() -> str:
    """Bloque de texto literal para ANCLAR el prompt del LLM a la norma.

    Se inyecta en el prompt del sistema de `apps/distinctiveness/llm.py`.
    Literal, sin paráfrasis: el modelo razona sobre el texto oficial y queda
    impedido de citar artículos fuera de este bloque.
    """
    return (
        "MARCO NORMATIVO — texto oficial aplicable (transcripción literal):\n"
        f"{ART_2_1}\n\n"
        f"{ART_16_1}\n\n"
        f"{ART_16_2}\n"
    )


__all__ = [
    "LAW_TITLE",
    "LAW_CITE",
    "LAW_SOURCE",
    "ART_2_1",
    "ART_16_1",
    "ART_16_2",
    "CORPUS_SHA256_EXPECTED",
    "corpus_digest",
    "NORMATIVE_GENERIC",
    "NORMATIVE_DESCRIPTIVE",
    "NORMATIVE_LACKING",
    "NORMATIVE_RULE_HIT",
    "NORMATIVE_GEOGRAPHIC_HIT",
    "NORMATIVE_DEFINITION",
    "USE_ACQUIRED_NOTE",
    "normative_for",
    "normative_block",
]
