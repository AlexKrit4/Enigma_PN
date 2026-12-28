"""Internal, non-refillable user balance and referral accounting.

Credits are recorded as rows in balance_transactions; users.balance is a
derived cache updated in the same transaction so concurrent checkouts cannot
double-spend (the spend is capped by the balance read inside the payment
transaction).
"""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.entities import BalanceTransaction, Order, OrderStatus, User
from app.services.telegram_notify import send_telegram_message

log = structlog.get_logger(__name__)

REF_FIRST_ORDER_PERCENT = 25
REF_REWARD_PERCENT = 10

REASON_REFERRAL_REWARD = "referral_reward"
REASON_ORDER_SPEND = "order_spend"


async def ref_discount_available(db: AsyncSession, user: User) -> bool:
    """Automatic -25% on the first *paid* order of a referred account."""
    if not user.referred_by_id:
        return False
    result = await db.execute(
        select(func.count())
        .select_from(Order)
        .where(Order.user_id == user.id, Order.status == OrderStatus.paid)
    )
    return result.scalar_one() == 0


async def apply_order_effects(
    db: AsyncSession, order: Order, settings: Settings | None = None
) -> None:
    """Settle balance debit and the referrer's 10% reward for a paid order.

    Runs inside mark_order_paid's transaction — idempotent because the
    function itself is only reached once per order (paid-status guard there).
    """
    meta = order.meta or {}
    user = await db.get(User, order.user_id)
    if not user:
        return

    used = Decimal(str(meta.get("balance_used") or "0"))
    if used > 0:
        spend = min(used, user.balance)
        if spend > 0:
            user.balance -= spend
            db.add(
                BalanceTransaction(
                    user_id=user.id,
                    reason=REASON_ORDER_SPEND,
                    delta=-spend,
                    order_id=order.id,
                )
            )
        if spend < used:
            log.warning(
                "balance_spend_capped",
                order_id=str(order.id),
                user_id=str(user.id),
                wanted=str(used),
                spent=str(spend),
            )

    if not user.referred_by_id:
        return
    referrer = await db.get(User, user.referred_by_id)
    bonus = (Decimal(order.amount) * Decimal(REF_REWARD_PERCENT) / 100).quantize(
        Decimal("0.01")
    )
    if not referrer or bonus <= 0:
        return
    referrer.balance += bonus
    db.add(
        BalanceTransaction(
            user_id=referrer.id,
            reason=REASON_REFERRAL_REWARD,
            delta=bonus,
            order_id=order.id,
            source_user_id=user.id,
        )
    )
    if referrer.telegram_id and settings:
        try:
            await send_telegram_message(
                int(referrer.telegram_id),
                (
                    f"🤝 Реферальный бонус: +{bonus} ₽ на баланс "
                    f"за оплату приглашённого пользователя."
                ),
                settings=settings,
            )
        except Exception as exc:
            log.warning("referral_notify_failed", error=str(exc))


async def referral_summary(db: AsyncSession, user_id: UUID) -> dict:
    """Aggregated stats for the /referrals page."""
    invited_result = await db.execute(
        select(User).where(User.referred_by_id == user_id)
    )
    invited = invited_result.scalars().all()

    earned_result = await db.execute(
        select(func.coalesce(func.sum(BalanceTransaction.delta), 0)).where(
            BalanceTransaction.user_id == user_id,
            BalanceTransaction.reason == REASON_REFERRAL_REWARD,
        )
    )
    earned_total = Decimal(earned_result.scalar_one())

    per_referral: list[dict] = []
    paid_count = 0
    for ref in invited:
        orders_result = await db.execute(
            select(func.count(), func.coalesce(func.sum(Order.amount), 0)).where(
                Order.user_id == ref.id, Order.status == OrderStatus.paid
            )
        )
        cnt, total = orders_result.one()
        bonus_result = await db.execute(
            select(func.coalesce(func.sum(BalanceTransaction.delta), 0)).where(
                BalanceTransaction.user_id == user_id,
                BalanceTransaction.source_user_id == ref.id,
                BalanceTransaction.reason == REASON_REFERRAL_REWARD,
            )
        )
        bonus = Decimal(bonus_result.scalar_one())
        if cnt:
            paid_count += 1
        per_referral.append(
            {
                "label": _mask_identity(ref),
                "orders_paid": int(cnt),
                "paid_total": str(Decimal(total)),
                "bonus_total": str(bonus),
            }
        )
    per_referral.sort(key=lambda r: r["paid_total"], reverse=True)
    return {
        "invited": len(invited),
        "paid_count": paid_count,
        "earned_total": str(earned_total),
        "referrals": per_referral,
    }


def _mask_identity(user: User) -> str:
    if user.username:
        return f"@{user.username}"
    if user.telegram_id and not user.email:
        return "Telegram-пользователь"
    email = user.email or ""
    if "@" in email:
        name, _, domain = email.partition("@")
        masked = (name[:2] + "***") if len(name) > 2 else name + "***"
        return f"{masked}@{domain}"
    return "Пользователь"
