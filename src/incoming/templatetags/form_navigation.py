"""Ссылки на формы и карточки с адресом страницы-источника."""

from urllib.parse import urlencode

from django import template
from django.http import HttpRequest
from django.urls import reverse

register = template.Library()


@register.simple_tag
def row_anchor(pk: int) -> str:
    """Возвращает якорь строки списка."""
    return f"row-{pk}"


@register.simple_tag
def source_link(
    request: HttpRequest,
    route: str,
    pk: int | None = None,
    anchor: str = "",
) -> str:
    """Добавляет исходную страницу и при необходимости якорь строки."""
    source = request.get_full_path()
    if anchor:
        source = f"{source}#{anchor}"
    path = reverse(route, args=() if pk is None else (pk,))
    return f"{path}?{urlencode({'return_to': source})}"
