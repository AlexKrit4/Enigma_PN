from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import ipaddress
from math import ceil
import secrets
from uuid import UUID, uuid4

import bcrypt
from fastapi import Body, APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.config import Settings, get_settings
from app.services.antifraud import BLOCK_REASONS, SUPPORT_EMAIL, registration_block_reason
from app.db import get_db
from app.deps import create_access_token, get_current_user, require_admin
from app.models.entities import (
    BalanceTransaction,
    CasinoSpin,
    Order,
    OrderStatus,
    Payment,
    Plan,
    PromoCode,
    PromoRedemption,
    ProxyAccess,
    RegistrationDenial,
    Subscription,
    SubscriptionDevice,
    SubscriptionStatus,
    SupportMessage,
    SupportThread,
    User,
)
from app.schemas import (
    AdminExtendIn,
    AdminGrantIn,
    AdminLimitsIn,
    SiteAdminPromoIn,
    SiteDevicesOrderIn,
    SiteLoginIn,
    SiteOrderIn,
    SitePromoCheckIn,
    SiteProxyOrderIn,
    SiteRegisterIn,
    SiteResendIn,
    SiteSupportMessageIn,
    SiteVerifyIn,
)
from app.services.balance import (
    REF_FIRST_ORDER_PERCENT,
    ref_discount_available,
    referral_summary,
)
from app.services.devices import kick_device, list_devices, serialize_device
from app.services.marzban import MarzbanClient, has_youtube, set_youtube_access
from app.services.promo import (
    bonus_window,
    discounted_total,
    normalize_code,
    promo_label,
    resolve_checkout_promo,
    serialize_promo,
)
from app.services.proxy import (
    fetch_web_stats,
    get_proxy_access,
    grant_or_extend_proxy,
    proxy_configured,
    revoke_proxy_access,
    serialize_proxy_access,
)
from app.services.provisioning import (
    create_order,
    create_trial,
    get_active_subscription,
    grant_subscription,
    mark_order_paid,
    revoke_subscription,
    serialize_subscription_with_devices,
    update_subscription_limits,
)
from app.services.site_pricing import (
    SITE_BASE_DEVICES,
    SITE_PERIODS,
    SITE_PLAN_SLUG,
    SITE_TRIAL_DAYS,
    pricing_catalog,
    quote_extra_devices,
    quote_proxy,
    quote_subscription,
    to_money,
)
from app.services.emailer import send_block_email, send_bonus_email, send_verification_code
from app.services.vip import RANKS, period_bonus_hours, vip_status_payload
from app.services.yoomoney import YooMoneyProvider

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1/site", tags=["site"])

def _truncate_password(password: str) -> bytes:
    """bcrypt accepts at most 72 bytes; truncate consistently for hash and verify."""
    return password.encode("utf-8")[:72]


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(_truncate_password(password), bcrypt.gensalt()).decode("utf-8")


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_truncate_password(password), password_hash.encode("utf-8"))
    except ValueError:
        return False


BLOCKED_DETAIL = "Ваш аккаунт заблокирован. Напишите в поддержку: support.enigmapn@gmail.com"


async def get_site_user(user: User = Depends(get_current_user)) -> User:
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail=BLOCKED_DETAIL)
    return user


CODE_TTL = 600
LOGIN_MAX_FAILS = 10
LOGIN_FAIL_WINDOW = 900
CODE_MAX_TRIES = 10
RESEND_COOLDOWN = 60


def _verify_key(email: str) -> str:
    return f"site_verify:{email}"


def _tries_key(email: str) -> str:
    return f"site_verify_tries:{email}"


def _cooldown_key(email: str) -> str:
    return f"site_verify_cd:{email}"


async def _issue_code(redis, email: str, settings: Settings) -> bool:
    """Сгенерировать и отправить код. False, если действует кулдаун на переотправку."""
    if await redis.exists(_cooldown_key(email)):
        return False
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    pipe = redis.pipeline()
    pipe.set(_verify_key(email), digest, ex=CODE_TTL)
    pipe.set(_tries_key(email), 0, ex=CODE_TTL)
    pipe.set(_cooldown_key(email), 1, ex=RESEND_COOLDOWN)
    await pipe.execute()
    try:
        await send_verification_code(email, code, settings)
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Не удалось отправить письмо с кодом. Попробуйте через пару минут.",
        )
    return True


async def _check_code(redis, email: str, code: str) -> bool:
    digest = await redis.get(_verify_key(email))
    if not digest:
        return False
    tries = await redis.incr(_tries_key(email))
    if tries > CODE_MAX_TRIES:
        return False
    ok = hashlib.sha256(code.strip().encode("utf-8")).hexdigest() == digest
    if ok:
        await redis.delete(_verify_key(email), _tries_key(email))
    return ok


def _order_payload(order: Order, payment_url: str | None = None) -> dict:
    meta = order.meta or {}
    return {
        "id": str(order.id),
        "status": order.status.value,
        "amount": str(order.amount),
        "currency": order.currency,
        "payment_label": order.payment_label,
        "payment_url": payment_url,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "title": meta.get("title"),
        "meta": meta,
    }


async def _me_payload(db: AsyncSession, user: User, settings: Settings) -> dict:
    sub = await get_active_subscription(db, user.id)
    proxy_access = await get_proxy_access(db, user.id)
    proxy = serialize_proxy_access(proxy_access, settings)
    bonuses_available = (
        await db.execute(
            text(
                "SELECT count(*) FROM site_bonuses "
                "WHERE user_id = :u AND redeemed_at IS NULL"
            ),
            {"u": user.id},
        )
    ).scalar()
    if proxy:
        proxy["stats"] = await fetch_web_stats(proxy_access, settings)
    return {
        "id": str(user.id),
        "email": user.email,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "is_admin": bool(user.is_admin),
        "balance": str(user.balance),
        "referral_code": user.referral_code,
            "is_blocked": bool(getattr(user, "is_blocked", False)),
        "ref_discount": await ref_discount_available(db, user),
        "bonuses_available": int(bonuses_available or 0),
        "subscription": await serialize_subscription_with_devices(
            db, sub, settings, include_devices=True
        ),
        "proxy": proxy,
        "proxy_available": proxy_configured(settings),
    }


async def _site_plan(db: AsyncSession) -> Plan | None:
    result = await db.execute(
        select(Plan).where(Plan.slug == SITE_PLAN_SLUG, Plan.is_active.is_(True))
    )
    return result.scalar_one_or_none()


@router.get("/pricing")
async def site_pricing() -> dict:
    return pricing_catalog()


@router.post("/orders/quote")
async def site_quote(body: SiteOrderIn) -> dict:
    try:
        return quote_subscription(body.months, body.extra_devices)
    except ValueError:
        raise HTTPException(status_code=400, detail="Проверьте параметры заказа")


def _client_ip(request: Request) -> str | None:
    """Rightmost public address in X-Forwarded-For: entries left of it are client-supplied."""
    xff = request.headers.get("x-forwarded-for") or ""
    for part in reversed([p.strip() for p in xff.split(",")]):
        try:
            if ipaddress.ip_address(part).is_global:
                return part[:45]
        except ValueError:
            continue
    return request.client.host[:45] if request.client else None


async def _record_denial(db: AsyncSession, email: str, ip: str | None, reason: str) -> None:
    try:
        db.add(RegistrationDenial(email=email, ip=ip, reason=reason))
        await db.commit()
    except Exception as exc:
        try:
            await db.rollback()
        except Exception as rollback_exc:
            log.warning("registration_denial_rollback_failed", error=str(rollback_exc))
        log.warning("registration_denial_record_failed", email=email, error=str(exc))


@router.post("/register")
async def site_register(
    body: SiteRegisterIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    email = body.email.strip().lower()
    ip = _client_ip(request)

    # Cloudflare Turnstile (active only when secret key is configured)
    if settings.turnstile_secret_key:
        token = getattr(body, "turnstile_token", None) or ""
        import httpx as _httpx
        try:
            async with _httpx.AsyncClient(timeout=10) as _c:
                vr = await _c.post(
                    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                    data={"secret": settings.turnstile_secret_key, "response": token},
                )
            if not vr.json().get("success"):
                raise HTTPException(status_code=403, detail="Проверка защиты от ботов не пройдена. Обновите страницу и попробуйте снова.")
        except HTTPException:
            raise
        except Exception:
            log.warning("turnstile_verify_error")

    deny_reason = await registration_block_reason(db, email, ip)
    if deny_reason:
        log.info("registration_blocked", email=email, ip=ip)
        await _record_denial(db, email, ip, deny_reason)
        raise HTTPException(
            status_code=403,
            detail=deny_reason + " Если вы считаете, что это ошибка, напишите нам на " + SUPPORT_EMAIL + ".",
        )

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user and user.password_hash and user.email_verified:
        raise HTTPException(status_code=409, detail="Этот email уже зарегистрирован. Войдите в аккаунт.")

    referrer = None
    ref_code = (body.ref_code or "").strip().upper()
    if ref_code:
        referrer = (
            await db.execute(select(User).where(User.referral_code == ref_code))
        ).scalar_one_or_none()
        if not referrer:
            raise HTTPException(status_code=400, detail="Реферальный код не найден")
        if referrer.email and referrer.email.lower() == email:
            raise HTTPException(status_code=400, detail="Нельзя указать свой реферальный код")

    if not user:
        user = User(email=email)
        db.add(user)
    if referrer and not user.referred_by_id:
        user.referred_by_id = referrer.id
    user.password_hash = _hash_password(body.password)
    user.email_verified = False
    if ip:
        user.registration_ip = ip
        user.last_seen_ip = ip
    await db.commit()

    await _issue_code(request.app.state.redis, email, settings)
    log.info("site_user_registered_pending", user_id=str(user.id))
    return {"status": "pending_verification", "email": email}


@router.post("/verify")
async def site_verify(
    body: SiteVerifyIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    email = body.email.strip().lower()
    if not await _check_code(request.app.state.redis, email, body.code):
        raise HTTPException(status_code=400, detail="Неверный или просроченный код. Запросите новый.")
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not user.password_hash:
        raise HTTPException(status_code=400, detail="Сначала зарегистрируйтесь.")
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail="Ваш аккаунт заблокирован. Напишите в поддержку: support.enigmapn@gmail.com")
    user.email_verified = True
    _ip = _client_ip(request)
    if _ip:
        user.last_seen_ip = _ip
        if not user.registration_ip:
            user.registration_ip = _ip

    if not await get_active_subscription(db, user.id):
        await create_trial(
            db,
            user,
            settings,
            traffic_gb=-1,
            device_limit=SITE_BASE_DEVICES,
            duration_days=SITE_TRIAL_DAYS,
        )
    await db.commit()
    await db.refresh(user)
    log.info("site_user_verified", user_id=str(user.id))
    return {
        "access_token": create_access_token(user.id, settings),
        "user": await _me_payload(db, user, settings),
    }


@router.post("/resend")
async def site_resend_code(
    body: SiteResendIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    email = body.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user and user.password_hash and not user.email_verified:
        sent = await _issue_code(request.app.state.redis, email, settings)
        if not sent:
            raise HTTPException(status_code=429, detail="Код уже отправлен. Подождите минуту и запросите новый.")
    return {"ok": True, "cooldown": RESEND_COOLDOWN}


@router.post("/login")
async def site_login(
    body: SiteLoginIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    email = body.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    redis = request.app.state.redis
    fail_key = f"site_login_fail:{email}:{_client_ip(request) or '-'}"
    attempts = await redis.incr(fail_key)
    if attempts == 1:
        await redis.expire(fail_key, LOGIN_FAIL_WINDOW)
    if attempts > LOGIN_MAX_FAILS:
        raise HTTPException(status_code=429, detail="Слишком много попыток входа. Попробуйте через 15 минут.")
    ok = bool(user and user.password_hash) and await asyncio.to_thread(
        _verify_password, body.password, user.password_hash
    )
    if not ok:
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    await redis.delete(fail_key)
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail="Ваш аккаунт заблокирован. Напишите в поддержку: support.enigmapn@gmail.com")
    if not user.email_verified:
        await _issue_code(request.app.state.redis, email, settings)
        raise HTTPException(status_code=403, detail="Подтвердите email — мы отправили вам код.")
    _lip = _client_ip(request)
    if _lip:
        user.last_seen_ip = _lip
        if not user.registration_ip:
            user.registration_ip = _lip
        await db.commit()
    return {
        "access_token": create_access_token(user.id, settings),
        "user": await _me_payload(db, user, settings),
    }


@router.get("/me")
async def site_me(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail="Ваш аккаунт заблокирован. Напишите в поддержку: support.enigmapn@gmail.com")
    return await _me_payload(db, user, settings)


@router.post("/logout")
async def site_logout() -> dict:
    return {"ok": True}


@router.post("/promo/check")
async def site_promo_check(
    body: SitePromoCheckIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Validate a checkout promo and tell the user what it does."""
    try:
        promo = await resolve_checkout_promo(
            db, user, body.code, months=body.months
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "code": promo.code,
        "kind": promo.kind,
        "value": promo.percent if promo.kind == "percent" else promo.days,
        "label": promo_label(promo),
        "only_months": promo.only_months,
    }


@router.get("/referrals")
async def site_referrals(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    summary = await referral_summary(db, user.id)
    base = f"https://{settings.web_domain}"
    return {
        "code": user.referral_code,
        "link": f"{base}/register?ref={user.referral_code}",
        "balance": str(user.balance),
        **summary,
    }


@router.post("/orders")
async def site_create_order(
    body: SiteOrderIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        quote = quote_subscription(body.months, body.extra_devices)
    except ValueError:
        raise HTTPException(status_code=400, detail="Проверьте параметры заказа")
    plan = await _site_plan(db)
    if not plan:
        raise HTTPException(status_code=500, detail="Тариф временно недоступен")

    promo = None
    if body.promo:
        try:
            promo = await resolve_checkout_promo(
                db, user, body.promo, months=body.months
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Automatic -25% on the first paid order of a referred user. A promo code
    # on that order replaces the referral discount (they never stack).
    ref_discount = False
    if not promo:
        ref_discount = await ref_discount_available(db, user)

    if body.use_balance and promo:
        raise HTTPException(
            status_code=400, detail="Промокод и оплата балансом вместе не работают"
        )
    if body.use_balance and ref_discount:
        raise HTTPException(
            status_code=400,
            detail="Реферальная скидка и оплата балансом вместе не работают",
        )

    amount = quote["total"]
    meta_extra = {
        "duration_days": quote["days"],
        "traffic_gb": None,
        "device_limit": quote["devices"],
        "title": quote["title"],
    }
    if promo:
        meta_extra["promo_code"] = promo.code
        meta_extra["title"] = f"{quote['title']} · промокод {promo.code}"
        if promo.kind == "percent":
            amount = discounted_total(amount, promo.percent or 0)
        else:
            meta_extra["bonus_days"] = promo.days
    elif ref_discount:
        meta_extra["ref_discount"] = REF_FIRST_ORDER_PERCENT
        meta_extra["title"] = f"{quote['title']} · реферальная скидка −{REF_FIRST_ORDER_PERCENT}%"
        amount = discounted_total(amount, REF_FIRST_ORDER_PERCENT)

    if body.use_balance:
        use = min(Decimal(user.balance), Decimal(amount))
        if use > 0:
            meta_extra["balance_used"] = str(use)
            meta_extra["title"] = f"{meta_extra['title']} · баланс −{use} ₽"
            amount = Decimal(amount) - use

    order = await create_order(
        db,
        user,
        plan,
        amount=to_money(amount),
        meta_extra=meta_extra,
    )

    # Fully covered by the internal balance — settle without YooMoney.
    if Decimal(order.amount) <= 0:
        await mark_order_paid(
            db,
            order=order,
            external_id=f"balance-{order.payment_label}",
            raw={"paid_with": "balance"},
            settings=settings,
        )
        return _order_payload(order)

    provider = YooMoneyProvider(settings)
    redirect = provider.create_payment(order, description=f"{settings.brand_name}: {quote['title']}")
    return _order_payload(order, redirect.payment_url)


@router.post("/orders/proxy")
async def site_create_proxy_order(
    body: SiteProxyOrderIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        quote = quote_proxy(body.months)
    except ValueError:
        raise HTTPException(status_code=400, detail="Проверьте параметры заказа")
    order = await create_order(
        db,
        user,
        None,
        amount=to_money(quote["total"]),
        duration_days=quote["days"],
        traffic_gb=None,
        device_limit=1,
        title=quote["title"],
        kind="прокси",
    )
    provider = YooMoneyProvider(settings)
    redirect = provider.create_payment(order, description=f"{settings.brand_name}: {quote['title']}")
    return _order_payload(order, redirect.payment_url)


@router.post("/orders/devices/quote")
async def site_devices_quote(
    body: SiteDevicesOrderIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    sub = await get_active_subscription(db, user.id)
    if not sub:
        raise HTTPException(status_code=400, detail="Нет активной подписки")
    try:
        return quote_extra_devices(body.extra_devices, sub.device_limit, sub.ends_at)
    except ValueError:
        raise HTTPException(status_code=400, detail="Проверьте параметры заказа")


@router.post("/orders/devices")
async def site_create_devices_order(
    body: SiteDevicesOrderIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    sub = await get_active_subscription(db, user.id)
    if not sub:
        raise HTTPException(status_code=400, detail="Нет активной подписки")
    try:
        quote = quote_extra_devices(body.extra_devices, sub.device_limit, sub.ends_at)
    except ValueError:
        raise HTTPException(status_code=400, detail="Проверьте параметры заказа")

    order = await create_order(
        db,
        user,
        None,
        amount=to_money(quote["total"]),
        duration_days=quote["days"],
        traffic_gb=None,
        device_limit=quote["devices"],
        title=quote["title"],
        kind="devices",
        meta_extra={"extra_devices": quote["extra_devices"]},
    )
    provider = YooMoneyProvider(settings)
    redirect = provider.create_payment(order, description=f"{settings.brand_name}: {quote['title']}")
    return _order_payload(order, redirect.payment_url)


@router.get("/orders")
async def site_orders(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    result = await db.execute(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(20)
    )
    provider = YooMoneyProvider(settings)
    payload = []
    for order in result.scalars():
        payment_url = None
        if order.status == OrderStatus.pending:
            redirect = provider.create_payment(
                order, description=f"{settings.brand_name}: {(order.meta or {}).get('title') or 'VPN'}"
            )
            payment_url = redirect.payment_url
        payload.append(_order_payload(order, payment_url))
    return payload


@router.get("/orders/{order_id}")
async def site_order_status(
    order_id: UUID,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    order = await db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    payment_url = None
    if order.status == OrderStatus.pending:
        provider = YooMoneyProvider(settings)
        redirect = provider.create_payment(
            order, description=f"{settings.brand_name}: {(order.meta or {}).get('title') or 'VPN'}"
        )
        payment_url = redirect.payment_url
    return _order_payload(order, payment_url)


# ── Hidden site admin (is_admin flag, same site JWT) ──────────────────────────

@router.get("/admin/overview")
async def site_admin_overview(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    site_users = await db.scalar(select(func.count(User.id)).where(User.email.isnot(None)))
    verified = await db.scalar(
        select(func.count(User.id)).where(User.email.isnot(None), User.email_verified.is_(True))
    )
    new_7d = await db.scalar(
        select(func.count(User.id)).where(User.email.isnot(None), User.created_at >= week_ago)
    )
    new_30d = await db.scalar(
        select(func.count(User.id)).where(User.email.isnot(None), User.created_at >= month_ago)
    )
    bot_users = await db.scalar(select(func.count(User.id)).where(User.telegram_id.isnot(None)))

    active_filter = [
        Subscription.status.in_([SubscriptionStatus.trial, SubscriptionStatus.active]),
        Subscription.ends_at > now,
    ]
    active_subs = await db.scalar(select(func.count(Subscription.id)).where(*active_filter))
    trial_subs = await db.scalar(
        select(func.count(Subscription.id)).where(
            Subscription.status == SubscriptionStatus.trial, Subscription.ends_at > now
        )
    )
    paid_subs = await db.scalar(
        select(func.count(Subscription.id)).where(
            Subscription.status == SubscriptionStatus.active, Subscription.ends_at > now
        )
    )
    expiring_3d = await db.scalar(
        select(func.count(Subscription.id)).where(
            *active_filter, Subscription.ends_at <= now + timedelta(days=3)
        )
    )

    paid_count, paid_sum = (
        await db.execute(
            select(func.count(Order.id), func.coalesce(func.sum(Order.amount), 0)).where(
                Order.status == OrderStatus.paid
            )
        )
    ).one()
    paid_count = paid_count or 0
    revenue_7d = await db.scalar(
        select(func.coalesce(func.sum(Order.amount), 0)).where(
            Order.status == OrderStatus.paid, Order.paid_at >= week_ago
        )
    )
    revenue_30d = await db.scalar(
        select(func.coalesce(func.sum(Order.amount), 0)).where(
            Order.status == OrderStatus.paid, Order.paid_at >= month_ago
        )
    )
    pending = await db.scalar(
        select(func.count(Order.id)).where(Order.status == OrderStatus.pending)
    )
    failed = await db.scalar(
        select(func.count(Order.id)).where(Order.status == OrderStatus.failed)
    )
    paying_users = await db.scalar(
        select(func.count(func.distinct(Order.user_id))).where(Order.status == OrderStatus.paid)
    )
    paying_site_users = await db.scalar(
        select(func.count(func.distinct(Order.user_id)))
        .join(User, Order.user_id == User.id)
        .where(Order.status == OrderStatus.paid, User.email.isnot(None))
    )
    site_users_with_sub = await db.scalar(
        select(func.count(func.distinct(Subscription.user_id)))
        .join(User, Subscription.user_id == User.id)
        .where(User.email.isnot(None), *active_filter)
    )

    day_col = func.date_trunc("day", Order.paid_at).label("d")
    daily_rows = (
        await db.execute(
            select(day_col, func.sum(Order.amount))
            .where(Order.status == OrderStatus.paid, Order.paid_at >= month_ago)
            .group_by(day_col)
            .order_by(day_col)
        )
    ).all()
    revenue_daily = [
        {"day": d.date().isoformat(), "amount": str(total)} for d, total in daily_rows
    ]

    return {
        "users_site": site_users or 0,
        "users_verified": verified or 0,
        "users_bot": bot_users or 0,
        "users_new_7d": new_7d or 0,
        "users_new_30d": new_30d or 0,
        "site_users_with_sub": site_users_with_sub or 0,
        "paying_site_users": paying_site_users or 0,
        "subscriptions_active": active_subs or 0,
        "subscriptions_trial": trial_subs or 0,
        "subscriptions_paid": paid_subs or 0,
        "subscriptions_expiring_3d": expiring_3d or 0,
        "orders_paid": paid_count,
        "orders_pending": pending or 0,
        "orders_failed": failed or 0,
        "paying_users": paying_users or 0,
        "revenue_rub": str(paid_sum or 0),
        "revenue_7d": str(revenue_7d or 0),
        "revenue_30d": str(revenue_30d or 0),
        "avg_check": str(round((paid_sum or 0) / paid_count, 2)) if paid_count else "0",
        "revenue_daily": revenue_daily,
    }


@router.get("/admin/users")
async def site_admin_users(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(User).order_by(User.created_at.desc()).limit(500)
    )
    users = result.scalars().all()
    if not users:
        return []
    user_ids = [u.id for u in users]
    sub_result = await db.execute(
        select(Subscription).where(
            Subscription.user_id.in_(user_ids),
            Subscription.status.in_([SubscriptionStatus.trial, SubscriptionStatus.active]),
            Subscription.ends_at > now,
        )
    )
    subs: dict[UUID, Subscription] = {}
    for s in sub_result.scalars():
        if s.user_id not in subs or s.ends_at > subs[s.user_id].ends_at:
            subs[s.user_id] = s
    sub_ids = [s.id for s in subs.values()]
    device_counts: dict[UUID, int] = {}
    if sub_ids:
        for sid, cnt in await db.execute(
            select(SubscriptionDevice.subscription_id, func.count())
            .where(SubscriptionDevice.subscription_id.in_(sub_ids))
            .group_by(SubscriptionDevice.subscription_id)
        ):
            device_counts[sid] = cnt
    paid_stats: dict[UUID, tuple[int, float]] = {}
    for uid, cnt, total in await db.execute(
        select(Order.user_id, func.count(), func.coalesce(func.sum(Order.amount), 0))
        .where(Order.user_id.in_(user_ids), Order.status == OrderStatus.paid)
        .group_by(Order.user_id)
    ):
        paid_stats[uid] = (cnt, float(total))
    last_sub_ends: dict[UUID, datetime] = {}
    for uid, ends in await db.execute(
        select(Subscription.user_id, func.max(Subscription.ends_at))
        .where(Subscription.user_id.in_(user_ids))
        .group_by(Subscription.user_id)
    ):
        last_sub_ends[uid] = ends
    payload = []
    for u in users:
        s = subs.get(u.id)
        paid_cnt, paid_total = paid_stats.get(u.id, (0, 0.0))
        payload.append(
            {
                "id": str(u.id),
                "email": u.email,
                "telegram_id": u.telegram_id,
                "username": u.username,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "email_verified": bool(u.email_verified),
                "registration_ip": u.registration_ip,
                "last_seen_ip": u.last_seen_ip,
            "is_blocked": bool(getattr(u, "is_blocked", False)),
                "is_admin": bool(u.is_admin),
                "telegram_linked": bool(u.telegram_id),
                "orders_paid": paid_cnt,
                "total_paid": str(paid_total),
                "last_sub_ends_at": (
                    last_sub_ends[u.id].isoformat() if u.id in last_sub_ends else None
                ),
                "subscription": (
                    {
                        "status": s.status.value,
                        "ends_at": s.ends_at.isoformat(),
                        "device_limit": s.device_limit,
                        "devices_connected": device_counts.get(s.id, 0),
                        "traffic_used_gb": str(s.traffic_used_gb),
                        "days_left": max(0, ceil((s.ends_at - now).total_seconds() / 86400)),
                    }
                    if s
                    else None
                ),
            }
        )
    return payload


@router.get("/admin/payments")
async def site_admin_payments(
    status: str = "paid",
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    try:
        order_status = OrderStatus(status)
    except ValueError:
        raise HTTPException(status_code=400, detail="Unknown order status")
    result = await db.execute(
        select(Order, User.email, User.telegram_id, User.username)
        .join(User, Order.user_id == User.id)
        .where(Order.status == order_status)
        .order_by(Order.paid_at.desc().nullslast(), Order.created_at.desc())
        .limit(300)
    )
    payload = []
    for order, email, telegram_id, username in result.all():
        meta = order.meta or {}
        if email:
            user_label = email
        elif username:
            user_label = f"@{username}"
        elif telegram_id:
            user_label = f"tg:{telegram_id}"
        else:
            user_label = str(order.user_id)
        payload.append(
            {
                "id": str(order.id),
                "user": user_label,
                "email": email,
                "amount": str(order.amount),
                "currency": order.currency,
                "status": order.status.value,
                "title": meta.get("title"),
                "kind": meta.get("kind"),
                "duration_days": meta.get("duration_days"),
                "device_limit": meta.get("device_limit"),
                "provider": order.payment_provider,
                "created_at": order.created_at.isoformat() if order.created_at else None,
                "paid_at": order.paid_at.isoformat() if order.paid_at else None,
            }
        )
    return payload


# ── Site admin: user & subscription management ────────────────────────


async def _admin_get_user(db: AsyncSession, user_id: UUID) -> User:
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return user


async def _admin_user_detail(db: AsyncSession, user: User, settings: Settings) -> dict:
    from sqlalchemy.orm import selectinload

    sub = await get_active_subscription(db, user.id)
    if not sub:
        result = await db.execute(
            select(Subscription)
            .options(selectinload(Subscription.plan))
            .where(Subscription.user_id == user.id)
            .order_by(Subscription.ends_at.desc())
            .limit(1)
        )
        sub = result.scalar_one_or_none()

    vpn: dict | None = None
    if sub and sub.marzban_username:
        try:
            data = await MarzbanClient(settings).get_user(sub.marzban_username)
        except Exception as exc:
            vpn = {"error": str(exc), "username": sub.marzban_username}
        else:
            if data:
                used = data.get("used_traffic") or 0
                used_gb = round(float(used) / (1024**3), 3)
                vpn = {
                    "username": sub.marzban_username,
                    "found": True,
                    "status": data.get("status"),
                    "online_at": data.get("online_at"),
                    "used_traffic_gb": used_gb,
                    "youtube": has_youtube(data, settings.youtube_inbound_tag),
                }
                try:
                    from decimal import Decimal as _Dec

                    sub.traffic_used_gb = _Dec(str(used_gb))
                    await db.commit()
                except Exception:
                    await db.rollback()
            else:
                vpn = {"username": sub.marzban_username, "found": False}

    sub_payload = None
    if sub:
        sub_payload = await serialize_subscription_with_devices(
            db, sub, settings, include_devices=False
        )
        if sub_payload is not None:
            sub_payload["devices"] = [
                serialize_device(d) for d in await list_devices(db, sub.id)
            ]
            sub_payload["marzban_username"] = sub.marzban_username
            sub_payload["vpn"] = vpn

    orders_result = await db.execute(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(10)
    )
    orders = [_order_payload(o) for o in orders_result.scalars()]

    proxy_access = await get_proxy_access(db, user.id)
    proxy = serialize_proxy_access(proxy_access, settings)
    if proxy:
        proxy["stats"] = await fetch_web_stats(proxy_access, settings)

    vpn_ips = []
    if sub and sub.marzban_username:
        rows = (
            await db.execute(
                text(
                    "SELECT host(ip), last_seen, hits FROM vpn_ips "
                    "WHERE marzban_username = :u ORDER BY last_seen DESC LIMIT 30"
                ),
                {"u": sub.marzban_username},
            )
        ).all()
        vpn_ips = [
            {"ip": r[0], "last_seen": r[1].isoformat() if r[1] else None, "hits": r[2]}
            for r in rows
        ]

    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "is_admin": bool(user.is_admin),
            "email_verified": bool(user.email_verified),
            "balance": str(user.balance),
            "referral_code": user.referral_code,
            "registration_ip": user.registration_ip,
            "last_seen_ip": user.last_seen_ip,
            "is_blocked": bool(getattr(user, "is_blocked", False)),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "subscription": sub_payload,
        "proxy": proxy,
        "orders": orders,
        "vpn_ips": vpn_ips,
    }


@router.get("/admin/users/{user_id}")
async def site_admin_user_detail(
    user_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user = await _admin_get_user(db, user_id)
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/grant")
async def site_admin_grant(
    user_id: UUID,
    body: AdminGrantIn,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Issue or extend a subscription. Stacks days onto remaining time. Silent."""
    user = await _admin_get_user(db, user_id)
    try:
        await grant_subscription(
            db,
            user=user,
            days=body.days,
            traffic_gb=body.traffic_gb,
            clear_traffic_limit=body.clear_traffic_limit or body.traffic_gb == 0,
            device_limit=body.device_limit,
            settings=settings,
            notify=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Не удалось обновить доступ в VPN-панели: {exc}") from exc
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/revoke")
async def site_admin_revoke(
    user_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Disable subscription and cut off VPN access. Silent."""
    user = await _admin_get_user(db, user_id)
    sub = await revoke_subscription(db, user=user, settings=settings)
    if not sub:
        raise HTTPException(status_code=404, detail="Нет подписки")
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/limits")
async def site_admin_limits(
    user_id: UUID,
    body: AdminLimitsIn,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Update device/traffic limits without touching expiry. Silent."""
    user = await _admin_get_user(db, user_id)
    try:
        await update_subscription_limits(
            db,
            user=user,
            traffic_gb=body.traffic_gb,
            clear_traffic_limit=body.clear_traffic_limit,
            device_limit=body.device_limit,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/grant-proxy")
async def site_admin_grant_proxy(
    user_id: UUID,
    body: AdminExtendIn,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Issue or extend Telegram proxy access. Stacks days onto remaining time."""
    user = await _admin_get_user(db, user_id)
    try:
        await grant_or_extend_proxy(db, user=user, days=body.days, stack=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/revoke-proxy")
async def site_admin_revoke_proxy(
    user_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user = await _admin_get_user(db, user_id)
    access = await revoke_proxy_access(db, user=user)
    if not access:
        raise HTTPException(status_code=404, detail="Нет прокси-доступа")
    await db.commit()
    return await _admin_user_detail(db, user, settings)


async def _admin_set_youtube_access(
    user_id: UUID,
    *,
    enabled: bool,
    request: Request,
    db: AsyncSession,
    settings: Settings,
) -> dict:
    user = await _admin_get_user(db, user_id)
    sub = await get_active_subscription(db, user.id)
    if not sub:
        result = await db.execute(
            select(Subscription)
            .where(Subscription.user_id == user.id)
            .order_by(Subscription.ends_at.desc())
            .limit(1)
        )
        sub = result.scalar_one_or_none()
    if not sub or not sub.marzban_username:
        raise HTTPException(status_code=404, detail="Нет VPN-подписки")

    try:
        await set_youtube_access(
            MarzbanClient(settings),
            sub.marzban_username,
            enabled,
            settings.youtube_inbound_tag,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Не удалось обновить доступ в VPN-панели: {exc}",
        ) from exc

    await request.app.state.redis.delete(f"subcfg:{sub.sub_token}")
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/grant-youtube")
async def site_admin_grant_youtube(
    user_id: UUID,
    request: Request,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return await _admin_set_youtube_access(
        user_id, enabled=True, request=request, db=db, settings=settings
    )


@router.post("/admin/users/{user_id}/revoke-youtube")
async def site_admin_revoke_youtube(
    user_id: UUID,
    request: Request,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return await _admin_set_youtube_access(
        user_id, enabled=False, request=request, db=db, settings=settings
    )


@router.post("/admin/users/{user_id}/reset-traffic")
async def site_admin_reset_traffic(
    user_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user = await _admin_get_user(db, user_id)
    sub = await get_active_subscription(db, user.id)
    if not sub or not sub.marzban_username:
        raise HTTPException(status_code=404, detail="Нет активной подписки")
    ok = await MarzbanClient(settings).reset_user_usage(sub.marzban_username)
    if not ok:
        raise HTTPException(status_code=404, detail="Пользователь не найден в VPN-панели")
    from decimal import Decimal as _Dec

    sub.traffic_used_gb = _Dec("0")
    await db.commit()
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/verify-email")
async def site_admin_verify_email(
    user_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Manually confirm the email and grant the standard trial if none exists."""
    user = await _admin_get_user(db, user_id)
    if not user.email:
        raise HTTPException(status_code=400, detail="У пользователя нет email")
    user.email_verified = True
    if not await get_active_subscription(db, user.id):
        await create_trial(
            db,
            user,
            settings,
            traffic_gb=None,
            device_limit=SITE_BASE_DEVICES,
            duration_days=SITE_TRIAL_DAYS,
        )
    await db.commit()
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/users/{user_id}/devices/{device_id}/kick")
async def site_admin_kick_device(
    user_id: UUID,
    device_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    user = await _admin_get_user(db, user_id)
    result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.ends_at.desc())
        .limit(1)
    )
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Нет подписки")
    device = await kick_device(db, subscription_id=sub.id, device_id=device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Устройство не найдено")
    return await _admin_user_detail(db, user, settings)


@router.post("/admin/orders/{order_id}/confirm")
async def site_admin_confirm_order(
    order_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Manually mark a pending order as paid (grants the subscription)."""
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    if order.status == OrderStatus.paid:
        return {"ok": True, "order_status": "paid", "created": False}
    if order.status != OrderStatus.pending:
        raise HTTPException(status_code=400, detail=f"Заказ в статусе {order.status.value}")
    order, sub, created = await mark_order_paid(
        db,
        order=order,
        external_id=order.payment_external_id or f"manual-{order.payment_label}",
        raw={"manual": True, "via": "site_admin"},
        settings=settings,
    )
    return {"ok": True, "order_status": order.status.value, "created": created}


@router.post("/admin/users/{user_id}/block")
async def site_admin_block_user(
    user_id: UUID,
    body: dict = Body(...),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Block/unblock user: no site access, VPN traffic disabled in Marzban."""
    user = await _admin_get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Нельзя заблокировать самого себя")
    blocked = bool(body.get("blocked", True))
    reason_code = (body.get("reason") or "").strip() or None
    if blocked and reason_code and reason_code not in BLOCK_REASONS:
        raise HTTPException(status_code=400, detail="Неизвестная причина блокировки")
    user.is_blocked = blocked
    if blocked:
        user.block_reason = reason_code
        user.blocked_at = datetime.now(timezone.utc)
    else:
        user.block_reason = None
        user.blocked_at = None
    subs = (
        await db.execute(select(Subscription).where(Subscription.user_id == user.id))
    ).scalars().all()
    marzban = MarzbanClient(settings)
    new_status = "disabled" if blocked else "active"
    errors = []
    for sub in subs:
        if sub.marzban_username:
            try:
                await marzban.modify_user(sub.marzban_username, status=new_status)
            except Exception as exc:
                log.warning("admin_block_marzban_failed", username=sub.marzban_username, error=str(exc))
                errors.append(sub.marzban_username)
    await db.commit()
    email_sent = False
    if blocked and user.email:
        reason = BLOCK_REASONS.get(reason_code or "suspicious_activity", BLOCK_REASONS["suspicious_activity"])
        try:
            email_sent = await send_block_email(user.email, reason["text"], reason["clause"], settings)
        except Exception as exc:
            log.warning("block_email_error", error=str(exc))
    return {"ok": True, "blocked": blocked, "marzban_errors": errors, "email_sent": email_sent}


@router.get("/admin/block-reasons")
async def site_admin_block_reasons(_admin: User = Depends(require_admin)) -> dict:
    return {"reasons": [{"code": c, "title": r["title"], "clause": r["clause"]} for c, r in BLOCK_REASONS.items()]}


@router.get("/admin/whitelist")
async def site_admin_whitelist_list(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.entities import RegistrationWhitelist
    rows = (await db.execute(select(RegistrationWhitelist).order_by(RegistrationWhitelist.created_at.desc()))).scalars().all()
    return {"items": [{"id": str(r.id), "email": r.email, "note": r.note, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]}


@router.get("/admin/registration-denials")
async def site_admin_registration_denials(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            text(
                "SELECT d.email, count(*) AS attempts, max(d.created_at) AS last_at, "
                "(array_agg(d.reason ORDER BY d.created_at DESC))[1] AS reason, "
                "(array_agg(d.ip ORDER BY d.created_at DESC))[1] AS ip, "
                "EXISTS(SELECT 1 FROM registration_whitelist w WHERE w.email = d.email) AS whitelisted, "
                "EXISTS(SELECT 1 FROM users u WHERE u.email = d.email AND u.email_verified) AS registered "
                "FROM registration_denials d GROUP BY d.email "
                "ORDER BY last_at DESC LIMIT 300"
            )
        )
    ).all()
    total = (
        await db.execute(text("SELECT count(DISTINCT email) FROM registration_denials"))
    ).scalar()
    return {
        "items": [
            {
                "email": row.email,
                "attempts": int(row.attempts),
                "last_at": row.last_at.isoformat() if row.last_at else None,
                "reason": row.reason,
                "ip": row.ip,
                "whitelisted": row.whitelisted,
                "registered": row.registered,
            }
            for row in rows
        ],
        "total": int(total or 0),
    }


@router.post("/admin/whitelist")
async def site_admin_whitelist_add(
    body: dict = Body(...),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.entities import RegistrationWhitelist
    email = (body.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Некорректный email")
    note = (body.get("note") or "").strip() or None
    existing = (await db.execute(select(RegistrationWhitelist).where(RegistrationWhitelist.email == email))).scalar_one_or_none()
    if existing:
        return {"ok": True, "already": True}
    db.add(RegistrationWhitelist(email=email, note=note))
    await db.commit()
    return {"ok": True}


@router.delete("/admin/whitelist/{entry_id}")
async def site_admin_whitelist_delete(
    entry_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.entities import RegistrationWhitelist
    row = await db.get(RegistrationWhitelist, entry_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.delete("/admin/users/{user_id}")
async def site_admin_delete_user(
    user_id: UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Delete the user and all their data; cuts VPN/proxy access first."""
    user = await _admin_get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Нельзя удалить самого себя")
    if user.is_admin:
        raise HTTPException(status_code=400, detail="Нельзя удалить администратора")

    subs = (
        await db.execute(select(Subscription).where(Subscription.user_id == user.id))
    ).scalars().all()

    # External access is best-effort: a dead Marzban/Telemt must not block deletion.
    marzban = MarzbanClient(settings)
    for sub in subs:
        if sub.marzban_username:
            try:
                await marzban.delete_user(sub.marzban_username)
            except Exception as exc:
                log.warning(
                    "admin_delete_marzban_failed",
                    username=sub.marzban_username,
                    error=str(exc),
                )

    if await get_proxy_access(db, user.id):
        try:
            await revoke_proxy_access(db, user=user)
        except Exception as exc:
            log.warning("admin_delete_proxy_revoke_failed", user_id=str(user.id), error=str(exc))

    sub_ids = [s.id for s in subs]
    await db.execute(delete(CasinoSpin).where(CasinoSpin.user_id == user.id))
    if sub_ids:
        await db.execute(
            delete(SubscriptionDevice).where(SubscriptionDevice.subscription_id.in_(sub_ids))
        )
    await db.execute(delete(Subscription).where(Subscription.user_id == user.id))
    await db.execute(delete(ProxyAccess).where(ProxyAccess.user_id == user.id))
    order_ids = (
        await db.execute(select(Order.id).where(Order.user_id == user.id))
    ).scalars().all()
    tx_clauses = [
        BalanceTransaction.user_id == user.id,
        BalanceTransaction.source_user_id == user.id,
    ]
    if order_ids:
        tx_clauses.append(BalanceTransaction.order_id.in_(order_ids))
    await db.execute(delete(BalanceTransaction).where(or_(*tx_clauses)))
    if order_ids:
        await db.execute(delete(Payment).where(Payment.order_id.in_(order_ids)))
    await db.execute(delete(Order).where(Order.user_id == user.id))
    await db.execute(delete(PromoRedemption).where(PromoRedemption.user_id == user.id))
    await db.execute(update(User).where(User.referred_by_id == user.id).values(referred_by_id=None))
    thread_ids = (
        await db.execute(select(SupportThread.id).where(SupportThread.user_id == user.id))
    ).scalars().all()
    if thread_ids:
        await db.execute(delete(SupportMessage).where(SupportMessage.thread_id.in_(thread_ids)))
        await db.execute(delete(SupportThread).where(SupportThread.id.in_(thread_ids)))
    await db.delete(user)
    await db.commit()
    log.info("admin_user_deleted", user_id=str(user_id), by=str(admin.id))
    return {"ok": True, "deleted": str(user_id)}


# ── Site admin: promo codes ────────────────────────────────────────────


@router.get("/admin/promos")
async def site_admin_promos(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    result = await db.execute(
        select(PromoCode).order_by(PromoCode.created_at.desc()).limit(100)
    )
    return [serialize_promo(p) for p in result.scalars()]


@router.post("/admin/promos")
async def site_admin_create_promo(
    body: SiteAdminPromoIn,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a checkout promo: kind=percent (1..90) or kind=days (bonus days)."""
    if body.only_months is not None and body.only_months not in SITE_PERIODS:
        raise HTTPException(
            status_code=400,
            detail="Срок должен быть 1, 3, 6 или 12 месяцев",
        )
    if body.kind == "percent" and not 1 <= body.value <= 90:
        raise HTTPException(status_code=400, detail="Скидка должна быть 1–90%")
    code = normalize_code(body.code or "") or secrets.token_hex(4).upper()
    if len(code) < 2:
        raise HTTPException(status_code=400, detail="Код слишком короткий")
    existing = await db.execute(select(PromoCode).where(func.upper(PromoCode.code) == code))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Такой промокод уже есть")
    promo = PromoCode(
        code=code,
        kind=body.kind,
        percent=body.value if body.kind == "percent" else None,
        days=body.value,
        max_uses=body.max_uses,
        expires_at=bonus_window(body.valid_days),
        note=body.note,
        only_months=body.only_months,
    )
    db.add(promo)
    await db.commit()
    await db.refresh(promo)
    return serialize_promo(promo)


@router.post("/admin/promos/{promo_id}/toggle")
async def site_admin_toggle_promo(
    promo_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    promo = await db.get(PromoCode, promo_id)
    if not promo:
        raise HTTPException(status_code=404, detail="Промокод не найден")
    promo.is_active = not promo.is_active
    await db.commit()
    return serialize_promo(promo)


@router.delete("/admin/promos/{promo_id}")
async def site_admin_delete_promo(
    promo_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    promo = await db.get(PromoCode, promo_id)
    if not promo:
        raise HTTPException(status_code=404, detail="Промокод не найден")
    await db.execute(delete(PromoRedemption).where(PromoRedemption.promo_id == promo.id))
    await db.delete(promo)
    await db.commit()
    return {"ok": True, "deleted": str(promo_id)}


# ── Support chat ──────────────────────────────────────────────────────────

def _msg_payload(m: SupportMessage) -> dict:
    return {
        "id": str(m.id),
        "sender": m.sender,
        "text": m.text,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


async def _get_or_create_thread(db: AsyncSession, user: User, create: bool) -> SupportThread | None:
    thread = (
        await db.execute(select(SupportThread).where(SupportThread.user_id == user.id))
    ).scalar_one_or_none()
    if thread is None and create:
        thread = SupportThread(user_id=user.id)
        db.add(thread)
        await db.flush()
    return thread


@router.get("/support/thread")
async def site_support_thread(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    thread = await _get_or_create_thread(db, user, False)
    if thread is None:
        return {"thread_id": None, "unread": 0, "messages": []}
    thread.user_unread = 0
    msgs = (
        await db.execute(
            select(SupportMessage)
            .where(SupportMessage.thread_id == thread.id)
            .order_by(SupportMessage.created_at)
            .limit(500)
        )
    ).scalars().all()
    await db.commit()
    return {
        "thread_id": str(thread.id),
        "unread": 0,
        "messages": [_msg_payload(m) for m in msgs],
    }


@router.get("/support/unread")
async def site_support_unread(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    thread = await _get_or_create_thread(db, user, False)
    return {"unread": thread.user_unread if thread else 0}


@router.post("/support/messages")
async def site_support_send(
    body: SiteSupportMessageIn,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Пустое сообщение")
    thread = await _get_or_create_thread(db, user, True)
    thread.admin_unread = (thread.admin_unread or 0) + 1
    msg = SupportMessage(thread_id=thread.id, sender="user", text=text)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return {"thread_id": str(thread.id), "message": _msg_payload(msg)}


@router.get("/admin/support/threads")
async def site_admin_support_threads(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list:
    rows = (
        await db.execute(
            select(SupportThread, User)
            .join(User, SupportThread.user_id == User.id)
            .order_by(SupportThread.updated_at.desc())
            .limit(200)
        )
    ).all()
    out = []
    for thread, owner in rows:
        last = (
            await db.execute(
                select(SupportMessage)
                .where(SupportMessage.thread_id == thread.id)
                .order_by(SupportMessage.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        out.append(
            {
                "id": str(thread.id),
                "email": owner.email,
                "unread": thread.admin_unread or 0,
                "updated_at": thread.updated_at.isoformat() if thread.updated_at else None,
                "last_message": _msg_payload(last) if last else None,
            }
        )
    return out


@router.get("/admin/support/threads/{thread_id}")
async def site_admin_support_thread(
    thread_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    thread = await db.get(SupportThread, thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Диалог не найден")
    thread.admin_unread = 0
    owner = await db.get(User, thread.user_id)
    msgs = (
        await db.execute(
            select(SupportMessage)
            .where(SupportMessage.thread_id == thread.id)
            .order_by(SupportMessage.created_at)
            .limit(1000)
        )
    ).scalars().all()
    await db.commit()
    return {
        "thread_id": str(thread.id),
        "email": owner.email if owner else None,
        "messages": [_msg_payload(m) for m in msgs],
    }


@router.post("/admin/support/threads/{thread_id}/reply")
async def site_admin_support_reply(
    thread_id: UUID,
    body: SiteSupportMessageIn,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Пустое сообщение")
    thread = await db.get(SupportThread, thread_id)
    if not thread:
        raise HTTPException(status_code=404, detail="Диалог не найден")
    thread.user_unread = (thread.user_unread or 0) + 1
    msg = SupportMessage(thread_id=thread.id, sender="admin", text=text)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return {"message": _msg_payload(msg)}


# ---------- Personal bonus links ----------
_BONUS_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_BONUS_BLOCKED = "Ваш аккаунт заблокирован. Напишите в поддержку: support.enigmapn@gmail.com"
_PERIOD_BONUS_NOT_ELIGIBLE = (
    "Для получения еженедельных и ежемесячных бонусов нужен уровень VIP Бронза "
    "и хотя бы 1 ГБ использованного трафика за период."
)


def _bonus_code() -> str:
    return "".join(secrets.choice(_BONUS_ALPHABET) for _ in range(10))


def _bonus_payload(r) -> dict:
    return {
        "id": str(r.id),
        "code": r.code,
        "days": r.days,
        "email": r.email,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "redeemed_at": r.redeemed_at.isoformat() if r.redeemed_at else None,
    }


_BONUS_SELECT = (
    "SELECT b.id, b.code, b.days, b.created_at, b.redeemed_at, u.email "
    "FROM site_bonuses b JOIN users u ON u.id = b.user_id "
)


@router.get("/vip")
async def site_vip(user: User = Depends(get_site_user)) -> dict:
    return vip_status_payload(int(getattr(user, "vip_traffic_bytes", 0) or 0))


@router.get("/bonuses")
async def site_my_bonuses(
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            text(
                "SELECT code, days, created_at, redeemed_at, created_by "
                "FROM site_bonuses WHERE user_id = :u "
                "ORDER BY (redeemed_at IS NULL) DESC, created_at DESC LIMIT 100"
            ),
            {"u": user.id},
        )
    ).all()
    items = [
        {
            "code": row.code,
            "days": row.days,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "redeemed_at": row.redeemed_at.isoformat() if row.redeemed_at else None,
            "source": "vip" if row.created_by is None else "gift",
        }
        for row in rows
    ]
    return {"available": sum(row.redeemed_at is None for row in rows), "items": items}


@router.get("/admin/bonuses")
async def site_admin_bonuses(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (await db.execute(text(_BONUS_SELECT + "ORDER BY b.created_at DESC LIMIT 100"))).all()
    return [_bonus_payload(r) for r in rows]


@router.post("/admin/bonuses")
async def site_admin_bonus_create(
    body: dict = Body(...),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    email = str(body.get("email") or "").strip().lower()
    try:
        days = int(body.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    if not 1 <= days <= 3650:
        raise HTTPException(status_code=400, detail="Количество дней: от 1 до 3650")
    user = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Аккаунт с такой почтой не найден")
    for _ in range(5):
        code = _bonus_code()
        exists = (
            await db.execute(
                text(
                    "SELECT 1 FROM site_bonuses WHERE code = :c "
                    "UNION ALL SELECT 1 FROM site_period_bonuses WHERE code = :c LIMIT 1"
                ),
                {"c": code},
            )
        ).first()
        if not exists:
            break
    else:
        raise HTTPException(status_code=500, detail="Не удалось сгенерировать код, попробуйте ещё раз")
    await db.execute(
        text(
            "INSERT INTO site_bonuses (id, code, user_id, days, created_by) "
            "VALUES (:id, :c, :u, :d, :a)"
        ),
        {"id": uuid4(), "c": code, "u": user.id, "d": days, "a": admin.id},
    )
    await db.commit()
    row = (await db.execute(text(_BONUS_SELECT + "WHERE b.code = :c"), {"c": code})).first()
    sent = await send_bonus_email(
        user.email, days, f"https://{settings.web_domain}/bonus/{code}", settings
    )
    return {**_bonus_payload(row), "email_sent": sent}


@router.delete("/admin/bonuses/{bonus_id}")
async def site_admin_bonus_delete(
    bonus_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(text("DELETE FROM site_bonuses WHERE id = :id"), {"id": bonus_id})
    await db.commit()
    return {"ok": True}


_PERIOD_BONUS_SUMMARY = (
    "SELECT b.id, b.code, b.kind, b.period_start, b.period_end, b.created_at, "
    "COUNT(g.user_id) AS eligible_count, COALESCE(SUM(g.hours), 0) AS total_hours, "
    "COUNT(g.redeemed_at) AS redeemed_count "
    "FROM site_period_bonuses b "
    "LEFT JOIN site_period_bonus_grants g ON g.bonus_id = b.id "
)


def _period_bonus_payload(row, settings: Settings) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "url": f"https://{settings.web_domain}/bonus/{row.code}",
        "kind": row.kind,
        "period_start": row.period_start.isoformat() if row.period_start else None,
        "period_end": row.period_end.isoformat() if row.period_end else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "eligible_count": int(row.eligible_count),
        "total_hours": int(row.total_hours),
        "redeemed_count": int(row.redeemed_count),
    }


@router.post("/admin/period-bonuses")
async def site_admin_period_bonus_create(
    body: dict = Body(...),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    kind = str(body.get("kind") or "")
    if kind not in {"weekly", "monthly"}:
        raise HTTPException(status_code=400, detail="Тип бонуса: weekly или monthly")

    period_end = datetime.now(timezone.utc)
    period_start = period_end - timedelta(days=7 if kind == "weekly" else 30)
    users = (
        await db.execute(
            text(
                "SELECT u.id, u.email, u.vip_rank, "
                "array_agg(DISTINCT s.marzban_username) "
                "FILTER (WHERE s.marzban_username IS NOT NULL) AS usernames "
                "FROM users u JOIN subscriptions s ON s.user_id = u.id "
                "WHERE u.email IS NOT NULL AND u.is_blocked = false AND u.vip_rank >= 1 "
                "GROUP BY u.id, u.email, u.vip_rank"
            )
        )
    ).all()
    await db.commit()

    marzban = MarzbanClient(settings)
    grants: list[dict] = []
    for row in users:
        traffic_bytes = 0
        for username in row.usernames or []:
            try:
                traffic_bytes += await marzban.get_user_usage(username, period_start, period_end)
            except Exception as exc:
                await db.rollback()
                raise HTTPException(
                    status_code=502,
                    detail=f"Не удалось получить статистику VPN: {exc}",
                ) from exc
        hours = period_bonus_hours(traffic_bytes, int(row.vip_rank), kind)
        if hours > 0:
            grants.append(
                {
                    "user_id": row.id,
                    "traffic_bytes": traffic_bytes,
                    "vip_rank": int(row.vip_rank),
                    "hours": hours,
                }
            )

    for _ in range(5):
        code = _bonus_code()
        exists = (
            await db.execute(
                text(
                    "SELECT 1 FROM site_bonuses WHERE code = :c "
                    "UNION ALL SELECT 1 FROM site_period_bonuses WHERE code = :c LIMIT 1"
                ),
                {"c": code},
            )
        ).first()
        if not exists:
            break
    else:
        raise HTTPException(status_code=500, detail="Не удалось сгенерировать код, попробуйте ещё раз")

    bonus_id = uuid4()
    await db.execute(
        text(
            "INSERT INTO site_period_bonuses "
            "(id, code, kind, period_start, period_end, created_by) "
            "VALUES (:id, :code, :kind, :period_start, :period_end, :created_by)"
        ),
        {
            "id": bonus_id,
            "code": code,
            "kind": kind,
            "period_start": period_start,
            "period_end": period_end,
            "created_by": admin.id,
        },
    )
    if grants:
        await db.execute(
            text(
                "INSERT INTO site_period_bonus_grants "
                "(bonus_id, user_id, traffic_bytes, vip_rank, hours) "
                "VALUES (:bonus_id, :user_id, :traffic_bytes, :vip_rank, :hours)"
            ),
            [{"bonus_id": bonus_id, **grant} for grant in grants],
        )
    await db.commit()
    created = (
        await db.execute(
            text(
                _PERIOD_BONUS_SUMMARY
                + "WHERE b.id = :id "
                + "GROUP BY b.id, b.code, b.kind, b.period_start, b.period_end, b.created_at"
            ),
            {"id": bonus_id},
        )
    ).one()
    return _period_bonus_payload(created, settings)


@router.get("/admin/period-bonuses")
async def site_admin_period_bonuses(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    rows = (
        await db.execute(
            text(
                _PERIOD_BONUS_SUMMARY
                + "GROUP BY b.id, b.code, b.kind, b.period_start, b.period_end, b.created_at "
                + "ORDER BY b.created_at DESC"
            )
        )
    ).all()
    return [_period_bonus_payload(row, settings) for row in rows]


@router.get("/admin/period-bonuses/{bonus_id}")
async def site_admin_period_bonus_detail(
    bonus_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    row = (
        await db.execute(
            text(
                _PERIOD_BONUS_SUMMARY
                + "WHERE b.id = :id "
                + "GROUP BY b.id, b.code, b.kind, b.period_start, b.period_end, b.created_at"
            ),
            {"id": bonus_id},
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Бонус не найден")

    grants = (
        await db.execute(
            text(
                "SELECT u.email, g.traffic_bytes, g.vip_rank, g.hours, g.redeemed_at "
                "FROM site_period_bonus_grants g JOIN users u ON u.id = g.user_id "
                "WHERE g.bonus_id = :id ORDER BY g.hours DESC, g.traffic_bytes DESC, u.email"
            ),
            {"id": bonus_id},
        )
    ).all()
    rank_names = [name for _threshold, name, _days in RANKS]
    return {
        **_period_bonus_payload(row, settings),
        "grants": [
            {
                "email": grant.email,
                "traffic_bytes": int(grant.traffic_bytes),
                "vip_rank": int(grant.vip_rank),
                "rank_name": (
                    rank_names[int(grant.vip_rank) - 1]
                    if 1 <= int(grant.vip_rank) <= len(rank_names)
                    else "—"
                ),
                "hours": int(grant.hours),
                "redeemed_at": grant.redeemed_at.isoformat() if grant.redeemed_at else None,
            }
            for grant in grants
        ],
    }


@router.delete("/admin/period-bonuses/{bonus_id}")
async def site_admin_period_bonus_delete(
    bonus_id: UUID,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(text("DELETE FROM site_period_bonuses WHERE id = :id"), {"id": bonus_id})
    await db.commit()
    return {"ok": True}


def _valid_bonus_code(code: str) -> bool:
    return 4 <= len(code) <= 32 and all(ch in _BONUS_ALPHABET for ch in code)


@router.get("/bonus/{code}")
async def site_bonus_info(
    code: str,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail=_BONUS_BLOCKED)
    if not _valid_bonus_code(code):
        return {"status": "invalid"}
    row = (
        await db.execute(
            text(
                "SELECT days, redeemed_at FROM site_bonuses "
                "WHERE code = :c AND user_id = :u"
            ),
            {"c": code, "u": user.id},
        )
    ).first()
    if row:
        if row.redeemed_at:
            return {"status": "redeemed", "days": row.days}
        return {"status": "available", "days": row.days}

    period_bonus = (
        await db.execute(
            text(
                "SELECT b.kind, g.user_id, g.hours, g.redeemed_at "
                "FROM site_period_bonuses b "
                "LEFT JOIN site_period_bonus_grants g "
                "ON g.bonus_id = b.id AND g.user_id = :u "
                "WHERE b.code = :c"
            ),
            {"c": code, "u": user.id},
        )
    ).first()
    if not period_bonus:
        return {"status": "invalid"}
    if period_bonus.user_id is None:
        return {"status": "not_eligible", "kind": period_bonus.kind}
    if period_bonus.redeemed_at:
        return {
            "status": "redeemed",
            "hours": int(period_bonus.hours),
            "kind": period_bonus.kind,
        }
    return {
        "status": "available",
        "hours": int(period_bonus.hours),
        "kind": period_bonus.kind,
    }


@router.post("/bonus/{code}/redeem")
async def site_bonus_redeem(
    code: str,
    user: User = Depends(get_site_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if getattr(user, "is_blocked", False):
        raise HTTPException(status_code=403, detail=_BONUS_BLOCKED)
    if not _valid_bonus_code(code):
        raise HTTPException(status_code=410, detail="Бонус недействителен")
    row = (await db.execute(
        text(
            "UPDATE site_bonuses SET redeemed_at = now() "
            "WHERE code = :c AND user_id = :u AND redeemed_at IS NULL RETURNING days"
        ),
        {"c": code, "u": user.id},
    )).first()
    if row:
        days = int(row[0])
        try:
            sub = await grant_subscription(db, user=user, days=days, settings=settings, notify=False)
        except Exception as exc:
            await db.rollback()
            log.warning("site_bonus_redeem_failed", user_id=str(user.id), error=str(exc))
            raise HTTPException(status_code=502, detail="Не удалось начислить бонус. Попробуйте ещё раз через минуту.") from exc
        await db.commit()
        return {"status": "redeemed", "days": days, "ends_at": sub.ends_at.isoformat() if sub.ends_at else None}

    period_row = (
        await db.execute(
            text(
                "UPDATE site_period_bonus_grants "
                "SET redeemed_at = now() "
                "WHERE bonus_id = (SELECT id FROM site_period_bonuses WHERE code = :c) "
                "AND user_id = :u AND redeemed_at IS NULL "
                "RETURNING hours"
            ),
            {"c": code, "u": user.id},
        )
    ).first()
    if period_row:
        hours = int(period_row.hours)
        try:
            sub = await grant_subscription(
                db,
                user=user,
                days=0,
                hours=hours,
                settings=settings,
                notify=False,
            )
        except Exception as exc:
            await db.rollback()
            log.warning("site_period_bonus_redeem_failed", user_id=str(user.id), error=str(exc))
            raise HTTPException(status_code=502, detail="Не удалось начислить бонус. Попробуйте ещё раз через минуту.") from exc
        await db.commit()
        return {
            "status": "redeemed",
            "hours": hours,
            "ends_at": sub.ends_at.isoformat() if sub.ends_at else None,
        }

    period_bonus = (
        await db.execute(
            text("SELECT id FROM site_period_bonuses WHERE code = :c"),
            {"c": code},
        )
    ).first()
    if not period_bonus:
        await db.rollback()
        raise HTTPException(status_code=410, detail="Бонус недействителен")
    grant = (
        await db.execute(
            text(
                "SELECT 1 FROM site_period_bonus_grants "
                "WHERE bonus_id = :b AND user_id = :u"
            ),
            {"b": period_bonus.id, "u": user.id},
        )
    ).first()
    await db.rollback()
    if not grant:
        raise HTTPException(status_code=403, detail=_PERIOD_BONUS_NOT_ELIGIBLE)
    raise HTTPException(status_code=410, detail="Бонус недействителен")
