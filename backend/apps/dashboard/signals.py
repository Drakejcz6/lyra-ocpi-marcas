"""Señales de invalidación del cache del dashboard.

RNF de frescura: cualquier cambio de estado de un `Exam` (transiciones de
análisis de IA, decisiones humanas, archivado) invalida el resumen cacheado
(`dashboard:summary:v1`) para que el siguiente GET recalcule en SQL.

Nota: `bulk_create` NO dispara `post_save`; la siembra masiva (seed_demo,
tests de performance) no penaliza la invalidación y el TTL de 60 s acota la
ventana de obsolescencia residual.
"""

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.dashboard.services import invalidate_dashboard_cache
from apps.exams.models import Exam

logger = logging.getLogger("ocpi.dashboard")


@receiver(post_save, sender=Exam, dispatch_uid="dashboard_invalidate_on_exam_save")
def invalidate_on_exam_save(sender: type[Exam], instance: Exam, **kwargs: object) -> None:
    """Invalida el resumen del panel al persistir cualquier Exam."""
    invalidate_dashboard_cache()
    logger.debug("Cache del dashboard invalidado por save de Exam %s", instance.pk)
