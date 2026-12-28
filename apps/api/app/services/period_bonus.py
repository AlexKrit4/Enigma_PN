from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.services.marzban import MarzbanClient
from app.services.vip import period_bonus_hours

BONUS_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class PeriodBonusError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


def bonus_code() -> str:
    return "".join(secrets.choice(BONUS_ALPHABET) for _ in range(10))


async def create_period_bonus(
    db: AsyncSession,
    settings: Settings,
    kind: str,
    created_by: UUID | None,
) -> UUID:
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
                raise PeriodBonusError(
                    f"Не удалось получить статистику VPN: {exc}",
                    status_code=502,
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
        code = bonus_code()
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
        raise PeriodBonusError("Не удалось сгенерировать код, попробуйте ещё раз")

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
            "created_by": created_by,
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
    return bonus_id


async def auto_create_period_bonus(
    db: AsyncSession,
    settings: Settings,
    kind: str,
) -> UUID | None:
    recent = await db.execute(
        text(
            "SELECT 1 FROM site_period_bonuses "
            "WHERE kind = :kind AND created_at > now() - interval '12 hours' LIMIT 1"
        ),
        {"kind": kind},
    )
    if recent.first():
        return None
    return await create_period_bonus(db, settings, kind, created_by=None)
