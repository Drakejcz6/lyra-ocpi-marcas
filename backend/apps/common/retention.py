"""Núcleo transversal de retención de datos (hallazgo P2.5).

`PurgeReport` es el contrato interno de los servicios de purga (feedback y
batch): un dato puro, congelado y serializable con `dataclasses.asdict` para
las respuestas de los comandos de gestión (`purge_old_feedback`,
`purge_old_batch_results`) y de las tareas de beat. Vive en `apps.common`
porque lo consumen dos apps sin acoplarlas entre sí.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PurgeReport:
    """Resultado auditable de una ejecución de purga.

    Attributes:
        scope: dominio de la purga ("feedback" | "batch_results").
        dry_run: True si solo se contaron candidatos (seguro por defecto).
        cutoff: instante límite de la ventana (None si la retención es
            indefinida, p. ej. RETENTION_FEEDBACK_DAYS=None).
        candidates: registros que CALZAN con la política en el instante dado.
        affected: registros realmente anonimizados/eliminados (0 en dry-run).
        skipped_reason: motivo si la política no aplica (ventana None).
    """

    scope: str
    dry_run: bool
    cutoff: datetime | None
    candidates: int
    affected: int
    skipped_reason: str = ""
