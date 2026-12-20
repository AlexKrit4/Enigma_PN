"""Telemt Control API client — per-user WEB proxy provisioning.

Runs inside the compose network; the API is whitelist-guarded to docker peers.
All calls are best-effort with short timeouts: proxy sales must not wedge the
checkout path if the proxy daemon is down — failures raise so the caller can
decide (grant keeps going, revoke surfaces the error).
"""

from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(10.0)


def _base(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return (settings.telemt_api_url or "").rstrip("/")


async def _request(method: str, path: str, settings: Settings | None = None, **kwargs):
    base = _base(settings)
    if not base:
        raise RuntimeError("telemt_api_url is not configured")
    async with httpx.AsyncClient(base_url=base, timeout=_TIMEOUT) as client:
        resp = await client.request(method, path, **kwargs)
    if resp.status_code >= 400:
        raise RuntimeError(f"telemt {method} {path}: {resp.status_code} {resp.text[:300]}")
    data = resp.json()
    if isinstance(data, dict) and data.get("ok") is False:
        raise RuntimeError(f"telemt {method} {path}: {data}")
    return data.get("data") if isinstance(data, dict) else data


async def create_user(username: str, *, ends_at: datetime, secret: str | None = None,
                      settings: Settings | None = None) -> str:
    """Create a telemt user with expiry; returns the raw 32-hex secret."""
    body: dict = {"username": username, "expiration_rfc3339": ends_at.isoformat()}
    if secret:
        body["secret"] = secret
    data = await _request("POST", "/v1/users", settings, json=body)
    return str(data.get("secret") or "")


async def rotate_secret(username: str, settings: Settings | None = None) -> str:
    data = await _request("POST", f"/v1/users/{username}/rotate-secret", settings, json={})
    return str(data.get("secret") or "")


async def patch_user(username: str, *, ends_at: datetime | None = None,
                     enabled: bool | None = None, settings: Settings | None = None) -> None:
    body: dict = {}
    if ends_at is not None:
        body["expiration_rfc3339"] = ends_at.isoformat()
    if enabled is not None:
        body["enabled"] = enabled
    if body:
        await _request("PATCH", f"/v1/users/{username}", settings, json=body)


async def get_user(username: str, settings: Settings | None = None) -> dict | None:
    try:
        return await _request("GET", f"/v1/users/{username}", settings)
    except RuntimeError as exc:
        if "404" in str(exc):
            return None
        raise


async def disable_user(username: str, settings: Settings | None = None) -> None:
    await _request("POST", f"/v1/users/{username}/disable", settings)


async def get_config(settings: Settings | None = None) -> tuple[dict, str | None]:
    """Returns (config.data, revision) for optimistic-concurrency patches."""
    base = _base(settings)
    async with httpx.AsyncClient(base_url=base, timeout=_TIMEOUT) as client:
        resp = await client.get("/v1/config")
    resp.raise_for_status()
    payload = resp.json()
    return payload.get("data") or {}, payload.get("revision")


async def sync_profiles(usernames: list[str], settings: Settings | None = None) -> None:
    """Replace web.vhosts[].profiles with exactly `usernames` (all dd-mode).

    The array is wholesale-replaced by the API, so we rebuild it from the
    desired set each time. Retries once on revision conflict.
    """
    for attempt in range(3):
        data, revision = await get_config(settings)
        vhosts = data.get("web", {}).get("vhosts") or []
        if not vhosts:
            raise RuntimeError("telemt config has no web.vhosts")
        wanted = [
            {
                "user": u,
                "secret_mode": "dd",
                "max_sessions": 8,
                "max_streams": 512,
                "max_streams_per_session": 64,
            }
            for u in usernames
        ]
        if not wanted:
            # web.enabled requires a non-empty profiles array — keep a disabled
            # placeholder account instead of turning the vhost off.
            wanted = [{"user": "web-user", "secret_mode": "dd"}]
        for v in vhosts:
            v["profiles"] = wanted
        patch = {"web": {"vhosts": vhosts}}
        headers = {"If-Match": revision} if revision else {}
        base = _base(settings)
        async with httpx.AsyncClient(base_url=base, timeout=_TIMEOUT) as client:
            resp = await client.patch("/v1/config", json=patch, headers=headers)
        if resp.status_code == 409 and attempt < 2:
            continue
        if resp.status_code >= 400:
            raise RuntimeError(f"telemt PATCH /v1/config: {resp.status_code} {resp.text[:300]}")
        return
