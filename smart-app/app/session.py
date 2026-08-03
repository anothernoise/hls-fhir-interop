"""Tiny in-process server-side session store.

The browser cookie carries ONLY an opaque session id (signed by Starlette's
SessionMiddleware). All sensitive material — access/refresh tokens, PKCE verifier,
patient context — lives here, in server memory, so it never reaches the client.

In-memory means single-process and non-persistent: perfect for a teaching/lab app,
not for a horizontally scaled deployment (there you'd use Redis or a database).
"""

from __future__ import annotations

import secrets
from typing import Any

_STORE: dict[str, dict[str, Any]] = {}


def new_session() -> str:
    sid = secrets.token_urlsafe(24)
    _STORE[sid] = {}
    return sid


def get(sid: str | None) -> dict[str, Any] | None:
    if not sid:
        return None
    return _STORE.get(sid)


def drop(sid: str | None) -> None:
    if sid:
        _STORE.pop(sid, None)
