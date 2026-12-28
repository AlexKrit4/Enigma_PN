from __future__ import annotations

import logging

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.db import SessionLocal
from app.services.marzban import MarzbanClient
from app.services.period_bonus import auto_create_period_bonus
from app.services.provisioning import expire_due_extra_devices, expire_due_subscriptions
from app.services.proxy import expire_due_proxy_access, reconcile_web_users
from app.services.vip import poll_traffic

logger = logging.getLogger(__name__)


async def startup(ctx: dict) -> None:
    ctx["settings"] = get_settings()


async def expire_subscriptions(ctx: dict) -> int:
    async with SessionLocal() as db:
        n = await expire_due_subscriptions(db, ctx["settings"])
        return n + await expire_due_extra_devices(db, ctx["settings"])


async def expire_proxy(ctx: dict) -> int:
    async with SessionLocal() as db:
        n = await expire_due_proxy_access(db)
        await reconcile_web_users(db)
        await db.commit()
        return n


async def vip_traffic_check(ctx: dict) -> int:
    async with SessionLocal() as db:
        return await poll_traffic(db, ctx["settings"])


async def health_check_nodes(ctx: dict) -> bool:
    client = MarzbanClient(ctx["settings"])
    return await client.health()


async def weekly_period_bonus(ctx: dict) -> None:
    async with SessionLocal() as db:
        bonus_id = await auto_create_period_bonus(db, ctx["settings"], "weekly")
    if bonus_id is None:
        logger.info("Weekly period bonus skipped")
    else:
        logger.info("Weekly period bonus created: %s", bonus_id)


async def monthly_period_bonus(ctx: dict) -> None:
    async with SessionLocal() as db:
        bonus_id = await auto_create_period_bonus(db, ctx["settings"], "monthly")
    if bonus_id is None:
        logger.info("Monthly period bonus skipped")
    else:
        logger.info("Monthly period bonus created: %s", bonus_id)


class WorkerSettings:
    functions = [
        expire_subscriptions,
        expire_proxy,
        health_check_nodes,
        vip_traffic_check,
        weekly_period_bonus,
        monthly_period_bonus,
    ]
    cron_jobs = [
        cron(expire_subscriptions, minute={0, 15, 30, 45}),
        cron(expire_proxy, minute={7, 22, 37, 52}),
        cron(health_check_nodes, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}),
        cron(vip_traffic_check, minute=set(range(60)), second=30),
        # 00:00 UTC = 03:00 MSK.
        cron(weekly_period_bonus, weekday=0, hour=0, minute=0),
        cron(monthly_period_bonus, day=28, hour=0, minute=0),
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
