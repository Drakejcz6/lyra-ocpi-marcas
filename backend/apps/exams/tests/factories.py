"""Fábricas del dominio de exámenes: solicitante, apoderado, examen y productos."""

from datetime import date, timedelta
from typing import cast

import factory
from django.utils import timezone

from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatus, Representative, SignType


class ApplicantFactory(factory.django.DjangoModelFactory):
    """Solicitante con PII de prueba (tax_id se cifra al persistir)."""

    class Meta:
        model = Applicant
        skip_postgeneration_save = True

    name = factory.Sequence(lambda n: f"Solicitante Cubano {n} S.A.")
    tax_id = factory.Sequence(lambda n: f"CU-830{n:04d}")
    address = factory.Sequence(lambda n: f"Calle {n} No. {n}, La Habana")
    country = "CU"
    phone = factory.Sequence(lambda n: f"+53 5 {n:07d}")
    email = factory.Sequence(lambda n: f"solicitante{n}@example.cu")


class RepresentativeFactory(factory.django.DjangoModelFactory):
    """Apoderado con poder notarial ANTERIOR a la presentación (válido)."""

    class Meta:
        model = Representative
        skip_postgeneration_save = True

    name = factory.Sequence(lambda n: f"Apoderado {n}")
    document_id = factory.Sequence(lambda n: f"CI-{n:09d}")
    firm = "Bufete Habana Legal"
    power_number = factory.Sequence(lambda n: f"P-2024-{n:04d}")
    power_date = date(2024, 6, 1)


class ExamFactory(factory.django.DjangoModelFactory):
    """Examen PENDING con solicitante, apoderado válido y productos Niza.

    Kwargs de llamada (post_generation, sin Params para no pisar la declaración):
    - products: lista [(término, clase)] de productos (default 1 producto cl. 25).
    - representative_power_date: fecha del poder a fijar tras crear el examen.
    """

    class Meta:
        model = Exam
        skip_postgeneration_save = True

    file_number = factory.Sequence(lambda n: f"OS-2025-{n:05d}")
    trademark_name = factory.Sequence(lambda n: f"MARCA TEST {n}")
    sign_type = SignType.WORD
    sign_description = "Marca denominativa en caracteres de color negro."
    applicant = factory.SubFactory(ApplicantFactory)
    representative = factory.SubFactory(RepresentativeFactory)
    niza_class = 25
    status = ExamStatus.PENDING
    filed_at = factory.LazyFunction(lambda: timezone.now().date() - timedelta(days=5))
    assigned_to = None

    @factory.post_generation
    def products(
        obj: Exam,
        create: bool,
        extracted: list[tuple[str, int]] | None,
        **kwargs: object,
    ) -> None:  # noqa: FBT001
        """Crea los ExamProduct (lista [(término, clase)] o un producto por defecto)."""
        terms = extracted if extracted is not None else [("Calzado deportivo", 25)]
        for term, niza_class in terms:
            ExamProduct.objects.create(exam=obj, term=term, niza_class=niza_class)

    @factory.post_generation
    def representative_power_date(
        obj: Exam, create: bool, extracted: date | None, **kwargs: object
    ) -> None:  # noqa: FBT001
        """Fija la fecha del poder cuando la llamada la indica (poder inválido)."""
        if extracted is not None and obj.representative is not None:
            obj.representative.power_date = extracted
            obj.representative.save(update_fields=["power_date"])


def build_exam_without_representative(**kwargs: object) -> Exam:
    """Atajo de fábrica: examen sin representante (representative_power_date=None)."""
    exam = cast(Exam, ExamFactory(**kwargs))
    exam.representative = None
    exam.save(update_fields=["representative", "updated_at"])
    return exam
