"""App ai_engine: motor de IA desacoplado detrás de una interfaz abstracta.

El equipo de ML implementa `RealAIEngine` (CNN + Transformer + fonético +
Niza) sin tocar DRF; ver docs/REAL_AI_ENGINE.md. Por defecto corre el
`StubAIEngine` determinista con latencia configurable.
"""
