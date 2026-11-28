"""Signals del dominio de exámenes.

Hoy: precomputar ``Exam.phonetic_key`` en cada ``pre_save``. Se hace en una
señal (no en ``save()``) para que funcione con ``bulk_update``, con
``QuerySet.update()`` sobre ``trademark_name`` y desde cualquier caller
(admin, DRF, importador, scripts). El signal es la única fuente de verdad
del campo.

⚠️ ``bulk_create`` y ``QuerySet.update()`` NO disparan ``pre_save``. Si en
algún momento se hace un bulk sobre ``trademark_name``, hay que recalcular
explícitamente (o migrar a una data migration como la de
``00XX_add_phonetic_key``).

Nota arquitectónica: ``apps/dashboard/signals.py`` también escucha ``Exam``,
pero solo para invalidar el cache del panel. Este archivo NO se mezcla con
ese: cada app es dueña de sus señales.
"""

from __future__ import annotations

from django.db.models.signals import pre_save
from django.dispatch import receiver

from apps.common.phonetics import phonetic_key
from apps.exams.models import Exam


@receiver(pre_save, sender=Exam, dispatch_uid="exams_compute_phonetic_key")
def compute_phonetic_key(sender: type[Exam], instance: Exam, **kwargs: object) -> None:
    """Rellena ``Exam.phonetic_key`` a partir de ``trademark_name`` antes de guardar.

    Idempotente: recalcula siempre. Si el nombre no cambia, el valor es el
    mismo y ``Exam.save()`` con ``update_fields`` limitados por el caller
    puede optar por no incluirlo (el signal solo asigna el atributo; el
    ``UPDATE`` real lo decide el caller).
    """
    instance.phonetic_key = phonetic_key(instance.trademark_name) if instance.trademark_name else ""
