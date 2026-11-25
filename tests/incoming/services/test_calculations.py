"""Проверки расчёта оплаты по закрытым актам."""

from decimal import Decimal

import pytest

from incoming.services.calculations import ContractAnalyticService, PrepaidType


@pytest.mark.parametrize(
    ("prepaid_type", "act_sum", "expected"),
    [
        (PrepaidType.pro_rata, Decimal(200), Decimal(130)),
        (PrepaidType.first_ks, Decimal(200), Decimal(80)),
        (PrepaidType.first_ks, Decimal(20), Decimal(0)),
    ],
)
def test_calc_paid(
    prepaid_type: PrepaidType, act_sum: Decimal, expected: Decimal
) -> None:
    """Проверяет сумму к оплате при разных способах зачёта аванса."""
    assert (
        ContractAnalyticService.calc_paid(
            total_sum=Decimal(400),
            prepaid=Decimal(100),
            prepaid_type=prepaid_type,
            retention_percent=Decimal(10),
            act_sum=act_sum,
        )
        == expected
    )
