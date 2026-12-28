from __future__ import annotations

import base64
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx
import structlog

from app.config import Settings, get_settings

log = structlog.get_logger(__name__)

BASE_VLESS_INBOUNDS = ["VLESS TCP REALITY", "VLESS TCP REALITY 443"]


@dataclass
class ProvisionedClient:
    username: str
    uuid: uuid.UUID
    node_id: str
    links: list[str]
    raw: dict[str, Any]


class MarzbanClient:
    """Client for Marzban REST API with mock mode for local development."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._token: str | None = None
        self._mock_store: dict[str, dict[str, Any]] = {}

    async def _login(self) -> str:
        if self._token:
            return self._token
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.settings.marzban_url.rstrip('/')}/api/admin/token",
                data={
                    "username": self.settings.marzban_username,
                    "password": self.settings.marzban_password,
                },
            )
            resp.raise_for_status()
            self._token = resp.json()["access_token"]
            return self._token

    async def create_user(
        self,
        *,
        username: str,
        expire_ts: int,
        data_limit_bytes: int | None,
        note: str = "",
    ) -> ProvisionedClient:
        if self.settings.marzban_mock:
            return self._mock_create(username=username, expire_ts=expire_ts, data_limit_bytes=data_limit_bytes)

        token = await self._login()
        payload: dict[str, Any] = {
            "username": username,
            "proxies": {"vless": {"flow": "xtls-rprx-vision"}},
            "inbounds": {
                "vless": [*BASE_VLESS_INBOUNDS, self.settings.youtube_inbound_tag]
            },
            "expire": expire_ts,
            "data_limit": data_limit_bytes or 0,
            "data_limit_reset_strategy": "no_reset",
            "status": "active",
            "note": note,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.settings.marzban_url.rstrip('/')}/api/user",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            if resp.status_code >= 400:
                log.error("marzban_create_failed", status=resp.status_code, body=resp.text)
                resp.raise_for_status()
            data = resp.json()

        links = data.get("links") or []
        user_uuid = uuid.UUID(data.get("proxies", {}).get("vless", {}).get("id") or str(uuid.uuid4()))
        node_id = self.settings.vpn_nodes[0]["id"] if self.settings.vpn_nodes else "nl-1"
        return ProvisionedClient(username=username, uuid=user_uuid, node_id=node_id, links=links, raw=data)

    async def modify_user(
        self,
        username: str,
        *,
        expire_ts: int | None = None,
        status: str | None = None,
        data_limit_bytes: int | None = None,
        inbounds: dict[str, list[str]] | None = None,
    ) -> None:
        if self.settings.marzban_mock:
            entry = self._mock_store.get(username)
            if not entry:
                return
            if expire_ts is not None:
                entry["expire"] = expire_ts
            if status is not None:
                entry["status"] = status
            if data_limit_bytes is not None:
                entry["data_limit"] = data_limit_bytes
            if inbounds is not None:
                entry["inbounds"] = {key: list(value) for key, value in inbounds.items()}
            return

        token = await self._login()
        payload: dict[str, Any] = {}
        if expire_ts is not None:
            payload["expire"] = expire_ts
        if status is not None:
            payload["status"] = status
        if data_limit_bytes is not None:
            payload["data_limit"] = data_limit_bytes
        if inbounds is not None:
            payload["inbounds"] = inbounds
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.put(
                f"{self.settings.marzban_url.rstrip('/')}/api/user/{username}",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            resp.raise_for_status()

    async def reset_user_usage(self, username: str) -> bool:
        """Reset used-traffic counter in Marzban (POST /api/user/{username}/reset)."""
        if self.settings.marzban_mock:
            entry = self._mock_store.get(username)
            if entry:
                entry["used_traffic"] = 0
            return True

        token = await self._login()
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.settings.marzban_url.rstrip('/')}/api/user/{username}/reset",
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 404:
                return False
            resp.raise_for_status()
            return True

    async def delete_user(self, username: str) -> bool:
        """Remove the user from Marzban entirely (DELETE /api/user/{username})."""
        if self.settings.marzban_mock:
            self._mock_store.pop(username, None)
            return True

        token = await self._login()
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.delete(
                f"{self.settings.marzban_url.rstrip('/')}/api/user/{username}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 404:
                return True
            resp.raise_for_status()
            return True

    async def get_user(self, username: str) -> dict[str, Any] | None:
        if self.settings.marzban_mock:
            entry = self._mock_store.get(username)
            if not entry:
                return None
            vless_inbounds = (entry.get("inbounds") or {}).get("vless")
            return {
                "username": username,
                "status": entry.get("status", "active"),
                "expire": entry.get("expire"),
                "data_limit": entry.get("data_limit", 0),
                "used_traffic": entry.get("used_traffic", 0),
                "online_at": entry.get("online_at"),
                "links": list(entry.get("links", [])),
                "inbounds": {
                    "vless": list(
                        BASE_VLESS_INBOUNDS if vless_inbounds is None else vless_inbounds
                    )
                },
            }

        token = await self._login()
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.settings.marzban_url.rstrip('/')}/api/user/{username}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()

    async def get_user_usage(self, username: str, start: datetime, end: datetime) -> int:
        if self.settings.marzban_mock:
            entry = self._mock_store.get(username)
            return int((entry or {}).get("used_traffic") or 0)

        token = await self._login()

        def format_utc(value: datetime) -> str:
            utc_value = (
                value.replace(tzinfo=timezone.utc)
                if value.tzinfo is None
                else value.astimezone(timezone.utc)
            )
            return utc_value.strftime("%Y-%m-%dT%H:%M:%S")

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.settings.marzban_url.rstrip('/')}/api/user/{quote(username, safe='')}/usage",
                params={"start": format_utc(start), "end": format_utc(end)},
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 404:
                return 0
            resp.raise_for_status()
            usages = resp.json().get("usages") or []
            return sum(int(usage.get("used_traffic") or 0) for usage in usages)

    async def list_lifetime_traffic(self) -> dict[str, int]:
        """username -> суммарный трафик за всё время (lifetime_used_traffic не обнуляется при reset)."""
        if self.settings.marzban_mock:
            return {u: int(e.get("used_traffic", 0)) for u, e in self._mock_store.items()}

        token = await self._login()
        out: dict[str, int] = {}
        offset, limit = 0, 500
        async with httpx.AsyncClient(timeout=60) as client:
            while True:
                resp = await client.get(
                    f"{self.settings.marzban_url.rstrip('/')}/api/users",
                    params={"offset": offset, "limit": limit},
                    headers={"Authorization": f"Bearer {token}"},
                )
                resp.raise_for_status()
                users = resp.json().get("users") or []
                for u in users:
                    used = int(u.get("lifetime_used_traffic") or u.get("used_traffic") or 0)
                    out[u["username"]] = used
                if len(users) < limit:
                    return out
                offset += limit

    async def get_subscription_links(self, username: str) -> list[str]:
        data = await self.get_user(username)
        if not data:
            return []
        return list(data.get("links") or [])

    async def health(self) -> bool:
        if self.settings.marzban_mock:
            return True
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self.settings.marzban_url.rstrip('/')}/api/system")
                return resp.status_code < 500
        except Exception:
            return False

    async def system_info(self) -> dict[str, Any] | None:
        if self.settings.marzban_mock:
            return {"version": "mock", "users_active": 0}
        try:
            token = await self._login()
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.settings.marzban_url.rstrip('/')}/api/system",
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code >= 400:
                    return None
                return resp.json()
        except Exception:
            return None

    def _mock_create(
        self,
        *,
        username: str,
        expire_ts: int,
        data_limit_bytes: int | None,
    ) -> ProvisionedClient:
        user_uuid = uuid.uuid4()
        node = self.settings.vpn_nodes[0] if self.settings.vpn_nodes else {"id": "nl-1", "name": "🇳🇱 Netherlands"}
        # Mock VLESS link — works for Happ import format testing only
        link = (
            f"vless://{user_uuid}@127.0.0.1:443"
            f"?encryption=none&flow=xtls-rprx-vision&security=reality"
            f"&sni=www.cloudflare.com&fp=chrome&pbk=MOCK_PUBLIC_KEY"
            f"&sid=0123456789abcdef&type=tcp#{node['name']}"
        )
        raw = {
            "username": username,
            "status": "active",
            "expire": expire_ts,
            "data_limit": data_limit_bytes or 0,
            "links": [link],
            "used_traffic": 0,
            "inbounds": {
                "vless": [*BASE_VLESS_INBOUNDS, self.settings.youtube_inbound_tag]
            },
        }
        self._mock_store[username] = raw
        log.info("marzban_mock_create", username=username, expire=expire_ts)
        return ProvisionedClient(
            username=username,
            uuid=user_uuid,
            node_id=str(node["id"]),
            links=[link],
            raw=raw,
        )


def has_youtube(marzban_user: dict[str, Any] | None, tag: str) -> bool:
    return tag in (
        ((marzban_user or {}).get("inbounds") or {}).get("vless") or []
    )


async def set_youtube_access(
    client: MarzbanClient,
    username: str,
    enabled: bool,
    tag: str,
) -> bool:
    marzban_user = await client.get_user(username)
    if marzban_user is None:
        raise ValueError("Пользователь не найден в VPN-панели")

    current_inbounds = (marzban_user.get("inbounds") or {}).get("vless")
    vless_inbounds = list(
        BASE_VLESS_INBOUNDS if current_inbounds is None else current_inbounds
    )
    changed = False
    if enabled and tag not in vless_inbounds:
        vless_inbounds.append(tag)
        changed = True
    elif not enabled and tag in vless_inbounds:
        vless_inbounds = [inbound for inbound in vless_inbounds if inbound != tag]
        changed = True

    if changed:
        await client.modify_user(username, inbounds={"vless": vless_inbounds})
    return enabled


def links_to_subscription_body(links: list[str]) -> str:
    payload = "\n".join(links)
    return base64.b64encode(payload.encode("utf-8")).decode("ascii")


def to_unix(dt: datetime) -> int:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())
