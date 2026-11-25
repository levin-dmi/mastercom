"""Конфигурация приложения учёта договоров."""

from django.apps import AppConfig


class IncomingConfig(AppConfig):
    # Django разрешает переопределять путь к полю строкой.
    default_auto_field = "django.db.models.BigAutoField"  # pyright: ignore[reportAssignmentType]
    name = "incoming"
