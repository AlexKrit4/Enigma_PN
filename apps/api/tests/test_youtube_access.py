from __future__ import annotations

import pytest

from app.config import Settings
from app.services.marzban import (
    BASE_VLESS_INBOUNDS,
    MarzbanClient,
    has_youtube,
    set_youtube_access,
)


@pytest.mark.asyncio
async def test_set_youtube_access_grant_is_idempotent() -> None:
    client = MarzbanClient(Settings(marzban_mock=True))
    await client.create_user(
        username="youtube-grant",
        expire_ts=2_000_000_000,
        data_limit_bytes=None,
    )

    assert (await client.get_user("youtube-grant"))["inbounds"]["vless"] == [
        *BASE_VLESS_INBOUNDS,
        "VLESS YT",
    ]
    assert await set_youtube_access(client, "youtube-grant", True, "VLESS YT") is True
    assert await set_youtube_access(client, "youtube-grant", True, "VLESS YT") is True
    data = await client.get_user("youtube-grant")
    assert data["inbounds"]["vless"] == [*BASE_VLESS_INBOUNDS, "VLESS YT"]


@pytest.mark.asyncio
async def test_mock_created_user_has_youtube_inbound() -> None:
    client = MarzbanClient(Settings(marzban_mock=True))
    await client.create_user(
        username="youtube-default",
        expire_ts=2_000_000_000,
        data_limit_bytes=None,
    )

    assert has_youtube(await client.get_user("youtube-default"), "VLESS YT")


@pytest.mark.asyncio
async def test_set_youtube_access_revoke_keeps_base_inbounds() -> None:
    client = MarzbanClient(Settings(marzban_mock=True))
    await client.create_user(
        username="youtube-revoke",
        expire_ts=2_000_000_000,
        data_limit_bytes=None,
    )
    await set_youtube_access(client, "youtube-revoke", True, "VLESS YT")

    assert await set_youtube_access(client, "youtube-revoke", False, "VLESS YT") is False
    data = await client.get_user("youtube-revoke")
    assert data["inbounds"]["vless"] == BASE_VLESS_INBOUNDS


def test_has_youtube_true_and_false() -> None:
    assert has_youtube({"inbounds": {"vless": ["VLESS YT"]}}, "VLESS YT")
    assert not has_youtube({"inbounds": {"vless": BASE_VLESS_INBOUNDS}}, "VLESS YT")
    assert not has_youtube(None, "VLESS YT")


@pytest.mark.asyncio
async def test_set_youtube_access_unknown_user_raises() -> None:
    client = MarzbanClient(Settings(marzban_mock=True))

    with pytest.raises(ValueError, match="Пользователь не найден в VPN-панели"):
        await set_youtube_access(client, "unknown", True, "VLESS YT")
