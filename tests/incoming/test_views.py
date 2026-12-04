"""Проверки пользовательских сценариев договоров, актов и оплат."""

import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from html import unescape
from http.cookies import SimpleCookie
from typing import Any, Protocol, cast
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import Client
from django.urls import reverse

from incoming.models import (
    Act,
    ActStatus,
    ChangeLog,
    Contract,
    ContractStatus,
    Organizations,
    Payment,
    PaymentStatus,
    PrepaidCloseMethod,
    Project,
)

pytestmark = pytest.mark.django_db
SALE = Contract.ContractType.SALE
BUY = Contract.ContractType.BUY
DOCUMENT_DATE = date(2024, 1, 1)


class _Response(Protocol):
    """Атрибуты HTTP-ответа, дополненного Django для тестов."""

    status_code: int
    content: bytes
    headers: Mapping[str, str]
    context: Mapping[str, Any]


class _Client(Protocol):
    """Используемые методы тестового клиента и их фактический тип ответа."""

    cookies: SimpleCookie

    def get(self, path: str, data: Mapping[str, object] | None = None) -> _Response:
        """Выполняет GET и возвращает ответ."""
        ...

    def post(
        self,
        path: str,
        data: Mapping[str, object] | None = None,
        *,
        headers: Mapping[str, str] | None = None,
    ) -> _Response:
        """Выполняет POST и возвращает ответ."""
        ...

    def delete(self, path: str) -> _Response:
        """Выполняет DELETE и возвращает ответ."""
        ...

    def force_login(self, user: User) -> None:
        """Устанавливает сессию для заданного пользователя."""
        ...


@pytest.fixture
def browser(client: Client) -> _Client:
    """Уточняет тип ответа, который тестовый клиент дополняет во время запроса."""
    return cast(_Client, client)


@pytest.fixture
def reference_data() -> None:
    """Заполняет справочники так же, как при первом запуске приложения."""
    call_command("init_reference_data")


@pytest.fixture
def control_documents(reference_data: None) -> dict[str, tuple[Contract, Act, Payment]]:
    """Воспроизводит оба набора договоров из первого шага плана."""
    project = Project.objects.create(key="P-01", name="Контрольный проект")
    partner = Organizations.objects.create(
        inn="1234567890", name="Контрольный контрагент"
    )
    company = Organizations.objects.create(
        inn="7700000001", name="Наша компания", is_own=True
    )
    cases = (
        (SALE, 400, 100, 0, 10, (120, 80), (70, 55, 5)),
        (BUY, 500, 120, 1, 5, (100, 200), (90, 80, 5)),
    )
    documents: dict[str, tuple[Contract, Act, Payment]] = {}
    for kind, total, advance, method, retention, act_sums, payment_sums in cases:
        contract = Contract.objects.create(
            number=f"К-{kind}",
            date=DOCUMENT_DATE,
            project=project,
            partner=partner,
            own_organization=company,
            contract_type=kind,
            total_sum=Decimal(total),
            material_sum=Decimal(total) / 4,
            work_sum=Decimal(total) * 3 / 4,
            prepaid=Decimal(advance),
            prepaid_close_method=PrepaidCloseMethod.objects.get(key=method),
            retention_percent=Decimal(retention),
            status=ContractStatus.objects.get(key=0),
        )
        acts = [
            Act.objects.create(
                number=f"А-{index}",
                contract=contract,
                date=DOCUMENT_DATE,
                total_sum=Decimal(amount),
                material_sum=Decimal(amount) / 4,
                work_sum=Decimal(amount) * 3 / 4,
                status=ActStatus.objects.get(key=4),
            )
            for index, amount in enumerate(act_sums)
        ]
        payments = [
            Payment.objects.create(
                number=f"П-{index}",
                contract=contract,
                date=DOCUMENT_DATE,
                total_sum=Decimal(amount),
                prepaid_sum=Decimal(amount if index == 0 else 0),
                retention_sum=Decimal(amount if index == 2 else 0),
                status=PaymentStatus.objects.get(key=0),
            )
            for index, amount in enumerate(payment_sums)
        ]
        documents[kind] = (contract, acts[0], payments[0])
    return documents


def _user(*groups: str, password: str | None = None) -> User:
    """Создаёт пользователя с указанными рабочими группами."""
    user = User.objects.create_user("tester", password=password)
    user.groups.set(Group.objects.filter(name__in=groups))
    return user


@pytest.mark.parametrize(
    ("status", "expected_names"),
    [
        (None, {"Контрольный проект"}),
        ("active", {"Контрольный проект"}),
        ("closed", {"Закрытый проект"}),
        ("all", {"Контрольный проект", "Закрытый проект"}),
    ],
)
def test_project_status_filter_in_analytics(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
    status: str | None,
    expected_names: set[str],
) -> None:
    """Проверяет выбранный статус и состав проектов на странице аналитики."""
    active_contract = control_documents[SALE][0]
    closed = Project.objects.create(key="P-01", name="Закрытый проект", is_active=False)
    Contract.objects.create(
        project=closed, own_organization=active_contract.own_organization
    )
    Contract.objects.create(
        project=None, own_organization=active_contract.own_organization
    )
    browser.force_login(_user("Доходы"))

    page = browser.get(reverse("index"), {"project_status": status} if status else {})

    assert page.status_code == 200
    assert {
        group["name"].name for group in page.context["objs"].values()
    } == expected_names
    html = page.content.decode()
    assert 'name="project_status"' in html
    for value, label in (
        ("active", "Активные"),
        ("closed", "Закрытые"),
        ("all", "Все"),
    ):
        selected = " selected" if value == (status or "active") else ""
        assert f'<option value="{value}"{selected}>{label}</option>' in html


def test_project_name_in_analytics_opens_project_detail(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Проверяет переход по названию проекта из аналитики в его карточку."""
    browser.force_login(_user("Доходы"))
    project = cast(Project, control_documents[SALE][0].project)
    page = browser.get(reverse("index")).content.decode()

    link = _action_link(page, reverse("project_view", args=[project.pk]))
    assert f'href="{link}">[P-01] Контрольный проект</a>' in page
    detail = browser.get(link)
    assert detail.status_code == 200
    assert detail.context["project"] == project


def test_project_analytics_shows_own_organization_below_contract_name(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Проверяет название собственной организации под ссылкой на договор."""
    contract, _, _ = control_documents[SALE]
    browser.force_login(_user("Доходы"))

    response = browser.get(reverse("index"))

    assert response.status_code == 200
    assert re.search(
        rf'<tr id="row-{contract.pk}"[^>]*>\s*<td>\s*'
        r"<a [^>]*>К-sale \(None\)</a>\s*"
        r'<div class="small text-muted">Наша компания</div>',
        response.content.decode(),
    )


@pytest.mark.parametrize("is_own", [False, True])
def test_partner_ownership_in_create_form_and_list(
    browser: _Client, reference_data: None, is_own: bool
) -> None:
    """Проверяет сохранение флажка организации и его отображение в списке."""
    browser.force_login(_user("Подрядчики"))
    url = reverse("partner_add")
    assert b'name="is_own"' in browser.get(url).content

    data = {"inn": "1234567890", "name": "Тестовая организация"}
    if is_own:
        data["is_own"] = "on"
    assert browser.post(url, data).status_code == 302
    assert Organizations.objects.get(inn=data["inn"]).is_own is is_own

    page = browser.get(reverse("partners")).content.decode()
    assert "<th>Собственная организация</th>" in page
    assert f"<td>{'Да' if is_own else 'Нет'}</td>" in page


@pytest.mark.parametrize(
    ("group", "section_url_name", "section"),
    [("Доходы", "index", "inc"), ("Подрядчики", "analytic_contractor", "ctr")],
)
def test_partners_navigation_and_actions_within_section(
    browser: _Client,
    reference_data: None,
    group: str,
    section_url_name: str,
    section: str,
) -> None:
    """Проверяет ссылки, доступ и возврат к списку партнеров в своем разделе."""
    browser.force_login(_user(group))
    partners_url = f"/incoming/{section}/partners/"
    add_url = f"{partners_url}add/"
    assert (
        f'href="{partners_url}"'
        in browser.get(reverse(section_url_name)).content.decode()
    )
    list_page = browser.get(partners_url).content.decode()
    assert re.search(rf'href="{partners_url}"\s+class="nav-link active"', list_page)
    assert _action_link(list_page, add_url)
    assert browser.get(add_url).status_code == 200

    data = {"inn": "1234567890", "name": "Тестовая организация"}
    assert browser.post(add_url, data).headers["Location"] == partners_url
    partner = Organizations.objects.get(inn=data["inn"])
    detail_url = f"{partners_url}view/{partner.pk}/"
    update_url = f"{partners_url}update/{partner.pk}/"
    delete_url = f"{partners_url}delete/{partner.pk}/"
    list_page = browser.get(partners_url).content.decode()
    detail_page = browser.get(detail_url).content.decode()
    assert _action_link(list_page, detail_url)
    for action_url in (update_url, delete_url):
        assert _action_link(list_page, action_url)
        assert _action_link(detail_page, action_url)
        assert browser.get(action_url).status_code == 200

    other_section = "ctr" if section == "inc" else "inc"
    for url in (partners_url, add_url, detail_url, update_url, delete_url):
        assert (
            browser.get(url.replace(f"/{section}/", f"/{other_section}/")).status_code
            == 403
        )

    assert (
        browser.post(update_url, {**data, "name": "Новое имя"}).headers["Location"]
        == partners_url
    )
    partner.refresh_from_db()
    assert partner.name == "Новое имя"
    assert browser.post(delete_url).headers["Location"] == partners_url
    assert not Organizations.objects.filter(pk=partner.pk).exists()


def test_project_activity_in_income_summary(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
) -> None:
    """Проверяет редактирование активности и её отображение в списке и сводке."""
    browser.force_login(_user("Доходы"))
    contract, _, _ = control_documents[SALE]
    project = cast(Project, contract.project)
    detail_url = reverse("project_view", args=[project.pk])
    update_url = reverse("project_update", args=[project.pk])
    index_url = reverse("index")
    list_url = reverse("projects")
    form_data = {"key": project.key, "name": project.name}

    assert project.is_active is True
    assert b'name="is_active"' in browser.get(update_url).content
    assert set(browser.get(index_url).context["objs"]) == {project.key}
    projects_page = browser.get(list_url).content.decode()
    assert "<th>Активный</th>" in projects_page
    assert "<td>Да</td>" in projects_page

    assert browser.post(update_url, form_data).status_code == 302
    project.refresh_from_db()
    assert project.is_active is False
    assert "Активный: </strong>Нет" in browser.get(detail_url).content.decode()
    assert browser.get(index_url).context["objs"] == {}
    assert "<td>Нет</td>" in browser.get(list_url).content.decode()

    assert browser.post(update_url, {**form_data, "is_active": "on"}).status_code == 302
    assert "Активный: </strong>Да" in browser.get(detail_url).content.decode()
    assert set(browser.get(index_url).context["objs"]) == {project.key}


def test_login_and_logout_with_csrf(reference_data: None) -> None:
    """Проверяет вход, кнопку выхода и обязательный POST с CSRF."""
    password = "local-test-password"
    user = _user("Доходы", password=password)
    browser = cast(_Client, Client(enforce_csrf_checks=True))
    login_url = reverse("login")
    logout_url = reverse("logout")
    browser.get(login_url)
    response = browser.post(
        login_url,
        {"username": user.username, "password": password},
        headers={"X-CSRFToken": browser.cookies["csrftoken"].value},
    )
    assert response.status_code == 302
    page = browser.get(reverse("index"))
    form = page.content.decode().partition(
        f'<form method="post" action="{logout_url}">'
    )[2]
    token = re.search(
        r'name="csrfmiddlewaretoken" value="([^"]+)"', form.partition("</form>")[0]
    )
    assert token is not None
    assert browser.get(logout_url).status_code == 405
    assert browser.post(logout_url).status_code == 403
    assert browser.get(reverse("index")).status_code == 200

    response = browser.post(logout_url, {"csrfmiddlewaretoken": token[1]})
    assert response.status_code == 302
    assert response.headers["Location"] == login_url
    assert browser.get(reverse("index")).status_code == 302


@pytest.mark.parametrize(
    ("groups", "sale_status", "buy_status"),
    [
        (("Доходы",), 200, 403),
        (("Подрядчики",), 403, 200),
        (("Доходы", "Подрядчики"), 200, 200),
        ((), 403, 403),
    ],
)
def test_document_permissions(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
    groups: tuple[str, ...],
    sale_status: int,
    buy_status: int,
) -> None:
    """Сверяет доступ к карточкам и формам с контрольной матрицей."""
    browser.force_login(_user(*groups))
    for kind, suffix, expected in (
        (SALE, "", sale_status),
        (BUY, "_contractor", buy_status),
    ):
        for route, obj in zip(
            ("contract", "act", "payment"), control_documents[kind], strict=True
        ):
            for action in ("view", "add", "update", "delete"):
                kwargs = {} if action == "add" else {"pk": obj.pk}
                url = reverse(f"{route}{suffix}_{action}", kwargs=kwargs)
                status = (
                    200 if (kind, route, action) == (BUY, "act", "view") else expected
                )
                assert browser.get(url).status_code == status, url


def test_contract_reconciliation_includes_undated_documents(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Проверяет порядок сверки и обороты при пустых датах акта и оплаты."""
    contract, act, payment = control_documents[SALE]
    later_date = date(2024, 1, 5)
    Act.objects.filter(contract=contract).exclude(pk=act.pk).update(date=later_date)
    Act.objects.filter(pk=act.pk).update(date=None)
    Payment.objects.filter(pk=payment.pk).update(date=None)
    browser.force_login(_user("Доходы"))

    detail = browser.get(reverse("contract_view", args=[contract.pk]))

    assert detail.status_code == 200
    rows = detail.context["recon"]
    assert [row["date"] for row in rows[:-2]] == [
        DOCUMENT_DATE,
        DOCUMENT_DATE,
        later_date,
        None,
        None,
    ]
    assert {row["doc"] for row in rows[-4:-2]} == {"Акт № А-0", "Платеж № П-0"}
    assert (rows[-2]["debet"], rows[-2]["kredit"]) == (200, 130)
    assert detail.content.decode().count("<td>Без даты</td>") == 2


def test_contract_and_summary_totals(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
) -> None:
    """Сверяет восемь контрольных сумм в карточках и их отражение в сводках."""
    browser.force_login(_user("Доходы", "Подрядчики"))
    for kind, view, summary, key, expected in (
        (SALE, "contract_view", "index", "P-01", (200, 130, 70, 130, 75, 30, 20, 15)),
        (
            BUY,
            "contract_contractor_view",
            "analytic_contractor",
            "1234567890",
            (300, 175, 125, 165, 85, 30, 15, 10),
        ),
    ):
        contract, _, _ = control_documents[kind]
        detail = browser.get(reverse(view, args=[contract.pk]))
        assert detail.status_code == 200
        data = detail.context
        acts, total_paid, balance, payable, debt, advance, accrued, retention = expected
        assert data["balance"] == [acts, total_paid, balance]
        assert data["recon"][-1]["debet"] == balance
        assert data["cashflow"][0][1:] == [payable, accrued]
        assert data["cashflow"][2] == [advance, debt, retention]

        response = browser.get(reverse(summary))
        assert response.status_code == 200
        groups = response.context["objs"]
        assert set(groups) == {key}
        for totals in (groups[key]["sum"], groups[key]["contracts"][contract.pk]):
            assert [
                totals["act_sum"],
                totals["pay_sum"],
                totals["debt_act_sum"],
                totals["debt_prepaid_sum"],
                totals["retention"],
            ] == [acts, total_paid, debt, advance, retention]


@pytest.mark.parametrize(
    ("kind", "suffix", "group"),
    [(SALE, "", "Доходы"), (BUY, "_contractor", "Подрядчики")],
)
def test_create_update_filter_and_delete_documents(
    browser: _Client, reference_data: None, kind: str, suffix: str, group: str
) -> None:
    """Проверяет обе ветки CRUD, фильтры и запись журнала при удалении."""
    browser.force_login(_user(group))
    project = Project.objects.create(key="P-01", name="Проект")
    partner = Organizations.objects.create(inn="1234567890", name="Контрагент")
    company = Organizations.objects.create(
        inn="7700000001", name="Наша компания", is_own=True
    )
    contract_data = {
        "number": "К-01",
        "date": str(DOCUMENT_DATE),
        "name": "Договор",
        "project": str(project.pk),
        "partner": str(partner.pk),
        "status": str(ContractStatus.objects.get(key=0).pk),
        "total_sum": "100",
        "material_sum": "25",
        "work_sum": "75",
        "prepaid": "20",
        "prepaid_close_method": str(PrepaidCloseMethod.objects.get(key=0).pk),
        "retention_percent": "5",
    }
    add_url = reverse(f"contract{suffix}_add")
    assert b'name="own_organization"' in browser.get(add_url).content
    for invalid_value in ("", str(partner.pk)):
        response = browser.post(
            add_url, {**contract_data, "own_organization": invalid_value}
        )
        assert "own_organization" in response.context["form"].errors
    contract_data["own_organization"] = str(company.pk)
    assert browser.post(add_url, contract_data).status_code == 302
    contract = Contract.objects.get(number="К-01")
    assert contract.own_organization == company
    assert contract.contract_type == kind
    act_data = {
        "number": "А-01",
        "date": str(DOCUMENT_DATE),
        "contract": str(contract.pk),
        "status": str(ActStatus.objects.get(key=4).pk),
        "total_sum": "40",
        "material_sum": "10",
        "work_sum": "30",
    }
    payment_data = {
        "number": "П-01",
        "date": str(DOCUMENT_DATE),
        "contract": str(contract.pk),
        "status": str(PaymentStatus.objects.get(key=0).pk),
        "total_sum": "30",
        "prepaid_sum": "10",
        "retention_sum": "0",
    }
    assert browser.post(reverse(f"act{suffix}_add"), act_data).status_code == 302
    assert (
        browser.post(reverse(f"payment{suffix}_add"), payment_data).status_code == 302
    )
    act = Act.objects.get(number="А-01")
    payment = Payment.objects.get(number="П-01")

    other_project = Project.objects.create(key="P-02", name="Другой проект")
    for route, obj, data, field, value in (
        ("contract", contract, contract_data, "project", project.pk),
        ("act", act, act_data, "contract__project", project.pk),
        ("payment", payment, payment_data, "contract__project", project.pk),
    ):
        update_url = reverse(f"{route}{suffix}_update", args=[obj.pk])
        assert (
            browser.post(update_url, {**data, "number": "Обновлено"}).status_code == 302
        )
        obj.refresh_from_db()
        assert cast(str, obj.number) == "Обновлено"
        list_url = reverse(f"{route}s{suffix}")
        response = browser.get(list_url, {field: value})
        assert list(response.context["objs"]) == [obj]
        response = browser.get(list_url, {field: other_project.pk})
        assert list(response.context["objs"]) == []

    deletions = ChangeLog.objects.filter(action_on_model=ChangeLog.LogAction.DELETE)
    for count, (route, obj) in enumerate(
        (("payment", payment), ("act", act), ("contract", contract)), start=1
    ):
        delete_url = reverse(f"{route}{suffix}_delete", args=[obj.pk])
        assert browser.get(delete_url).status_code == 200
        assert deletions.count() == count - 1
        assert browser.post(delete_url).status_code == 302
        assert deletions.count() == count
        assert browser.get(delete_url).status_code == 404


def test_delete_request_and_protected_delete(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
) -> None:
    """Проверяет прямое удаление и отсутствие записи журнала при отказе базы."""
    browser.force_login(_user("Доходы"))
    contract, act, _ = control_documents[SALE]

    with pytest.raises(ProtectedError):
        browser.post(reverse("contract_delete", args=[contract.pk]))
    assert Contract.objects.filter(pk=contract.pk).exists()
    assert not ChangeLog.objects.exists()

    assert browser.delete(reverse("act_delete", args=[act.pk])).status_code == 302
    assert not Act.objects.filter(pk=act.pk).exists()
    change = ChangeLog.objects.get()
    assert change.action_on_model == ChangeLog.LogAction.DELETE


def test_delete_rolls_back_when_log_cannot_be_saved(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
) -> None:
    """Сохраняет документ при ошибке записи журнала."""
    browser.force_login(_user("Доходы"))
    _, act, _ = control_documents[SALE]

    with (
        patch.object(ChangeLog, "save", side_effect=RuntimeError("Ошибка журнала")),
        pytest.raises(RuntimeError, match="Ошибка журнала"),
    ):
        browser.post(reverse("act_delete", args=[act.pk]))

    assert Act.objects.filter(pk=act.pk).exists()
    assert not ChangeLog.objects.exists()


@pytest.mark.parametrize(
    ("kind", "section", "group"),
    [(SALE, "inc", "Доходы"), (BUY, "ctr", "Подрядчики")],
)
def test_searchable_document_fields(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
    kind: str,
    section: str,
    group: str,
) -> None:
    """Проверяет поля поиска на рабочих страницах и исходный выбор документа."""
    browser.force_login(_user(group))
    contract, act, payment = control_documents[kind]
    for resource, obj, field in (
        ("contracts", contract, "project"),
        ("acts", act, "contract"),
        ("payments", payment, "contract"),
    ):
        base = f"/incoming/{section}/{resource}/"
        filter_fields = (
            {"project"}
            if resource == "contracts"
            else {"contract__project", "contract"}
        )
        for url, expected in (
            (base, filter_fields),
            (f"{base}add/", {field}),
            (f"{base}update/{obj.pk}/", {field}),
        ):
            html = browser.get(url).content.decode()
            selects = re.findall(r"<select\b[^>]*>", html)
            assert {
                tag.split('name="')[1].split('"')[0]
                for tag in selects
                if "data-searchable" in tag
            } == expected
            assert "search-select.js" in html
            if resource != "contracts":
                assert f'data-code="{contract.number}"' in html
                assert f'data-code="К-{BUY if kind == SALE else SALE}"' not in html
    initial = browser.get(
        f"/incoming/{section}/acts/add/{contract.pk}/"
    ).content.decode()
    assert re.search(
        rf'<option\b(?=[^>]*value="{contract.pk}")(?=[^>]*selected)(?=[^>]*data-code="{contract.number}")[^>]*>',
        initial,
    )


def _action_link(html: str, path: str) -> str:
    """Извлекает ссылку на действие из HTML."""
    match = re.search(rf'href="({re.escape(path)}(?:\?[^"]*)?)"', html)
    assert match
    return unescape(match[1])


def _return_field(response: _Response) -> dict[str, str]:
    """Возвращает адрес из скрытого поля отправляемой формы."""
    match = re.search(r'name="return_to" value="([^"]*)"', response.content.decode())
    assert match
    return {"return_to": unescape(match[1])}


def test_project_detail_lists_only_its_income_contracts(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Проверяет отбор строк и действия с договором в карточке проекта."""
    browser.force_login(_user("Доходы"))
    contract, _, _ = control_documents[SALE]
    project = cast(Project, contract.project)
    other_project = Project.objects.create(key="P-02")
    other_contract = Contract.objects.create(
        number="Другой проект",
        project=other_project,
        own_organization=contract.own_organization,
    )
    project_url = reverse("project_view", args=[project.pk])
    page = browser.get(project_url).content.decode()

    assert "<th>Номер</th>" in page
    assert "<th>Сумма</th>" in page
    assert f'id="row-{contract.pk}"' in page
    assert f'id="row-{other_contract.pk}"' not in page
    assert f'id="row-{control_documents[BUY][0].pk}"' not in page
    for route in ("contract_view", "contract_update", "contract_delete"):
        action_url = reverse(route, args=[contract.pk])
        assert _action_link(page, action_url) == reverse(
            route,
            args=[contract.pk],
            query={"return_to": f"{project_url}#row-{contract.pk}"},
        )


def test_create_first_contract_from_project_detail(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Создаёт первый договор проекта и проверяет возврат к его таблице."""
    browser.force_login(_user("Доходы"))
    contract, _, _ = control_documents[SALE]
    project = Project.objects.create(key="P-02", name="Новый проект")
    project_url = reverse("project_view", args=[project.pk])
    add_url = reverse("contract_add_to_prj", args=[project.pk])
    page = browser.get(project_url).content.decode()

    assert "В проекте пока нет договоров." in page
    form_url = _action_link(page, add_url)
    form = browser.get(form_url)
    assert form.context["form"].initial["project"] == project.pk
    assert form.context["cancel_url"] == project_url

    response = browser.post(
        form_url,
        {
            **_return_field(form),
            "number": "Из проекта",
            "project": project.pk,
            "partner": cast(Organizations, contract.partner).pk,
            "own_organization": cast(Organizations, contract.own_organization).pk,
            "status": cast(ContractStatus, contract.status).pk,
            "total_sum": "100",
            "material_sum": "25",
            "work_sum": "75",
        },
    )
    assert response.status_code == 302, response.context["form"].errors
    assert response.headers["Location"] == project_url
    assert "Из проекта" in browser.get(project_url).content.decode()


@pytest.mark.parametrize(
    ("section", "group"), [("inc", "Доходы"), ("ctr", "Подрядчики")]
)
def test_return_to_partner_list(
    browser: _Client, reference_data: None, section: str, group: str
) -> None:
    """Сохраняет адрес списка между вкладками, при ошибке и удалении из карточки."""
    browser.force_login(_user(group))
    partner = Organizations.objects.create(inn="1234567890", name="Партнёр")
    base = f"/incoming/{section}/partners/"
    first = f"{base}?sort=name&page=1"
    second = f"{base}?sort=inn"
    update = f"{base}update/{partner.pk}/"
    first_form = browser.get(_action_link(browser.get(first).content.decode(), update))
    second_form = browser.get(
        _action_link(browser.get(second).content.decode(), update)
    )
    invalid = browser.post(update, _return_field(first_form))
    assert invalid.context["form"].errors
    data = {"inn": partner.inn, "name": "Новое имя"}
    for form, source in ((second_form, second), (invalid, first)):
        response = browser.post(update, {**data, **_return_field(form)})
        assert response.headers["Location"] == f"{source}#row-{partner.pk}"
    html = browser.get(first).content.decode()
    assert f'id="row-{partner.pk}"' in html
    detail = _action_link(html, f"{base}view/{partner.pk}/")
    delete = _action_link(
        browser.get(detail).content.decode(), f"{base}delete/{partner.pk}/"
    )
    delete_form = browser.get(delete)
    assert (
        _action_link(delete_form.content.decode(), f"{base}view/{partner.pk}/")
        == detail
    )
    assert browser.post(delete, _return_field(delete_form)).headers["Location"] == first


@pytest.mark.parametrize(
    "source",
    [
        "https://example.org/",
        "//example.org/",
        "/incoming/ctr/partners/",
        "/incoming/inc/partners/add/",
    ],
)
def test_return_to_falls_back_to_section_list(
    browser: _Client, reference_data: None, source: str
) -> None:
    """Проверяет резервный адрес при внешнем или неподходящем источнике."""
    browser.force_login(_user("Доходы"))
    response = browser.post(
        reverse("partner_income_add"),
        {"inn": "1234567890", "name": "Партнёр", "return_to": source},
    )
    assert response.headers["Location"] == reverse("partners_income")


@pytest.mark.parametrize(
    ("kind", "suffix", "group"),
    [(SALE, "", "Доходы"), (BUY, "_contractor", "Подрядчики")],
)
def test_return_to_contract_after_act_creation(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
    kind: str,
    suffix: str,
    group: str,
) -> None:
    """Обычное сохранение возвращает к договору, вторая кнопка открывает акт."""
    browser.force_login(_user(group))
    contract, _, _ = control_documents[kind]
    detail = reverse(f"contract{suffix}_view", args=[contract.pk])
    add = reverse(f"act{suffix}_add_to_ctr", args=[contract.pk])
    form_url = _action_link(browser.get(detail).content.decode(), add)
    form = browser.get(form_url)
    data = {
        **_return_field(form),
        "number": "Новый акт",
        "date": str(DOCUMENT_DATE),
        "contract": contract.pk,
        "status": ActStatus.objects.get(key=4).pk,
        "total_sum": "10",
        "material_sum": "3",
        "work_sum": "7",
    }
    assert browser.post(form_url, data).headers["Location"] == detail
    assert b'name="open_record"' in form.content
    response = browser.post(
        form_url, {**data, "number": "Открыть акт", "open_record": "1"}
    )
    act = Act.objects.get(number="Открыть акт")
    act_url = reverse(f"act{suffix}_view", args=[act.pk], query={"return_to": detail})
    assert response.headers["Location"] == act_url
    delete = reverse(f"act{suffix}_delete", args=[act.pk])
    delete_url = _action_link(browser.get(act_url).content.decode(), delete)
    delete_form = browser.get(delete_url)
    assert (
        browser.post(delete_url, _return_field(delete_form)).headers["Location"]
        == detail
    )


@pytest.mark.parametrize(
    ("kind", "group", "summary", "parent_field"),
    [
        (BUY, "Подрядчики", "analytic_contractor", "partner"),
        (SALE, "Доходы", "index", "project"),
    ],
)
def test_return_to_summary_after_contract_creation(
    browser: _Client,
    control_documents: dict[str, tuple[Contract, Act, Payment]],
    kind: str,
    group: str,
    summary: str,
    parent_field: str,
) -> None:
    """Открывает создание из сводки и возвращается к ней после записи."""
    browser.force_login(_user(group))
    contract, _, _ = control_documents[kind]
    source = f"{reverse(summary)}?period=2024"
    add = reverse(
        "contract_add_to_prj" if kind == SALE else "contract_contracor_add_to_part",
        args=[getattr(contract, f"{parent_field}_id")],
    )
    form_url = _action_link(browser.get(source).content.decode(), add)
    form = browser.get(form_url)
    data = {
        **_return_field(form),
        "number": "Из сводки",
        "date": str(DOCUMENT_DATE),
        "name": "Новый договор",
        "project": cast(Project, contract.project).pk,
        "partner": cast(Organizations, contract.partner).pk,
        "own_organization": cast(Organizations, contract.own_organization).pk,
        "status": cast(ContractStatus, contract.status).pk,
        "total_sum": "100",
        "material_sum": "25",
        "work_sum": "75",
        "prepaid": "20",
        "prepaid_close_method": cast(
            PrepaidCloseMethod, contract.prepaid_close_method
        ).pk,
        "retention_percent": "5",
    }
    assert browser.post(form_url, data).headers["Location"] == source
    assert Contract.objects.get(number="Из сводки").contract_type == kind


def test_return_to_filtered_payment_rows_across_sections(
    browser: _Client, control_documents: dict[str, tuple[Contract, Act, Payment]]
) -> None:
    """Проверяет фильтр, якорь и маршруты при переключении между разделами."""
    browser.force_login(_user("Доходы", "Подрядчики"))
    for kind, suffix in ((BUY, "_contractor"), (SALE, "")):
        contract, _, payment = control_documents[kind]
        detail_url = reverse(f"contract{suffix}_view", args=[contract.pk])
        add = reverse(f"payment{suffix}_add_to_ctr", args=[contract.pk])
        form_url = _action_link(browser.get(detail_url).content.decode(), add)
        data = {
            "number": "Из договора",
            "date": str(DOCUMENT_DATE),
            "contract": contract.pk,
            "status": cast(PaymentStatus, payment.status).pk,
            "total_sum": "30",
            "prepaid_sum": "10",
            "retention_sum": "0",
        }
        assert (
            browser.post(
                form_url, {**data, **_return_field(browser.get(form_url))}
            ).headers["Location"]
            == detail_url
        )

        source = reverse(f"payments{suffix}", query={"contract": contract.pk})
        update = reverse(f"payment{suffix}_update", args=[payment.pk])
        update_url = _action_link(browser.get(source).content.decode(), update)
        fields = _return_field(browser.get(update_url))
        returned = browser.post(update_url, {**data, **fields}).headers["Location"]
        assert returned == f"{source}#row-{payment.pk}"
        assert list(browser.get(source).context["objs"]) == list(
            Payment.objects.filter(contract=contract)
        )
