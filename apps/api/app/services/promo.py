"""Checkout promo codes for the site: % discount or bonus subscription days.

Bot-side grant promos (kind="grant") are managed via the admin API and stay
untouched here — site checkout accepts only "percent" and "days" kinds.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import PromoCode, PromoRedemption, User

KIND_PERCENT = "percent"
KIND_DAYS = "days"
SITE_KINDS = {KIND_PERCENT, KIND_DAYS}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def months_phrase(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} месяц"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} месяца"
    return f"{n} месяцев"


def check_promo_months(promo: PromoCode, months: int | None) -> None:
    if (
        promo.only_months is not None
        and months is not None
        and months != promo.only_months
    ):
        raise ValueError(
            f"Промокод действует только при покупке на {months_phrase(promo.only_months)}"
        )


def normalize_code(code: str) -> str:
    return code.strip().upper()


def promo_label(promo: PromoCode) -> str:
    """Human-readable effect shown right after the code is applied in cart."""
    if promo.kind == KIND_PERCENT:
        label = f"Скидка {promo.percent}% на заказ"
    elif promo.kind == KIND_DAYS:
        label = f"+{promo.days} дн. к подписке после оплаты"
    else:
        label = "Промокод применён"
    if promo.only_months is not None:
        label += f" · только на {months_phrase(promo.only_months)}"
    return label


def discounted_total(total_rub: int, percent: int) -> int:
    """Whole-ruble discounted price, never below 1 ₽."""
    return max(1, round(total_rub * (100 - percent) / 100))


async def find_promo(db: AsyncSession, code: str) -> PromoCode | None:
    result = await db.execute(
        select(PromoCode).where(func.upper(PromoCode.code) == normalize_code(code))
    )
    return result.scalar_one_or_none()


async def resolve_checkout_promo(
    db: AsyncSession, user: User, code: str, months: int | None = None
) -> PromoCode:
    """Validate a code for site checkout. Raises ValueError with a user-facing reason."""
    promo = await find_promo(db, code)
    if not promo or not promo.is_active:
        raise ValueError("Промокод не найден или отключён")
    if promo.kind not in SITE_KINDS:
        raise ValueError("Этот промокод активируется через бота")
    if promo.expires_at and promo.expires_at <= _now():
        raise ValueError("Срок промокода истёк")
    if promo.max_uses is not None and promo.used_count >= promo.max_uses:
        raise ValueError("Лимит активаций промокода исчерпан")
    redeemed = await db.execute(
        select(PromoRedemption).where(
            PromoRedemption.promo_id == promo.id,
            PromoRedemption.user_id == user.id,
        )
    )
    if redeemed.scalar_one_or_none():
        raise ValueError("Вы уже использовали этот промокод")
    check_promo_months(promo, months)
    return promo


async def record_redemption(db: AsyncSession, user: User, promo: PromoCode) -> None:
    db.add(PromoRedemption(promo_id=promo.id, user_id=user.id))
    promo.used_count = (promo.used_count or 0) + 1


def serialize_promo(promo: PromoCode) -> dict:
    return {
        "id": str(promo.id),
        "code": promo.code,
        "kind": promo.kind,
        "percent": promo.percent,
        "days": promo.days,
        "only_months": promo.only_months,
        "value": promo.percent if promo.kind == KIND_PERCENT else promo.days,
        "label": promo_label(promo),
        "is_active": bool(promo.is_active),
        "used_count": promo.used_count,
        "max_uses": promo.max_uses,
        "expires_at": promo.expires_at.isoformat() if promo.expires_at else None,
        "created_at": promo.created_at.isoformat() if promo.created_at else None,
        "note": promo.note,
    }


def bonus_window(days_valid: int | None) -> datetime | None:
    if not days_valid:
        return None
    return _now() + timedelta(days=days_valid)
