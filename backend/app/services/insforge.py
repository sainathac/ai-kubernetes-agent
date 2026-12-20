"""Minimal InsForge REST client: token verification + investigation patches.

Every function fails soft: network/auth problems return None/False and log,
never raising into the investigation flow.
"""

import httpx
from loguru import logger

from app.core.config import settings

TIMEOUT = 10.0


def _request(method: str, path: str, *, headers: dict | None = None, json: dict | None = None,
             params: dict | None = None) -> httpx.Response | None:
    url = f"{settings.insforge_url.rstrip('/')}{path}"
    try:
        return httpx.request(method, url, headers=headers, json=json, params=params, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        logger.warning(f"InsForge {method} {path} unreachable: {type(exc).__name__}")
        return None


def verify_token(token: str) -> str | None:
    """Return the user id for a valid access token, else None (fail closed)."""
    response = _request(
        "GET",
        "/api/auth/sessions/current",
        headers={"Authorization": f"Bearer {token}"},
    )
    if response is None or response.status_code != 200:
        return None
    try:
        user = response.json().get("user") or {}
        user_id = user.get("id")
    except ValueError:
        return None
    return user_id if isinstance(user_id, str) else None


def patch_investigation(record_id: str, fields: dict) -> bool:
    """PATCH one investigations row via the service key. Never raises."""
    if not settings.insforge_api_key:
        logger.warning("INSFORGE_API_KEY not set; skipping investigation patch")
        return False
    response = _request(
        "PATCH",
        "/api/database/records/investigations",
        headers={"x-api-key": settings.insforge_api_key},
        params={"id": f"eq.{record_id}"},
        json=fields,
    )
    if response is None or response.status_code not in (200, 204):
        logger.warning(f"Investigation patch failed: status={getattr(response, 'status_code', 'no-response')}")
        return False
    return True
