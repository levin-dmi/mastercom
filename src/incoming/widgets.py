"""Виджеты рабочих форм и фильтров."""

from typing import ClassVar

from django.forms import Select


class DocumentSearchSelect(Select):
    """Выбор договора или проекта с поиском по коду или номеру и названию."""

    option_template_name = "widgets/document_search_option.html"

    def __init__(self) -> None:
        """Помечает поле для подключения поиска в браузере."""
        super().__init__(attrs={"data-searchable": True})

    class Media:
        css: ClassVar[dict[str, tuple[str, ...]]] = {
            "all": (
                "https://cdn.jsdelivr.net/npm/tom-select@2.4.3/dist/css/tom-select.bootstrap5.min.css",
                "search-select.css",
            )
        }
        js = (
            "https://cdn.jsdelivr.net/npm/tom-select@2.4.3/dist/js/tom-select.complete.min.js",
            "search-select.js",
        )
