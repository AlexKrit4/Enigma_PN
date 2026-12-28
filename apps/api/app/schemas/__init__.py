from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    group_name: str
    duration_days: int
    traffic_gb: int | None
    device_limit: int
    price_rub: Decimal
    is_active: bool
    sort_order: int


class DeviceOut(BaseModel):
    id: uuid.UUID
    hwid: str
    label: str
    device_os: str | None = None
    device_model: str | None = None
    is_blocked: bool = False
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    starts_at: datetime
    ends_at: datetime
    days_left: int | None = None
    traffic_limit_gb: int | None
    traffic_used_gb: Decimal
    device_limit: int
    devices_used: int = 0
    devices: list[DeviceOut] | None = None
    title: str | None = None
    sub_url: str | None = None
    happ_deep_link: str | None = None
    happ_open_url: str | None = None
    plan: PlanOut | None = None


class ProxyOut(BaseModel):
    id: str
    status: str
    starts_at: datetime | str | None = None
    ends_at: datetime | str | None = None
    active: bool = False
    title: str | None = None
    host: str | None = None
    port: str | None = None
    username: str | None = None
    password: str | None = None
    secret: str | None = None  # legacy MTProto field; unused for SOCKS5
    tg_url: str | None = None
    https_url: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    telegram_id: int | None
    username: str | None
    email: str | None
    is_admin: bool
    created_at: datetime
    subscription: SubscriptionOut | None = None
    proxy: ProxyOut | None = None


class TelegramAuthIn(BaseModel):
    telegram_id: int
    username: str | None = None
    first_name: str | None = None
    init_data: str | None = None


class OrderCreateIn(BaseModel):
    plan_id: uuid.UUID
    telegram_id: int | None = None


class CustomOrderCreateIn(BaseModel):
    telegram_id: int
    traffic_gb: int = Field(ge=1, le=10000)
    days: int = Field(ge=1, le=3650)
    device_limit: int = Field(ge=1, le=20)


class CustomQuoteIn(BaseModel):
    traffic_gb: int = Field(ge=1, le=10000)
    days: int = Field(ge=1, le=3650)
    device_limit: int = Field(ge=1, le=20)


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    amount: Decimal
    currency: str
    payment_provider: str
    payment_label: str
    payment_url: str | None = None
    created_at: datetime
    paid_at: datetime | None
    title: str | None = None
    meta: dict | None = None


class TrialCreateIn(BaseModel):
    telegram_id: int
    username: str | None = None


class AdminWebLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class AdminExtendIn(BaseModel):
    days: int = Field(gt=0, le=3650)


class AdminGrantIn(BaseModel):
    days: int = Field(gt=0, le=3650)
    traffic_gb: int | None = Field(default=None, ge=0)
    clear_traffic_limit: bool = False
    device_limit: int | None = Field(default=None, ge=1, le=10000)
    username: str | None = None


class AdminLimitsIn(BaseModel):
    traffic_gb: int | None = Field(default=None, ge=0)
    clear_traffic_limit: bool = False
    device_limit: int | None = Field(default=None, ge=1, le=10000)


class AdminBroadcastIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    audience: str = Field(default="active")  # all | active


class AdminPlanIn(BaseModel):
    slug: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    group_name: str = "для себя"
    duration_days: int = Field(gt=0, le=3650)
    traffic_gb: int | None = Field(default=None, ge=0)
    device_limit: int = Field(default=2, ge=1, le=50)
    price_rub: Decimal = Field(ge=0)
    is_active: bool = True
    sort_order: int = 0


class AdminPlanPatchIn(BaseModel):
    name: str | None = None
    group_name: str | None = None
    duration_days: int | None = Field(default=None, gt=0, le=3650)
    traffic_gb: int | None = Field(default=None, ge=0)
    device_limit: int | None = Field(default=None, ge=1, le=50)
    price_rub: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    sort_order: int | None = None


class AdminPromoIn(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    days: int = Field(default=30, gt=0, le=3650)
    traffic_gb: int | None = Field(default=None, ge=0)
    device_limit: int | None = Field(default=None, ge=1, le=50)
    max_uses: int | None = Field(default=None, ge=1)
    note: str | None = Field(default=None, max_length=255)


class StatsOut(BaseModel):
    users_total: int
    subscriptions_active: int
    subscriptions_trial: int
    orders_paid: int
    mrr_rub: Decimal
    revenue_today_rub: Decimal = Decimal("0")
    revenue_7d_rub: Decimal = Decimal("0")
    pending_orders: int = 0


class SiteRegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    ref_code: str | None = Field(default=None, max_length=16)
    turnstile_token: str | None = Field(default=None, max_length=2048)


class SiteLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SiteOrderIn(BaseModel):
    months: int = Field(ge=1, le=12)
    extra_devices: int = Field(default=0, ge=0, le=45)
    promo: str | None = Field(default=None, max_length=64)
    use_balance: bool = False


class SitePromoCheckIn(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    months: int | None = None


class SiteAdminPromoIn(BaseModel):
    code: str | None = Field(default=None, max_length=64)
    kind: str = Field(pattern="^(percent|days)$")
    value: int = Field(gt=0, le=3650)
    max_uses: int | None = Field(default=None, ge=1)
    valid_days: int | None = Field(default=None, ge=1, le=3650)
    only_months: int | None = None
    note: str | None = Field(default=None, max_length=255)


class SiteDevicesOrderIn(BaseModel):
    extra_devices: int = Field(ge=1, le=45)


class SiteProxyOrderIn(BaseModel):
    months: int = Field(ge=1, le=12)


class SiteVerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=8)


class SiteResendIn(BaseModel):
    email: EmailStr


class SiteSupportMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
