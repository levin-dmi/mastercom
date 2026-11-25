"""Начальное заполнение справочников и групп Mastercom."""

from contextlib import AbstractContextManager
from typing import cast

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from incoming.models import ActStatus, ContractStatus, PaymentStatus, PrepaidCloseMethod

REFERENCE_DATA = (
    (
        ActStatus.objects,
        (
            (0, "Запланирован"),
            (1, "На подписи"),
            (2, "Подписан"),
            (3, "Скан"),
            (4, "В архиве"),
        ),
    ),
    (
        ContractStatus.objects,
        (
            (0, "В разработке"),
            (1, "На подписи"),
            (2, "Подписан"),
            (3, "Скан"),
            (4, "В архиве"),
        ),
    ),
    (PaymentStatus.objects, ((0, "Оплачен"),)),
    (PrepaidCloseMethod.objects, ((0, "Пропорционально"), (1, "Из первых КС"))),
)


class Command(BaseCommand):
    """Создаёт отсутствующие справочные записи для запуска приложения."""

    help = "Создаёт недостающие статусы, способы зачёта аванса и рабочие группы."
    requires_migrations_checks = True

    def handle(self, *args: object, **options: object) -> None:
        """Добавляет отсутствующие значения, сохраняя существующие записи."""
        with cast(AbstractContextManager[None], transaction.atomic()):
            # Общая строка группы сериализует параллельные запуски команды.
            Group.objects.select_for_update().get_or_create(name="Доходы")
            Group.objects.get_or_create(name="Подрядчики")
            for manager, entries in REFERENCE_DATA:
                for key, name in entries:
                    if not manager.filter(key=key).exists():
                        manager.create(key=key, name=name)
        self.stdout.write("Справочники и группы готовы.")
