"""Fábrica de usuarios por rol para las pruebas (factory_boy)."""

import factory
from django.contrib.auth.hashers import make_password

from apps.accounts.models import Role, User


class UserFactory(factory.django.DjangoModelFactory):
    """Usuario con contraseña conocida y rol configurable."""

    class Meta:
        model = User
        django_get_or_create = ("username",)
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"usuario{n}")
    email = factory.LazyAttribute(lambda o: f"{o.username}@ocpi.cu")
    first_name = factory.Sequence(lambda n: f"Nombre{n}")
    last_name = factory.Sequence(lambda n: f"Apellido{n}")
    role = Role.EXAMINER
    password = factory.LazyFunction(lambda: make_password("OcpiExamen#2025"))

    class Params:
        plain_password = "OcpiExamen#2025"

    @factory.post_generation
    def set_plain_password(
        obj: User, create: bool, extracted: str | None, **kwargs: object
    ) -> None:  # noqa: FBT001
        """Re-hashea con la contraseña en texto plano si se aporta."""
        if extracted:
            obj.set_password(extracted)
            if create:
                obj.save(update_fields=["password"])
