"""Проверки уведомления об изменениях на локальном почтовом backend."""

import pytest
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.management import call_command

from incoming.models import ChangeLog


@pytest.mark.django_db
def test_send_news_delivers_recent_change(mailoutbox: list[EmailMessage]) -> None:
    """Проверяет содержимое письма, отметку и отсутствие повторной отправки."""
    change = ChangeLog.objects.create(
        model="Платежи",
        user="Тестовый бухгалтер",
        action_on_model=ChangeLog.LogAction.UPDATE,
        data={"Номер платежа": "П-123", "Сумма": "50.00"},
    )
    recipient = "accountant@example.test"
    call_command("send_news", recipient)

    change.refresh_from_db()
    assert change.sent is True
    assert len(mailoutbox) == 1
    message = mailoutbox[0]
    assert isinstance(message, EmailMultiAlternatives)
    assert message.to == [recipient]
    assert message.subject == "Изменения в данных учета исполнения договоров"
    ((body, mime_type),) = message.alternatives
    assert mime_type == "text/html"
    for text in (
        "Тестовый бухгалтер",
        "Изменение в записи",
        "Платежи",
        "П-123",
        "50.00",
    ):
        assert text in body

    call_command("send_news", recipient)
    assert len(mailoutbox) == 1
