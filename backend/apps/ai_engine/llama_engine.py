"""LlamaAIEngine: RealAIEngine con distintividad mejorada por LLM local.

PEGAMENTO DE UNA SOLA CLASE: toda la lógica del análisis vive en
``apps/distinctiveness`` (separación de responsabilidades):

  - apps/distinctiveness/llm.py          -> analizador LLM + mixin de orquestación
  - apps/distinctiveness/legal_corpus.py -> corpus normativo literal (Decreto-Ley 103/2025)

Este módulo solo antepone el mixin en el MRO del motor real
(``apps/ai_engine/real.py``, RealAIEngine) para reordenar su cadena de
distintividad SIN modificar una línea de real.py:

    reglas -> LLM (Llama-3.2-1B GGUF) -> BETO -> fallback semántico

El resto del motor (interferencias, Niza, OCR del poder, dictamen) queda
EXACTAMENTE igual.

Activación (4 pasos):

  1. Dependencia y modelo:
       pip install -r requirements-llm.txt     (llama-cpp-python)
       LLM_MODEL_PATH apuntando a Llama-3.2-1B-Instruct-Q4_K_M.gguf
  2. Settings: pegar config/settings_llm_snippet.py en base.py y:
       AI_ENGINE_CLASS=apps.ai_engine.llama_engine.LlamaAIEngine
  3. Allowlist: añadir "apps.ai_engine.llama_engine.LlamaAIEngine" a
     AI_ENGINE_ALLOWLIST en apps/ai_engine/registry.py — get_ai_engine()
     valida la ruta contra la allowlist ANTES de importarla (mitigación RCE).
  4. Reiniciar el worker de Celery (warmup carga el GGUF en worker_ready).

Nota: si el módulo del motor real tiene otra ruta en su árbol, ajuste el
import de abajo — es la única línea acoplada al layout.
"""

from __future__ import annotations

from apps.ai_engine.real import RealAIEngine
from apps.distinctiveness.llm import LLMDistinctivenessMixin


class LlamaAIEngine(LLMDistinctivenessMixin, RealAIEngine):
    """Motor real + distintividad servida por LLM local (GGUF).

    MRO: LlamaAIEngine -> LLMDistinctivenessMixin -> RealAIEngine -> AIEngine.

    ``evaluate_distinctiveness`` lo resuelve el mixin (reglas -> LLM -> BETO
    -> fallback semántico); ``warmup`` precarga el GGUF ANTES de los pesos
    del motor; todos los demás métodos suben a RealAIEngine sin cambios.
    ``__init__`` es el de RealAIEngine (el mixin no añade estado propio: el
    analizador LLM es singleton por proceso).
    """


__all__ = ["LlamaAIEngine"]
