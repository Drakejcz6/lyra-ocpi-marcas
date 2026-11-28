"""Utilidades compartidas para las pruebas de concurrencia (threading + barrier).

Notas de entorno:
- En producción (PostgreSQL) `select_for_update` serializa los hilos con locks
  de fila y no se producen errores transitorios.
- En pruebas (SQLite en memoria compartida) el modo shared-cache devuelve
  `OperationalError: database table is locked` (SQLITE_LOCKED) cuando un hilo
  lee una tabla que otro está escribiendo; el busy-handler NO reintenta ese
  código. Es un artefacto del ENTORNO DE PRUEBAS, no del código bajo prueba
  (la transacción del servicio se revierte entera, sin estado parcial).

Por eso los POST concurrentes de estas pruebas usan `post_concurrent`:
mismo Idempotency-Key, reintento corto solo ante HTTP 500, y los asserts
verifican los INVARIANTES del hallazgo (una sola fila ganadora, código del
perdedor 4xx del contrato, sin 5xx residuales).
"""

import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from django.db import connections
from rest_framework.response import Response
from rest_framework.test import APIClient


def make_client(user: Any) -> APIClient:
    """APIClient autenticado independiente por hilo (evita estado compartido)."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def post_concurrent(
    client: APIClient,
    url: str,
    data: Any = None,
    *,
    idempotency_key: str | None = None,
    format: str = "json",
    attempts: int = 8,
) -> Response:
    """POST con la clave dada; reintenta solo ante 500 por lock transitorio de SQLite.

    El mismo Idempotency-Key hace el reintento seguro por construcción: la capa
    de idempotencia solo guarda respuestas 2xx, y un intento que falló con 500
    dejó la transacción revertida (no hay doble efecto). El backoff acumulado
    (~1.6 s) absorbe con holgura las colisiones SQLITE_LOCKED del entorno.
    """
    headers = {"Idempotency-Key": idempotency_key or str(uuid.uuid4())}
    response: Response | None = None
    for attempt in range(attempts):
        response = client.post(url, data, format=format, headers=headers)
        if response.status_code != 500:
            return response
        time.sleep(0.05 * (attempt + 1))
    assert response is not None  # attempts >= 1 garantiza respuesta
    return response


def run_threads(workers: list[Callable[[], None]]) -> None:
    """Lanza los workers con barrera sincronizada y cierra sus conexiones DB.

    La barrera maximiza la ventana de carrera real; el cierre de conexiones
    evita candados SQLite huérfanos entre tests.
    """
    barrier = threading.Barrier(len(workers), timeout=10)
    threads: list[threading.Thread] = []

    def wrapped(worker: Callable[[], None]) -> None:
        try:
            barrier.wait()
            worker()
        finally:
            connections.close_all()

    for worker in workers:
        thread = threading.Thread(target=wrapped, args=(worker,))
        threads.append(thread)
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    for thread in threads:
        if thread.is_alive():  # pragma: no cover - sólo si hay deadlock real
            raise AssertionError("Un hilo de concurrencia quedó bloqueado (>15s).")
