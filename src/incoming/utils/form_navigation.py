"""Выбор адреса возврата из форм раздела."""

from typing import Any
from urllib.parse import parse_qs, urlsplit

from django.db.models import Model
from django.urls import Resolver404, ResolverMatch, resolve, reverse
from django.utils.functional import Promise
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic.base import ContextMixin, View
from django.views.generic.detail import DetailView
from django.views.generic.edit import DeleteView
from django.views.generic.list import MultipleObjectMixin


class FormNavigationMixin(ContextMixin, View):
    """Возвращает пользователя на исходную страницу текущего раздела."""

    success_url: str | Promise

    def _view_at(self, url: str) -> ResolverMatch | None:
        """Находит представление списка, сводки или карточки в текущем разделе."""
        if not url.startswith("/") or "\\" in url:
            return None
        if not url_has_allowed_host_and_scheme(url, allowed_hosts=set()):
            return None
        path = urlsplit(url).path
        income_home = reverse("index")
        section = str(self.success_url).rsplit("/", 2)[0] + "/"
        try:
            match = resolve(path)
        except Resolver404:
            return None
        if path == income_home and section == f"{income_home}inc/":
            return match
        if not path.startswith(section):
            return None
        view_class = getattr(match.func, "view_class", None)
        if match.url_name == "analytic_contractor" or (
            view_class and issubclass(view_class, (DetailView, MultipleObjectMixin))
        ):
            return match
        return None

    def _return_to(self) -> str:
        """Читает источник из данных формы или адреса её открытия."""
        data = self.request.POST if self.request.method == "POST" else self.request.GET
        url = data.get("return_to", "")
        return url if self._view_at(url) else ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Передаёт адрес для повторной отправки и отмены."""
        context = super().get_context_data(**kwargs)
        source = self._return_to()
        context["return_to"] = source
        context["cancel_url"] = source or str(self.success_url)
        return context

    def _after_card_delete(self, source: str, deleted: Model) -> str:
        """Выбирает существующий источник карточки после удаления записи."""
        parent = parse_qs(urlsplit(source).query).get("return_to", [""])[0]
        match = self._view_at(parent)
        if not match:
            return ""
        model = getattr(getattr(match.func, "view_class", None), "model", None)
        pk = match.kwargs.get("pk")
        if model and pk is not None:
            if model is type(deleted) and pk == deleted.pk:
                return ""
            if not model._default_manager.filter(pk=pk).exists():
                return ""
        return parent

    def get_success_url(self) -> str:
        """Возвращает адрес страницы, доступной после завершения операции."""
        source = self._return_to()
        if source and isinstance(self, DeleteView):
            match = self._view_at(source)
            obj = self.object
            if (
                match
                and obj is not None
                and match.kwargs.get("pk") == obj.pk
                and getattr(match.func.view_class, "model", None) is type(obj)
            ):
                source = self._after_card_delete(source, obj)
            source = source.partition("#")[0]
        return source or str(self.success_url)
