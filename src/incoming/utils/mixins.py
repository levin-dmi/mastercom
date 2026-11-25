"""Примеси представлений для проверки групп и журналирования изменений."""

from contextlib import AbstractContextManager
from typing import cast

from django.contrib.auth.mixins import UserPassesTestMixin
from django.db import transaction
from django.forms import Form
from django.http import HttpRequest, HttpResponseRedirect
from django.views.generic.edit import CreateView, DeleteView, UpdateView, View

from incoming.models import *


class LogCreateMixin(CreateView):
    """Добавление в CreateView фиксации действий по созданию новых записей.
    Во View должна быть указана переменная log_data со списком логгируемых полей"""

    log_data = []

    def form_valid(self, form):
        form.save()
        # data = {}
        # for k in self.log_data:
        #     if k.startswith('contract__'):
        #         ctr_k = k.replace('contract__', '')
        #         ctr = Contract.objects.get(pk=form.cleaned_data['contract'].pk)
        #         data[Contract._meta.get_field(ctr_k).verbose_name] = getattr(ctr, ctr_k)
        #     else:
        #         data[form.base_fields[k].label] = str(form.cleaned_data[k])
        data = get_log_data_from_form(form, self.log_data)
        # data =  {form.base_fields[k].label: str(form.cleaned_data[k]) for k in self.log_data}
        ChangeLog(
            model=form.Meta.model._meta.verbose_name_plural,
            user=f"{self.request.user.first_name} {self.request.user.last_name}",
            action_on_model=ChangeLog.LogAction.CREATE,
            data=data,
        ).save()

        return super().form_valid(form)


class LogUpdateMixin(UpdateView):
    """Добавление в UpdateView фиксации действий по обновлению записей.
    Во View должна быть указана переменная log_data с двумя списками: логгируемые полея новой записи
    и логгируемые поля старой записми"""

    log_data = [], []

    def form_valid(self, form):
        assert self.model is not None
        obj = self.model.objects.get(pk=self.kwargs["pk"])
        # old_data = {f"Старое значение - {obj._meta.get_field(k).verbose_name}":
        #                 str(getattr(obj, k)) for k in self.log_data[1]}
        old_data = get_log_data_from_object(obj, self.log_data[1])
        form.save()
        # data = {self.object._meta.get_field(k).verbose_name: str(getattr(self.object, k)) for k in self.log_data[0]}
        data = get_log_data_from_object(self.object, self.log_data[0])
        data.update(old_data)
        ChangeLog(
            model=self.object._meta.verbose_name_plural,
            user=f"{self.request.user.first_name} {self.request.user.last_name}",
            action_on_model=ChangeLog.LogAction.UPDATE,
            data=data,
        ).save()

        return super().form_valid(form)


class LogDeleteMixin(DeleteView):
    """Журналирует удаление записи с полями, указанными в log_data."""

    log_data = []

    # Basedpyright ошибочно выводит Never для методов DeleteView без аннотаций.
    def form_valid(self, form: Form) -> HttpResponseRedirect:  # pyright: ignore[reportIncompatibleMethodOverride]
        """Удаляет запись после подтверждения формы."""
        return self._delete_and_log()

    def delete(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, request: HttpRequest, *args: object, **kwargs: object
    ) -> HttpResponseRedirect:
        """Обрабатывает прямой запрос DELETE."""
        return self._delete_and_log()

    def _delete_and_log(self) -> HttpResponseRedirect:
        """Удаляет запись и сохраняет журнал в одной транзакции."""
        with cast(AbstractContextManager[None], transaction.atomic()):
            # Повторно загружаем запись под блокировкой на случай параллельного удаления.
            obj = self.get_object(queryset=self.get_queryset().select_for_update())
            self.object = obj
            success_url = self.get_success_url()
            change = ChangeLog(
                model=obj._meta.verbose_name_plural,
                user=f"{self.request.user.first_name} {self.request.user.last_name}",
                action_on_model=ChangeLog.LogAction.DELETE,
                data=get_log_data_from_object(obj, self.log_data),
            )
            obj.delete()
            change.save()
        return HttpResponseRedirect(success_url)


# Django добавляет _meta к классам моделей при их создании.
def get_log_data_from_form(form, data_list):
    data = {}
    for k in data_list:
        if k.startswith("contract__"):
            ctr_k = k.replace("contract__", "")
            ctr = Contract.objects.get(pk=form.cleaned_data["contract"].pk)
            label = Contract._meta.get_field(ctr_k).verbose_name  # pyright: ignore[reportAttributeAccessIssue]
            data[label] = str(getattr(ctr, ctr_k))
        else:
            data[form.base_fields[k].label] = str(form.cleaned_data[k])
    return data


def get_log_data_from_object(obj, data_list):
    data = {}
    for k in data_list:
        if k.startswith("contract__"):
            ctr_k = k.replace("contract__", "")
            ctr = obj.contract
            label = Contract._meta.get_field(ctr_k).verbose_name  # pyright: ignore[reportAttributeAccessIssue]
            data[label] = str(getattr(ctr, ctr_k))
        else:
            data[obj._meta.get_field(k).verbose_name] = str(getattr(obj, k))
    return data


class UserGroupTestMixin(UserPassesTestMixin, View):
    user_groups = []

    def test_func(self):
        return self.request.user.groups.filter(name__in=self.user_groups).exists()


# class AddCtxMixin(ContextMixin):
#     """Добавление переменных контекста. Если такая переменная существует в виде словаря,
#     словари объединяются. Иначе перезаписываем переменную"""
#     context_vars = {}
#
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         for context_var in self.context_vars:
#             if context_var in context:
#                 try:
#                     context[context_var].update(self.context_vars[context_var])
#                 except AttributeError:
#                     context[context_var] = self.context_vars[context_var]
#             else:
#                 context[context_var] = self.context_vars[context_var]
#
#         return context
