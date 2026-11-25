"""Проверки отложенной загрузки вариантов фильтра."""

from django.utils.module_loading import import_string


def test_list_filter_form_can_be_created_without_db() -> None:
    """Импорт и создание формы доступны до применения миграций."""
    form_class = import_string("incoming.forms.ListFilterForm")

    assert set(form_class().fields) == {"project", "contract"}
