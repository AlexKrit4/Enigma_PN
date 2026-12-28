from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.entities import User
from app.services.marzban import MarzbanClient
from app.services.provisioning import grant_subscription
from app.services.vip import GIB, period_bonus_hours, vip_bonus_percent


@pytest.mark.parametrize(
    ("rank", "expected"),
    [(rank, (rank - 1) * 10) for rank in range(1, 9)],
)
def test_vip_bonus_percent(rank: int, expected: int) -> None:
    assert vip_bonus_percent(rank) == expected


@pytest.mark.parametrize(
    ("traffic_bytes", "rank", "kind", "expected"),
    [
        (100 * GIB, 0, "weekly", 0),
        (99 * GIB // 100, 1, "weekly", 0),
        (GIB, 1, "weekly", 1),
        (12 * GIB, 1, "weekly", 2),
        (50 * GIB, 2, "weekly", 11),
        (100 * GIB, 8, "monthly", 17),
        (25 * GIB, 3, "monthly", 3),
    ],
)
def test_period_bonus_hours(
    traffic_bytes: int,
    rank: int,
    kind: str,
    expected: int,
) -> None:
    assert period_bonus_hours(traffic_bytes, rank, kind) == expected


@pytest.mark.asyncio
async def test_grant_subscription_rejects_zero_total_hours() -> None:
    with pytest.raises(ValueError, match="at least one hour"):
        await grant_subscription(
            AsyncMock(spec=AsyncSession),
            user=User(id=uuid4()),
            days=0,
            hours=0,
            settings=Settings(marzban_mock=True),
        )


@pytest.mark.asyncio
async def test_mock_user_usage_returns_stored_traffic() -> None:
    client = MarzbanClient(Settings(marzban_mock=True))
    await client.create_user(
        username="period-bonus-usage",
        expire_ts=2_000_000_000,
        data_limit_bytes=None,
    )
    client._mock_store["period-bonus-usage"]["used_traffic"] = 1234

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    end = datetime(2025, 1, 8, tzinfo=timezone.utc)
    assert await client.get_user_usage("period-bonus-usage", start, end) == 1234
    assert await client.get_user_usage("missing", start, end) == 0
