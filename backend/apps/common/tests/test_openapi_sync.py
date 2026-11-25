"""Meta-test del CI de contrato: openapi.yaml sincronizado con el código.

`spectacular --validate` valida SINTAXIS, no comportamiento: este test ejecuta
la generación COMPLETA del schema en un archivo temporal y lo compara con el
openapi.yaml committed — si serializers/views/urls cambian sin regenerar, el
test falla con la instrucción exacta. Es la contraparte pytest de los dos
carriles del CI de contrato (schemathesis corre FUERA de pytest, sobre el
servidor real: scripts/run_schemathesis.sh; este meta-test corre en pytest).

Nota: se normaliza la línea `version:` de `info` — el número de release lo
goberna APP_VERSION (entorno), no los serializers; compararlo exigiría fijar
la misma APP_VERSION en local y CI sin valor de contrato.
"""

import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[3]


def _normalize_schema_text(text: str) -> list[str]:
    """Elimina la línea de `version:` (gobernanza de release, no de contrato)."""
    return [line for line in text.splitlines() if not line.startswith("  version:")]


@pytest.mark.django_db(databases=[])
def test_openapi_is_up_to_date(tmp_path: Path) -> None:
    """openapi.yaml committed == schema regenerado desde serializers/views.

    La generación corre en un subprocesso aparte (manage.py) para partir del
    mismo camino que el CI; no accede a la BD (el schema sale de URLs/
    serializers, no de datos).
    """
    generated = tmp_path / "openapi.generated.yaml"
    result = subprocess.run(
        [
            sys.executable,
            "manage.py",
            "spectacular",
            "--settings",
            "config.settings.test",
            "--file",
            str(generated),
        ],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    committed = (BACKEND_ROOT / "openapi.yaml").read_text(encoding="utf-8")
    regenerated = generated.read_text(encoding="utf-8")
    assert _normalize_schema_text(committed) == _normalize_schema_text(regenerated), (
        "openapi.yaml desincronizado con serializers/views/urls. Regenera y "
        "commitea: python manage.py spectacular --settings config.settings.test "
        "--file openapi.yaml (y regenera los tipos TS: sh backend/scripts/"
        "check_ts_contract.sh --update)."
    )
