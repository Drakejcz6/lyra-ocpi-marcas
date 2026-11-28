"""Helpers de throttling para los tests de cuotas por scope (hallazgo P2.1).

DRF 3.16 liga `SimpleRateThrottle.THROTTLE_RATES` como ATRIBUTO DE CLASE al
importar `rest_framework.throttling` (el dict capturado de los settings), así
que `override_settings(REST_FRAMEWORK=...)` NO afecta las rates en runtime:
`api_settings.reload()` limpia la cache de APISettings pero el atributo de
clase conserva la referencia original (verificado empíricamente; DRF no
re-liga atributos de clase en reload). El helper parchea ese atributo de
clase — la única vía efectiva — con restauración garantizada (try/finally)
para no contaminar tests siguientes.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from copy import deepcopy

from rest_framework.throttling import SimpleRateThrottle


@contextlib.contextmanager
def rates(**overrides: str) -> Iterator[None]:
    """Context manager con DEFAULT_THROTTLE_RATES ajustado por scope.

    Uso: `with rates(login="5/min"): ...`. Parchea
    `SimpleRateThrottle.THROTTLE_RATES` (heredado por Anon/User/Scoped/
    MethodScoped) y lo restaura al salir.
    """
    scoped: dict[str, str] = deepcopy(SimpleRateThrottle.THROTTLE_RATES)
    scoped.update(overrides)
    original = SimpleRateThrottle.THROTTLE_RATES
    SimpleRateThrottle.THROTTLE_RATES = scoped
    try:
        yield
    finally:
        SimpleRateThrottle.THROTTLE_RATES = original
