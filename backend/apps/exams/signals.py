"""Signals del dominio de exámenes.

Receptores:

1. ``compute_phonetic_key``: precomputa ``Exam.phonetic_key`` en cada
   ``pre_save``. Se hace en una señal (no en ``save()``) para que funcione
   con ``bulk_update``, con ``QuerySet.update()`` sobre ``trademark_name`` y
   desde cualquier caller (admin, DRF, importador, scripts). El signal es la
   única fuente de verdad del campo.

2. ``assign_created_by_if_examiner``: auto-asigna ``Exam.assigned_to`` al
   creador cuando el creador es EXAMINER, para que un examen creado desde
   la UI por un examinador sea visible para él sin que un SUPERVISOR tenga
   que asignarlo manualmente. Complementa la política de acceso de
   ``apps.common.exam_access``: los exámenes huérfanos (``assigned_to IS
   NULL``) siguen siendo visibles para todos los EXAMINER, pero los que
   tienen dueño solo los ve su dueño (o un SUPERVISOR).

⚠️ ``bulk_create`` y ``QuerySet.update()`` NO disparan ``pre_save``. Si en
algún momento se hace un bulk sobre ``trademark_name``, hay que recalcular
explícitamente (o migrar a una data migration como la de
``00XX_add_phonetic_key``). Lo mismo aplica a ``assigned_to``: si se
re-asigna masivamente, hacerlo con ``save()`` por instancia o con un
``update()`` + invalidación de cache explícita.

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


@receiver(
    pre_save,
    sender=Exam,
    dispatch_uid="exams_assign_created_by_if_examiner",
)
def assign_created_by_if_examiner(sender: type[Exam], instance: Exam, **kwargs: object) -> None:
    """Auto-asigna ``assigned_to = created_by`` si el creador es EXAMINER.

    Reglas (en orden de evaluación):

    - ``assigned_to`` ya definido → no se toca. La asignación manual de un
      SUPERVISOR (o de un script de reparto) manda sobre la automática.
    - ``created_by`` es ``NULL`` (import masivo, scripts sin usuario) → no
      se toca. El examen queda huérfano y, por la política de
      ``apps.common.exam_access``, visible para todos los EXAMINER. Un
      SUPERVISOR podrá asignarlo después.
    - ``created_by.role != "EXAMINER"`` → no se toca. Un examen creado por
      un SUPERVISOR/ADMIN queda huérfano a propósito, para que el reparto
      sea explícito y no se “herede” por accidente.
    - ``created_by.role == "EXAMINER"`` → se asigna al creador. El
      examinador ve inmediatamente el examen que acaba de crear.

    No se llama a ``save()`` dentro del receptor: solo se muta el atributo
    ``instance.assigned_to_id``. El ``UPDATE`` real lo hará el
    ``save()`` del caller, respetando su ``update_fields``.
    """
    if instance.assigned_to_id is not None:
        return
    if instance.created_by_id is None:
        return
    creator = getattr(instance, "created_by", None)
    if creator is None:
        return
    if getattr(creator, "role", None) == "EXAMINER":
        instance.assigned_to_id = instance.created_by_id
