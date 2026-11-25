"""Corre pytest contra PostgreSQL REAL embebido (pgserver) — hallazgo 3/4.

El servidor vive durante TODA la corrida (pgserver apaga PostgreSQL cuando el
proceso cliente muere, por eso la URI debe consumirse en este mismo proceso).

Uso:

    uv run python scripts/pgtest_server.py                     # solo postgres_only
    uv run python scripts/pgtest_server.py apps/audit -q       # subset arbitrario
    uv run python scripts/pgtest_server.py -m postgres_only -v # flags de pytest

Usa siempre `--ds=config.settings.pgtest` (TEST_DATABASE_URL se inyecta aquí).
"""

import os
import sys

import pgserver
import pytest


def main() -> int | str | None:
    server = pgserver.get_server("/tmp/ocpi-pgtest")
    os.environ["TEST_DATABASE_URL"] = server.get_uri()
    args = sys.argv[1:] or ["-m", "postgres_only"]
    return pytest.main(["--ds=config.settings.pgtest", *args])


if __name__ == "__main__":
    raise SystemExit(main())
