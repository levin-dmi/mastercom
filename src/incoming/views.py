from copy import deepcopy
from typing import Any

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import FloatField, Q, Sum
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import TemplateView
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, DeleteView, UpdateView
from django.views.generic.list import ListView
from django_filters.views import FilterView

from incoming.utils.mixins import (
    LogCreateMixin,
    LogDeleteMixin,
    LogUpdateMixin,
    UserGroupTestMixin,
)

from .forms import *
from .models import *
from .services.calculations import *
from .utils.filters import ActFilter, ContractFilter, PaymentFilter
from .utils.form_navigation import FormNavigationMixin

CONTRACT_LIST_ENV = {
    "header": "Договоры",
    "create_url": "contract_add",
    "update_url": "contract_update",
    "delete_url": "contract_delete",
    "table_headers": ["Номер", "Дата", "Название", "Проект", "Сумма", "Статус"],
    "columns": [
        {"name": "number", "url": "contract_view"},
        {"name": "date"},
        {"name": "name"},
        {"name": "project"},
        {"name": "total_sum", "currency": True},
        {"name": "status"},
    ],
}


class AnalyticView(UserGroupTestMixin, TemplateView):
    """Показывает сводку клиентских договоров по статусу проекта."""

    user_groups = ["Доходы"]
    template_name = "analytic.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Выбирает статус проектов из параметров запроса."""
        context = super().get_context_data(**kwargs)
        choices = {"active": "Активные", "closed": "Закрытые", "all": "Все"}
        status = self.request.GET.get("project_status", "active")
        if status not in choices:
            status = "active"
        context["env"] = {"header": "Аналитика"}
        context["project_status_choices"] = choices.items()
        context["project_status"] = status
        context["objs"] = ContractAnalyticService.calc_contract_list_data(
            project_active=None if status == "all" else status == "active"
        )
        return context


class ProjectsView(UserGroupTestMixin, ListView):
    user_groups = ["Доходы"]
    model = Project
    template_name = "list_view2.html"
    context_object_name = "objs"
    extra_context = {
        "env": {
            "header": "Проекты",
            "create_url": "project_add",
            "update_url": "project_update",
            "delete_url": "project_delete",
            "table_headers": ["Код проекта", "Наименование", "Активный"],
            "columns": [
                {"name": "key", "url": "project_view"},
                {"name": "name"},
                {"name": "is_active", "boolean": True},
            ],
        }
    }


class ProjectDetailView(UserGroupTestMixin, DetailView):
    """Показывает карточку проекта и его клиентские договоры."""

    user_groups = ["Доходы"]
    model = Project
    template_name = "projects/project_view.html"
    extra_context = {"contract_table": CONTRACT_LIST_ENV}

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Добавляет клиентские договоры открытого проекта."""
        context = super().get_context_data(**kwargs)
        context["contracts"] = Contract.objects.filter(
            project=context["project"], contract_type=Contract.ContractType.SALE
        ).select_related("project", "status")
        return context


class ProjectCreateView(FormNavigationMixin, UserGroupTestMixin, CreateView):
    user_groups = ["Доходы"]
    template_name = "projects/project_create.html"
    form_class = ProjectForm
    success_url = reverse_lazy("projects")
    extra_content = {"env": {"header": "Новый проект"}}


class ProjectUpdateView(FormNavigationMixin, UserGroupTestMixin, UpdateView):
    user_groups = ["Доходы"]
    model = Project
    template_name = "projects/project_update.html"
    form_class = ProjectForm
    success_url = reverse_lazy("projects")


# Basedpyright выводит Never для метода get_success_url в Django DeleteView.
class ProjectDeleteView(FormNavigationMixin, UserGroupTestMixin, DeleteView):  # pyright: ignore[reportIncompatibleMethodOverride]
    user_groups = ["Доходы"]
    model = Project
    template_name = "projects/project_delete.html"
    success_url = reverse_lazy("projects")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["undeleted_contracts"] = Contract.objects.filter(
            project=context["object"]
        )
        return context


class ContractsView(UserGroupTestMixin, FilterView):
    user_groups = ["Доходы"]
    template_name = "list_view2.html"
    context_object_name = "objs"
    filterset_class = ContractFilter
    extra_context = {"env": CONTRACT_LIST_ENV}
    queryset = Contract.objects.filter(contract_type=Contract.ContractType.SALE)


class ContractDetailView(UserGroupTestMixin, DetailView):
    user_groups = ["Доходы"]
    model = Contract
    template_name = "contracts/contract_view.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        header = f"Договор №{context['object'].number} от {context['object'].date}"
        context["env"] = {"header": header}
        calc = ContractAnalyticService().calculate(context["object"].pk)
        context.update(calc)
        return context


class ContractCreateView(
    FormNavigationMixin, UserGroupTestMixin, LogCreateMixin, CreateView
):
    user_groups = ["Доходы"]
    template_name = "contracts/contract_create.html"
    form_class = ContractForm
    success_url = reverse_lazy("contracts")
    log_data = ["number", "date", "total_sum", "contract_type"]
    initial = {"contract_type": Contract.ContractType.SALE}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["env"] = {"headr": "Новый договор"}
        if "project_id" in context["view"].kwargs:
            context["form"].initial["project"] = context["view"].kwargs["project_id"]
        return context


class ContractUpdateView(
    FormNavigationMixin, UserGroupTestMixin, LogUpdateMixin, UpdateView
):
    user_groups = ["Доходы"]
    model = Contract
    template_name = "contracts/contract_update.html"
    form_class = ContractForm
    success_url = reverse_lazy("contracts")
    log_data = ["number", "date", "total_sum", "contract_type"], ["total_sum"]


class ContractDeleteView(FormNavigationMixin, UserGroupTestMixin, LogDeleteMixin):  # pyright: ignore[reportIncompatibleMethodOverride]
    user_groups = ["Доходы"]
    model = Contract
    template_name = "contracts/contract_delete.html"
    success_url = reverse_lazy("contracts")
    log_data = ["number", "date", "total_sum", "contract_type"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        undeleted_acts = Act.objects.filter(contract=context["object"])
        undeleted_payments = Payment.objects.filter(contract=context["object"])
        context["undeleted_acts"] = undeleted_acts
        context["undeleted_payments"] = undeleted_payments
        return context


class ActsView(UserGroupTestMixin, FilterView):
    user_groups = ["Доходы"]
    template_name = "list_view2.html"
    context_object_name = "objs"
    filterset_class = ActFilter
    queryset = Act.objects.filter(contract__contract_type=Contract.ContractType.SALE)
    extra_context = {
        "env": {
            "header": "Акты",
            "create_url": "act_add",
            "update_url": "act_update",
            "delete_url": "act_delete",
            "table_headers": ["Номер", "Дата", "Договор", "Сумма", "Статус"],
            "columns": [
                {"name": "number", "url": "act_view"},
                {"name": "date"},
                {"name": "contract"},
                {"name": "total_sum", "currency": True},
                {"name": "status"},
            ],
        }
    }


class ActDetailView(UserGroupTestMixin, DetailView):
    user_groups = ["Доходы"]
    model = Act
    template_name = "acts/act_view.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["calc"] = ContractAnalyticService().calc_act(context["object"].pk)
        return context


class ActCreateView(
    FormNavigationMixin, UserGroupTestMixin, LogCreateMixin, CreateView
):
    user_groups = ["Доходы"]
    template_name = "acts/act_create.html"
    form_class = ActForm
    success_url = reverse_lazy("acts")
    detail_route = "act_view"
    log_data = ["number", "date", "total_sum", "contract__contract_type"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if "contract_id" in context["view"].kwargs:
            context["form"].initial["contract"] = context["view"].kwargs["contract_id"]
        return context

    def get_success_url(self) -> str:
        """Открывает карточку нового акта по отдельной кнопке."""
        if self.request.POST.get("open_record") == "1":
            assert self.object is not None
            return reverse(
                self.detail_route,
                kwargs={"pk": self.object.pk},
                query={"return_to": source} if (source := self._return_to()) else None,
            )
        return super().get_success_url()


class ActUpdateView(
    FormNavigationMixin, UserGroupTestMixin, LogUpdateMixin, UpdateView
):
    user_groups = ["Доходы"]
    model = Act
    template_name = "acts/act_update.html"
    form_class = ActForm
    success_url = reverse_lazy("acts")
    log_data = ["number", "date", "total_sum", "contract__contract_type"], ["total_sum"]


class ActDeleteView(FormNavigationMixin, UserGroupTestMixin, LogDeleteMixin):  # pyright: ignore[reportIncompatibleMethodOverride]
    user_groups = ["Доходы"]
    model = Act
    template_name = "acts/act_delete.html"
    success_url = reverse_lazy("acts")
    log_data = ["number", "date", "total_sum", "contract__contract_type"]


class PaymentsView(UserGroupTestMixin, FilterView):
    user_groups = ["Доходы"]
    template_name = "list_view2.html"
    context_object_name = "objs"
    filterset_class = PaymentFilter
    queryset = Payment.objects.filter(
        contract__contract_type=Contract.ContractType.SALE
    )
    extra_context = {
        "env": {
            "header": "Оплаты",
            "create_url": "payment_add",
            "update_url": "payment_update",
            "delete_url": "payment_delete",
            "table_headers": [
                "Номер платежа",
                "Дата",
                "Договор",
                "Сумма",
                "В т.ч. аванс",
                "В т.ч. возврат удержаний",
            ],
            "columns": [
                {"name": "number", "url": "payment_view"},
                {"name": "date"},
                {"name": "contract"},
                {"name": "total_sum", "currency": True},
                {"name": "prepaid_sum", "currency": True},
                {"name": "retention_sum", "currency": True},
            ],
        }
    }


class PaymentDetailView(UserGroupTestMixin, DetailView):
    user_groups = ["Доходы"]
    model = Payment
    template_name = "payments/payment_view.html"


class PaymentCreateView(
    FormNavigationMixin, UserGroupTestMixin, LogCreateMixin, CreateView
):
    user_groups = ["Доходы"]
    template_name = "payments/payment_create.html"
    form_class = PaymentForm
    success_url = reverse_lazy("payments")
    log_data = ["number", "date", "total_sum", "contract__contract_type"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"].initial["status"] = PaymentStatus.objects.get(
            key=PaymentStatusType.paid.value
        )
        if "contract_id" in context["view"].kwargs:
            context["form"].initial["contract"] = context["view"].kwargs["contract_id"]
        return context


class PaymentUpdateView(
    FormNavigationMixin, UserGroupTestMixin, LogUpdateMixin, UpdateView
):
    user_groups = ["Доходы"]
    model = Payment
    template_name = "payments/payment_update.html"
    form_class = PaymentForm
    success_url = reverse_lazy("payments")
    log_data = ["number", "date", "total_sum", "contract__contract_type"], ["total_sum"]


class PaymentDeleteView(FormNavigationMixin, UserGroupTestMixin, LogDeleteMixin):  # pyright: ignore[reportIncompatibleMethodOverride]
    user_groups = ["Доходы"]
    model = Payment
    template_name = "payments/payment_delete.html"
    success_url = reverse_lazy("payments")
    log_data = ["number", "date", "total_sum", "contract__contract_type"]


class PartnerSectionMixin(UserGroupTestMixin):
    """Задаёт группу доступа и имена маршрутов справочника в разделе."""

    user_groups = ["Подрядчики"]
    partner_urls = {
        "create_url": "partner_add",
        "view_url": "partner_view",
        "update_url": "partner_update",
        "delete_url": "partner_delete",
    }


class PartnersView(PartnerSectionMixin, ListView):
    """Показывает список партнеров и ссылки на действия в текущем разделе."""

    model = Organizations
    template_name = "list_view2.html"
    context_object_name = "objs"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Передаёт шаблону список колонок и адреса действий."""
        context = super().get_context_data(**kwargs)
        context["env"] = {
            "header": "Партнеры",
            **self.partner_urls,
            "table_headers": ["ИНН", "Наименование", "Собственная организация"],
            "columns": [
                {"name": "inn", "url": self.partner_urls["view_url"]},
                {"name": "name"},
                {"name": "is_own", "boolean": True},
            ],
        }
        return context


class PartnerDetailView(PartnerSectionMixin, DetailView):
    model = Organizations
    context_object_name = "partner"
    template_name = "partners/partner_view.html"


class PartnerCreateView(FormNavigationMixin, PartnerSectionMixin, CreateView):
    template_name = "create.html"
    form_class = PartnerForm
    success_url = reverse_lazy("partners")
    extra_context = {
        "env": {
            "header": "Новый партнер",
        }
    }


class PartnerUpdateView(FormNavigationMixin, PartnerSectionMixin, UpdateView):
    model = Organizations
    template_name = "create.html"
    form_class = PartnerForm
    success_url = reverse_lazy("partners")
    extra_context = {
        "env": {
            "header": "Обновить данные партнера",
        }
    }


class PartnerDeleteView(FormNavigationMixin, PartnerSectionMixin, DeleteView):  # pyright: ignore[reportIncompatibleMethodOverride]
    model = Organizations
    template_name = "partners/partner_delete.html"
    success_url = reverse_lazy("partners")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["env"] = {"header": "Удалить партнера"}
        context["undeleted_contracts"] = Contract.objects.filter(
            Q(partner=context["object"]) | Q(own_organization=context["object"])
        )
        return context


class ContractsContractorView(ContractsView):
    user_groups = ["Подрядчики"]
    queryset = Contract.objects.filter(contract_type=Contract.ContractType.BUY)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["env"] = deepcopy(context["env"])
        context["env"]["columns"][0]["url"] = "contract_contractor_view"
        context["env"]["create_url"] = "contract_contractor_add"
        context["env"]["update_url"] = "contract_contractor_update"
        context["env"]["delete_url"] = "contract_contractor_delete"
        return context


class ContractContractorDetailView(ContractDetailView):
    user_groups = ["Подрядчики"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        header = f"Договор №{context['object'].number} от {context['object'].date}  [{context['object'].partner}]"
        context["env"]["header"] = header
        return context


class ContractContractorCreateView(ContractCreateView):
    user_groups = ["Подрядчики"]
    form_class = ContractForm
    success_url = reverse_lazy("contracts_contractor")
    initial = {"contract_type": Contract.ContractType.BUY}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if "partner_id" in context["view"].kwargs:
            context["form"].initial["partner"] = context["view"].kwargs["partner_id"]
        return context


class ContractContractorUpdateView(ContractUpdateView):
    user_groups = ["Подрядчики"]
    success_url = reverse_lazy("contracts_contractor")


class ContractContractorDeleteView(ContractDeleteView):
    user_groups = ["Подрядчики"]
    success_url = reverse_lazy("contracts_contractor")


class ActContractorView(ActsView):
    user_groups = ["Подрядчики"]
    queryset = Act.objects.filter(contract__contract_type=Contract.ContractType.BUY)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["env"] = deepcopy(context["env"])
        context["env"]["columns"][0]["url"] = "act_contractor_view"
        context["env"]["create_url"] = "act_contractor_add"
        context["env"]["update_url"] = "act_contractor_update"
        context["env"]["delete_url"] = "act_contractor_delete"
        return context


class ActContractorDetailView(LoginRequiredMixin, DetailView):
    user_groups = ["Подрядчики"]
    model = Act
    template_name = "acts/act_view.html"


class ActContractorCreateView(ActCreateView):
    user_groups = ["Подрядчики"]
    form_class = ActContractorForm

    success_url = reverse_lazy("acts_contractor")
    detail_route = "act_contractor_view"


class ActContractorUpdateView(ActUpdateView):
    user_groups = ["Подрядчики"]
    form_class = ActContractorForm
    success_url = reverse_lazy("acts_contractor")


class ActContractorDeleteView(ActDeleteView):
    user_groups = ["Подрядчики"]
    success_url = reverse_lazy("acts_contractor")


class PaymentContractorView(PaymentsView):
    user_groups = ["Подрядчики"]
    queryset = Payment.objects.filter(contract__contract_type=Contract.ContractType.BUY)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["env"] = deepcopy(context["env"])
        context["env"]["columns"][0]["url"] = "payment_contractor_view"
        context["env"]["create_url"] = "payment_contractor_add"
        context["env"]["update_url"] = "payment_contractor_update"
        context["env"]["delete_url"] = "payment_contractor_delete"
        return context


class PaymentContractorDetailView(PaymentDetailView):
    user_groups = ["Подрядчики"]


class PaymentContractorCreateView(PaymentCreateView):
    user_groups = ["Подрядчики"]
    form_class = PaymentContractorForm
    success_url = reverse_lazy("payments_contractor")


class PaymentContractorUpdateView(PaymentUpdateView):
    user_groups = ["Подрядчики"]
    form_class = PaymentContractorForm
    success_url = reverse_lazy("payments_contractor")


class PaynmentContractorDeleteView(PaymentDeleteView):
    user_groups = ["Подрядчики"]
    success_url = reverse_lazy("payments_contractor")


class AnalyticContractorView(UserGroupTestMixin, TemplateView):
    """Показывает сводку договоров по подрядчикам."""

    user_groups = ["Подрядчики"]
    template_name = "analytic.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Передаёт в шаблон сводку по контрагентам."""
        context = super().get_context_data(**kwargs)
        context["env"] = {"header": "Аналитика по подрядчикам"}
        objs = ContractAnalyticService().calc_partner_list_data()
        context["objs"] = objs
        return context


# @login_required()
# def analytic_contractor(request):
#     objs = ContractAnalyticService().calc_contract_list_data()
#     env = {'header': 'Аналитика'}
#     context = {'objs': objs, 'env': env, }
#     return render(request, 'analytic.html', context)


def redirect_to_incoming(request):
    if request.user.groups.filter(name="Доходы").exists():
        response = redirect("/incoming/")
    elif request.user.groups.filter(name="Подрядчики").exists():
        response = redirect("/incoming/ctr/analytic_contractor/")
    else:
        response = redirect("/accounts/login/")
    return response


def act_sum_for_contract(contract_pk: int, field: str) -> float:
    act_sum = Act.objects.aggregate(
        sum=Sum(field, output_field=FloatField(), filter=Q(contract__pk=contract_pk))
    )["sum"]
    return float(act_sum or 0)


def payment_sum_for_contract(contract_pk: int, field: str) -> float:
    act_sum = Payment.objects.aggregate(
        sum=Sum(field, output_field=FloatField(), filter=Q(contract__pk=contract_pk))
    )["sum"]
    return float(act_sum or 0)
