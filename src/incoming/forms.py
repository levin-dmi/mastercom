"""Формы договоров, актов, платежей и фильтров."""

from decimal import Decimal
from typing import ClassVar, cast

from django.forms import ChoiceField, Form, ModelForm, ValidationError

from .models import *
from .widgets import DocumentSearchSelect


class ProjectForm(ModelForm):
    class Meta:
        model = Project
        fields = (
            "key",
            "name",
            "description",
            "is_active",
        )


class ContractForm(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contract_type"].disabled = True

    class Meta:
        model = Contract
        widgets: ClassVar[dict[str, type[DocumentSearchSelect]]] = {
            "project": DocumentSearchSelect
        }
        fields = (
            "number",
            "date",
            "partner",
            "own_organization",
            "contract_type",
            "name",
            "description",
            "project",
            "total_sum",
            "material_sum",
            "work_sum",
            "prepaid",
            "prepaid_close_method",
            "retention_percent",
            "status",
        )

    def clean_total_sum(self):
        total_sum = self.cleaned_data["total_sum"] or 0

        # Проверяем
        if (total_sum or 0) < Decimal(
            cast(str, self.data["material_sum"]) or 0
        ) + Decimal(cast(str, self.data["work_sum"]) or 0):
            raise ValidationError(
                "Общая сумма не может быть меньше сумм материалов и работ"
            )

        return self.cleaned_data["total_sum"]

    def clean_prepaid(self):
        prepaid_sum = self.cleaned_data["prepaid"] or 0

        # Проверяем
        if (prepaid_sum or 0) > Decimal(cast(str, self.data["total_sum"]) or 0):
            raise ValidationError("Сумма аванса не может быть больше общей суммы")

        return self.cleaned_data["prepaid"]

    def clean_material_sum(self):
        return self.cleaned_data["material_sum"] or 0

    def clean_work_sum(self):
        return self.cleaned_data["work_sum"] or 0


class ActForm(ModelForm):
    class Meta:
        model = Act
        widgets: ClassVar[dict[str, type[DocumentSearchSelect]]] = {
            "contract": DocumentSearchSelect
        }
        fields = (
            "number",
            "date",
            "contract",
            "total_sum",
            "material_sum",
            "work_sum",
            "status",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contract"].queryset = Contract.objects.filter(
            contract_type=Contract.ContractType.SALE
        )

    def clean_total_sum(self):
        total_sum = self.cleaned_data["total_sum"] or 0

        # Проверяем
        if (total_sum or 0) < Decimal(
            cast(str, self.data["material_sum"]) or 0
        ) + Decimal(cast(str, self.data["work_sum"]) or 0):
            raise ValidationError(
                "Общая сумма не может быть меньше сумм материалов и работ"
            )

        return self.cleaned_data["total_sum"]

    def clean_material_sum(self):
        return self.cleaned_data["material_sum"] or 0

    def clean_work_sum(self):
        return self.cleaned_data["work_sum"] or 0


class ActContractorForm(ActForm):
    def __init__(self, *args, **kwargs):
        super(ActForm, self).__init__(*args, **kwargs)
        self.fields["contract"].queryset = Contract.objects.filter(
            contract_type=Contract.ContractType.BUY
        )


class PaymentForm(ModelForm):
    class Meta:
        model = Payment
        widgets: ClassVar[dict[str, type[DocumentSearchSelect]]] = {
            "contract": DocumentSearchSelect
        }
        fields = (
            "number",
            "date",
            "contract",
            "total_sum",
            "prepaid_sum",
            "retention_sum",
            "status",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contract"].queryset = Contract.objects.filter(
            contract_type=Contract.ContractType.SALE
        )

    def clean_total_sum(self):
        total_sum = self.cleaned_data["total_sum"]

        # Проверяем
        if (total_sum or 0) < Decimal(
            cast(str, self.data["prepaid_sum"]) or 0
        ) + Decimal(cast(str, self.data["retention_sum"]) or 0):
            raise ValidationError(
                "Общая сумма не может быть меньше сумм аванса и возврата удержаний"
            )

        return total_sum

    def clean_prepaid_sum(self):
        return self.cleaned_data["prepaid_sum"] or 0

    def clean_retention_sum(self):
        return self.cleaned_data["retention_sum"] or 0


class PaymentContractorForm(PaymentForm):
    def __init__(self, *args, **kwargs):
        super(PaymentForm, self).__init__(*args, **kwargs)
        self.fields["contract"].queryset = Contract.objects.filter(
            contract_type=Contract.ContractType.BUY
        )


def _project_choices() -> list[tuple[str, str]]:
    """Возвращает актуальные значения фильтра по проекту."""
    return [("", "ВСЕ")] + [(str(obj.pk), str(obj)) for obj in Project.objects.all()]


def _contract_choices() -> list[tuple[str, str]]:
    """Возвращает актуальные значения фильтра по договору."""
    return [("", "ВСЕ")] + [(str(obj.pk), str(obj)) for obj in Contract.objects.all()]


class ListFilterForm(Form):
    """Загружает варианты при выводе или проверке выбранного значения."""

    project = ChoiceField(choices=_project_choices, required=False)
    contract = ChoiceField(choices=_contract_choices, required=False)


class PartnerForm(ModelForm):
    class Meta:
        model = Organizations
        fields = (
            "inn",
            "name",
            "is_own",
        )
