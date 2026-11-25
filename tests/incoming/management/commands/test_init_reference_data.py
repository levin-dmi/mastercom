"""Проверки заполнения справочников и групп на чистой базе."""

from django.contrib.auth.models import Group
from django.core.management import call_command
from pytest import mark

from incoming.models import PaymentStatus


@mark.django_db
def test_init_reference_data_preserves_existing_records() -> None:
    """Повторный запуск дополняет справочники и сохраняет пользовательские названия."""
    call_command("init_reference_data")
    paid = PaymentStatus.objects.get(key=0)
    assert paid.name == "Оплачен"
    assert set(Group.objects.values_list("name", flat=True)) == {"Доходы", "Подрядчики"}

    PaymentStatus.objects.filter(pk=paid.pk).update(name="Платёж проведён")
    call_command("init_reference_data")

    assert PaymentStatus.objects.get(key=0).name == "Платёж проведён"
    assert Group.objects.count() == 2
