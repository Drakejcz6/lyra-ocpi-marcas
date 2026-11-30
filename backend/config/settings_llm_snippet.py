# ============================================================================
# SNIPPET para config/settings/base.py — LLM local de distintividad (GGUF)
# Pegar este bloque en la sección "IA desacoplada" (después de
# AI_ENGINE_ALLOWLIST_OVERRIDE) y ajustar LLM_MODEL_PATH a la ubicación real
# del archivo Llama-3.2-1B-Instruct-Q4_K_M.gguf.
# ============================================================================

# --- LLM local para distintividad (Llama 3.2 1B Instruct, GGUF Q4_K_M) -----
# Servido con llama-cpp-python (requirements-llm.txt). El modelo se carga UNA
# vez por proceso worker (mmap, singleton); la inferencia se serializa.
LLM_MODEL_PATH = Path(
    env(
        "LLM_MODEL_PATH",
        default=str(BASE_DIR / "ml_models" / "Llama-3.2-1B-Instruct-Q4_K_M.gguf"),
    )
)
LLM_N_CTX = env.int("LLM_N_CTX", default=4096)      # ventana de contexto
LLM_N_GPU_LAYERS = env.int("LLM_N_GPU_LAYERS", default=0)  # CUDA/Metal: 8-32
LLM_N_THREADS = env.int("LLM_N_THREADS", default=0)  # 0 = auto (llama.cpp usa os.cpu_count)
LLM_TEMPERATURE = env.float("LLM_TEMPERATURE", default=0.1)  # bajo = determinista
LLM_MAX_TOKENS = env.int("LLM_MAX_TOKENS", default=400)  # el JSON cabe sobrado
LLM_SEED = env.int("LLM_SEED", default=42)  # reproducibilidad entre corridas
LLM_VERBOSE = env.bool("LLM_VERBOSE", default=False)  # True = logs de llama.cpp

# Estrategia de la cadena de distintividad (apps/distinctiveness/llm.py):
#   "always"   -> LLM primario; BETO actúa como segunda opinión y se fusiona
#                 (acuerdo suma confianza; discrepancia la recorta y pide
#                 revisión humana). Recomendado si BETO es débil o no existe.
#   "fallback" -> BETO manda si su confianza >= AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN;
#                 el LLM solo refina los casos dudosos.
#   "off"      -> comportamiento actual (BETO -> fallback semántico).
AI_DISTINCTIVENESS_LLM_MODE = env.str("AI_DISTINCTIVENESS_LLM_MODE", default="always")
AI_DISTINCTIVENESS_LLM_ENABLED = env.bool("AI_DISTINCTIVENESS_LLM_ENABLED", default=True)
AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN = env.float(
    "AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN", default=0.55
)
