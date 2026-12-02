from __future__ import annotations

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.db import SessionLocal
from app.services.marzban import MarzbanClient
from app.services.provisioning import expire_due_extra_devices, expire_due_subscriptions
from app.services.proxy import expire_due_proxy_access, reconcile_web_users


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


async def health_check_nodes(ctx: dict) -> bool:
    client = MarzbanClient(ctx["settings"])
    return await client.health()


class WorkerSettings:
    functions = [expire_subscriptions, expire_proxy, health_check_nodes]
    cron_jobs = [
        cron(expire_subscriptions, minute={0, 15, 30, 45}),
        cron(expire_proxy, minute={7, 22, 37, 52}),
        cron(health_check_nodes, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}),
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
