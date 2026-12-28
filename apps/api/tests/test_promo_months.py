from __future__ import annotations

import pytest

from app.models.entities import PromoCode
from app.services.promo import check_promo_months, months_phrase, promo_label


@pytest.mark.parametrize(
    ("months", "expected"),
    [
        (1, "1 месяц"),
        (3, "3 месяца"),
        (6, "6 месяцев"),
        (12, "12 месяцев"),
    ],
)
def test_months_phrase(months: int, expected: str) -> None:
    assert months_phrase(months) == expected


def test_check_promo_months_without_restriction() -> None:
    promo = PromoCode(code="ANY", kind="percent", only_months=None)
    check_promo_months(promo, 3)


def test_check_promo_months_matching_period() -> None:
    promo = PromoCode(code="ONE", kind="percent", only_months=1)
    check_promo_months(promo, 1)


def test_check_promo_months_mismatch() -> None:
    promo = PromoCode(code="ONE", kind="percent", only_months=1)
    with pytest.raises(
        ValueError,
        match="Промокод действует только при покупке на 1 месяц",
    ):
        check_promo_months(promo, 3)


def test_check_promo_months_without_checkout_period() -> None:
    promo = PromoCode(code="ONE", kind="percent", only_months=1)
    check_promo_months(promo, None)


def test_promo_label_includes_period_restriction() -> None:
    promo = PromoCode(
        code="ISTRA2026",
        kind="percent",
        percent=10,
        only_months=1,
    )
    assert promo_label(promo) == "Скидка 10% на заказ · только на 1 месяц"
