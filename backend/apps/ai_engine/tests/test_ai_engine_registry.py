"""Pruebas de la allowlist anti-RCE del registry de AIEngine (revisión senior).

Threat model: un .env comprometido puede apuntar AI_ENGINE_CLASS a cualquier
ruta importable (os.system, subprocess.Popen, ...): importarla ya ejecuta
código en el worker Celery o en gunicorn. Defensas verificadas aquí:

- get_ai_engine() rechaza rutas fuera de AI_ENGINE_ALLOWLIST SIN importarlas
  (se asegura que import_string jamás se invoca con la ruta atacante).
- El override AI_ENGINE_ALLOWLIST_OVERRIDE solo amplía la allowlist con
  DEBUG=true (desarrollo/pruebas); en entorno prod-like (DEBUG=false, que es
  lo que config/settings/prod.py hardcodea) se IGNORA con warning y la ruta
  arbitraria sigue rechazada.

Nota de ubicación: la tarea sugería tests/test_ai_engine_registry.py, pero
pytest corre con testpaths=["apps"] (un tests/ raíz no se recolectaría); se
sigue la convención del proyecto (apps/ai_engine/tests/, como test_stub.py).
"""

import logging
import sys
import types
from unittest import mock

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from apps.ai_engine.interfaces import (
    AIEngine,
    AnalysisBundle,
    DistinctivenessResult,
    DraftDictamenResult,
    InterferenceResult,
    NizaValidationResult,
    PowerFields,
    PowerValidationResult,
    SignContext,
)
from apps.ai_engine.registry import AI_ENGINE_ALLOWLIST, get_ai_engine
from apps.ai_engine.stub import StubAIEngine

FAKE_PATH = "apps.ai_engine.test_double.FakeEngine"
REAL_PATH = "apps.ai_engine.real.RealAIEngine"


class _EngineDouble(AIEngine):
    """Doble mínimo del motor: implementa la ABC sin lógica y sin tocar BD."""

    def analyze_interferences(self, ctx: SignContext) -> InterferenceResult:
        return InterferenceResult()

    def validate_niza(self, ctx: SignContext) -> NizaValidationResult:
        return NizaValidationResult()

    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        return DistinctivenessResult()

    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        return PowerValidationResult(
            document_name="",
            document_url="",
            ocr_text="",
            fields=PowerFields(holder_name="", representative_name="", power_number=""),
        )

    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        return DraftDictamenResult(conclusion="")


def _fake_module(name: str, attr: str) -> types.ModuleType:
    """Módulo efímero que expone el doble del motor bajo el atributo dado.

    Permite probar las rutas exactas de producción (apps.ai_engine.real,
    apps.ai_engine.test_double) sin crear archivos reales en el paquete.
    """
    module = types.ModuleType(name)
    setattr(module, attr, _EngineDouble)
    return module


def test_stub_allowed() -> None:
    """AI_ENGINE_CLASS=StubAIEngine (en la allowlist base) -> instancia OK."""
    assert "apps.ai_engine.stub.StubAIEngine" in AI_ENGINE_ALLOWLIST
    with override_settings(AI_ENGINE_CLASS="apps.ai_engine.stub.StubAIEngine"):
        engine = get_ai_engine()
    assert isinstance(engine, StubAIEngine)


def test_real_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """La ruta del motor real está en la allowlist base y se instancia completa.

    apps.ai_engine.real aún no existe (la integra el equipo de ML): la clase
    se mockea instalando el módulo en sys.modules para ejercitar el flujo
    EXACTO de producción (allowlist -> import_string -> isinstance AIEngine)
    con la ruta REAL_ENGINE declarada en la allowlist.
    """
    assert REAL_PATH in AI_ENGINE_ALLOWLIST
    monkeypatch.setitem(
        sys.modules, "apps.ai_engine.real", _fake_module("apps.ai_engine.real", "RealAIEngine")
    )
    with override_settings(AI_ENGINE_CLASS=REAL_PATH):
        engine = get_ai_engine()
    assert isinstance(engine, _EngineDouble)


def test_arbitrary_class_rejected() -> None:
    """os.system (fuera de la allowlist) -> ImproperlyConfigured y SIN importar.

    El gate precede a import_string: la ruta atacante nunca se importa (esa
    importación ya ejecutaría código arbitrario). El error lista la allowlist
    completa para operar el fallo sin ambigüedad.
    """
    with (
        mock.patch("apps.ai_engine.registry.import_string") as fake_import,
        override_settings(AI_ENGINE_CLASS="os.system"),
        pytest.raises(ImproperlyConfigured) as excinfo,
    ):
        get_ai_engine()
    fake_import.assert_not_called()
    mensaje = str(excinfo.value)
    assert "os.system" in mensaje
    for permitted in sorted(AI_ENGINE_ALLOWLIST):
        assert permitted in mensaje


def test_override_allows_custom(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con DEBUG=true (dev/pruebas), el override suma la ruta a la allowlist."""
    monkeypatch.setitem(
        sys.modules,
        "apps.ai_engine.test_double",
        _fake_module("apps.ai_engine.test_double", "FakeEngine"),
    )
    with override_settings(
        AI_ENGINE_CLASS=FAKE_PATH,
        AI_ENGINE_ALLOWLIST_OVERRIDE=[FAKE_PATH],
        DEBUG=True,
    ):
        engine = get_ai_engine()
    assert isinstance(engine, _EngineDouble)


def test_override_respected_only_in_test_env(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """En entorno prod-like (DEBUG=false) el override se IGNORA con warning.

    prod.py hardcodea DEBUG=False, así que esta configuración replica
    exactamente el comportamiento de producción: aunque el .env comprometido
    setee AI_ENGINE_ALLOWLIST_OVERRIDE, la ruta sigue rechazada y queda
    evidencia en los logs (warning 'se IGNORA') para el monitoreo.
    """
    monkeypatch.setitem(
        sys.modules,
        "apps.ai_engine.test_double",
        _fake_module("apps.ai_engine.test_double", "FakeEngine"),
    )
    with (
        override_settings(
            AI_ENGINE_CLASS=FAKE_PATH,
            AI_ENGINE_ALLOWLIST_OVERRIDE=[FAKE_PATH],
            DEBUG=False,
        ),
        caplog.at_level(logging.WARNING, logger="ocpi.ai_engine"),
        pytest.raises(ImproperlyConfigured) as excinfo,
    ):
        get_ai_engine()
    assert FAKE_PATH in str(excinfo.value)
    assert any("IGNORA" in record.message for record in caplog.records)
