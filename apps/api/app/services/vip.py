"""VIP-лестница: ранг по суммарному трафику, подарок — бонусная ссылка на почту."""

from __future__ import annotations

from secrets import choice
from uuid import uuid4

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.services.emailer import send_rank_email
from app.services.marzban import MarzbanClient

log = structlog.get_logger(__name__)

GIB = 1024**3
TIB = 1024**4
PERIOD_UNIT_BYTES = {"weekly": 5 * GIB, "monthly": 10 * GIB}

# (порог в байтах, название, подарок в днях)
RANKS: list[tuple[int, str, int]] = [
    (50 * GIB, "Бронза", 1),
    (100 * GIB, "Серебро", 3),
    (200 * GIB, "Золото", 5),
    (500 * GIB, "Платина I", 7),
    (1 * TIB, "Платина II", 10),
    (2 * TIB, "Платина III", 14),
    (4 * TIB, "Платина IV", 21),
    (10 * TIB, "Платина V", 30),
]

_BONUS_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def rank_index(traffic_bytes: int) -> int:
    """Номер достигнутого ранга: 0 — без ранга, 1..len(RANKS)."""
    idx = 0
    for i, (threshold, _name, _days) in enumerate(RANKS, start=1):
        if traffic_bytes >= threshold:
            idx = i
    return idx


def vip_bonus_percent(rank: int) -> int:
    return max(0, rank - 1) * 10


def period_bonus_hours(traffic_bytes: int, rank: int, kind: str) -> int:
    if rank < 1 or traffic_bytes < GIB:
        return 0
    return max(
        1,
        traffic_bytes * (100 + vip_bonus_percent(rank)) // (PERIOD_UNIT_BYTES[kind] * 100),
    )


def _bonus_code() -> str:
    return "".join(choice(_BONUS_ALPHABET) for _ in range(10))


async def _grant_rank_gift(db: AsyncSession, user_id, days: int) -> str | None:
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
        if exists:
            continue
        await db.execute(
            text(
                "INSERT INTO site_bonuses (id, code, user_id, days, created_by) "
                "VALUES (:id, :c, :u, :d, NULL)"
            ),
            {"id": uuid4(), "c": code, "u": user_id, "d": days},
        )
        await db.commit()
        return code
    return None


async def poll_traffic(db: AsyncSession, settings: Settings) -> int:
    """Раз в минуту: прибавляет к юзеру прирост трафика его подписок в Marzban, выдаёт ранги и подарки.

    Первый проход по юзеру (vip_initialized=false) засчитывает уже накопленный трафик
    и выставляет ранг молча — подарки только за ранги, достигнутые после запуска.
    """
    lifetime = await MarzbanClient(settings).list_lifetime_traffic()
    last = {r.marzban_username: int(r.last_bytes) for r in (await db.execute(text("SELECT * FROM vip_counters"))).all()}
    rows = (
        await db.execute(
            text(
                "SELECT u.id, u.email, u.is_blocked, u.vip_traffic_bytes, u.vip_rank, u.vip_initialized, "
                "array_agg(DISTINCT s.marzban_username) AS usernames "
                "FROM users u JOIN subscriptions s ON s.user_id = u.id "
                "WHERE s.marzban_username IS NOT NULL GROUP BY u.id"
            )
        )
    ).all()
    upgraded = 0
    for row in rows:
        names = [n for n in row.usernames if n and n in lifetime]
        if not names:
            continue
        delta = 0
        for n in names:
            cur, prev = lifetime[n], last.get(n, 0)
            delta += cur - prev if cur >= prev else cur
            await db.execute(
                text(
                    "INSERT INTO vip_counters (marzban_username, last_bytes) VALUES (:n, :b) "
                    "ON CONFLICT (marzban_username) DO UPDATE SET last_bytes = EXCLUDED.last_bytes"
                ),
                {"n": n, "b": cur},
            )
        traffic = int(row.vip_traffic_bytes) + delta
        old_rank = int(row.vip_rank)
        new_rank = max(old_rank, rank_index(traffic))
        await db.execute(
            text("UPDATE users SET vip_traffic_bytes = :t, vip_rank = :r, vip_initialized = true WHERE id = :id"),
            {"t": traffic, "r": new_rank, "id": row.id},
        )
        await db.commit()
        if new_rank <= old_rank or not row.vip_initialized or not row.email or row.is_blocked:
            continue
        # перескок через несколько рангов — подарок за каждый
        for idx in range(old_rank + 1, new_rank + 1):
            _threshold, rank_name, days = RANKS[idx - 1]
            code = await _grant_rank_gift(db, row.id, days)
            if not code:
                continue
            url = f"https://{settings.web_domain}/bonus/{code}"
            sent = await send_rank_email(row.email, rank_name, days, url, settings)
            log.info("vip_rank_gift", user_id=str(row.id), rank=rank_name, email_sent=sent)
            upgraded += 1
    return upgraded


def vip_status_payload(traffic_bytes: int) -> dict:
    idx = rank_index(traffic_bytes)
    current = None
    if idx:
        threshold, name, days = RANKS[idx - 1]
        current = {"index": idx, "name": name, "threshold_bytes": threshold, "gift_days": days}
    nxt = None
    if idx < len(RANKS):
        threshold, name, days = RANKS[idx]
        nxt = {"index": idx + 1, "name": name, "threshold_bytes": threshold, "gift_days": days}
    ranks = [
        {"index": i, "name": name, "threshold_bytes": threshold, "gift_days": days, "reached": traffic_bytes >= threshold}
        for i, (threshold, name, days) in enumerate(RANKS, start=1)
    ]
    return {"traffic_bytes": traffic_bytes, "rank": current, "next_rank": nxt, "ranks": ranks}
