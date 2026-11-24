"""Registro del motor de IA activo (patrón Adapter).

La clase concreta se declara en AI_ENGINE_CLASS (settings) e implementa
apps.ai_engine.interfaces.AIEngine. Para integrar el modelo real solo hay
que escribir la clase y cambiar la variable de entorno.
"""

from django.conf import settings
from django.utils.module_loading import import_string

from apps.ai_engine.interfaces import AIEngine


def get_ai_engine() -> AIEngine:
    """Instancia el motor configurado; lanza ImproperlyConfigured si es inválido."""
    engine_cls = import_string(settings.AI_ENGINE_CLASS)
    engine = engine_cls()
    if not isinstance(engine, AIEngine):
        raise TypeError(f"{settings.AI_ENGINE_CLASS} no implementa la interfaz AIEngine.")
    return engine
