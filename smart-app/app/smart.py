"""SMART on FHIR / OAuth2 authorization-code + PKCE mechanics.

The flow is written out explicitly rather than hidden behind an OAuth library — seeing
each step (discovery, PKCE, the authorize redirect, the token exchange, refresh) is the
point of this reference app. It mirrors the 7-step build in the hls-sa chapter
"Building a SMART on FHIR app: end-to-end".

Pure helpers (PKCE, URL building, iss validation, token parsing) are separated from the
network calls (discovery, token exchange, refresh) so the logic is unit-testable without
hitting a live server.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

# --------------------------------------------------------------------------- #
# Pure helpers (no network)                                                    #
# --------------------------------------------------------------------------- #


def _b64url(raw: bytes) -> str:
    """Base64url with padding stripped, per RFC 7636."""
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def make_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) for PKCE with the S256 method.

    A public client cannot safely hold a secret, so it proves possession of a
    freshly generated verifier instead. Even a confidential client should use PKCE.
    """
    verifier = _b64url(secrets.token_bytes(64))  # 43–128 chars, per spec
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def make_state() -> str:
    """Opaque anti-CSRF value; validated on the callback."""
    return secrets.token_urlsafe(24)


def is_trusted_iss(iss: str, allowed_prefixes: list[str]) -> bool:
    """An EHR launch is only honored if its iss matches the allow-list.

    Guards against a forged launch pointing the app at an attacker-controlled server.
    """
    if not iss:
        return False
    return any(iss.startswith(prefix) for prefix in allowed_prefixes)


def build_authorize_url(
    *,
    authorize_endpoint: str,
    client_id: str,
    redirect_uri: str,
    scope: str,
    state: str,
    aud: str,
    code_challenge: str,
    launch: str | None = None,
) -> str:
    """Assemble the authorization-code request URL.

    `aud` (the FHIR base URL) and PKCE `code_challenge` are SMART/OAuth2.1 requirements;
    `launch` is present only for the EHR-launch flow.
    """
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "state": state,
        "aud": aud,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if launch:
        params["launch"] = launch
    return f"{authorize_endpoint}?{urlencode(params)}"


@dataclass
class TokenSet:
    access_token: str
    token_type: str
    scope: str
    expires_at: float  # epoch seconds
    refresh_token: str | None = None
    patient: str | None = None
    id_token: str | None = None

    @property
    def expired(self) -> bool:
        # 30s skew so we refresh just before the server would reject the token.
        return time.time() >= (self.expires_at - 30)


def parse_token_response(data: dict, *, now: float | None = None) -> TokenSet:
    """Turn a raw token-endpoint JSON body into a TokenSet (pure; testable)."""
    now = time.time() if now is None else now
    expires_in = int(data.get("expires_in", 3600))
    return TokenSet(
        access_token=data["access_token"],
        token_type=data.get("token_type", "Bearer"),
        scope=data.get("scope", ""),
        expires_at=now + expires_in,
        refresh_token=data.get("refresh_token"),
        patient=data.get("patient"),
        id_token=data.get("id_token"),
    )


# --------------------------------------------------------------------------- #
# Network calls                                                                #
# --------------------------------------------------------------------------- #


@dataclass
class SmartConfig:
    authorize_endpoint: str
    token_endpoint: str


async def discover(iss: str, *, client: httpx.AsyncClient) -> SmartConfig:
    """Fetch {iss}/.well-known/smart-configuration — never hard-code endpoints.

    They differ per EHR and per environment; discovery is how a portable app finds them.
    """
    url = iss.rstrip("/") + "/.well-known/smart-configuration"
    resp = await client.get(url, headers={"Accept": "application/json"})
    resp.raise_for_status()
    body = resp.json()
    return SmartConfig(
        authorize_endpoint=body["authorization_endpoint"],
        token_endpoint=body["token_endpoint"],
    )


def _client_auth(
    data: dict, client_id: str, client_secret: str | None
) -> tuple[dict, httpx.Auth | None]:
    """Confidential clients authenticate with HTTP Basic; public clients send client_id
    in the body. Either way the exchange happens server-to-server."""
    if client_secret:
        return data, httpx.BasicAuth(client_id, client_secret)
    data = {**data, "client_id": client_id}
    return data, None


async def exchange_code(
    *,
    token_endpoint: str,
    code: str,
    redirect_uri: str,
    client_id: str,
    code_verifier: str,
    client_secret: str | None,
    client: httpx.AsyncClient,
) -> TokenSet:
    """Swap the authorization code (+ PKCE verifier) for tokens + launch context."""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
    }
    data, auth = _client_auth(data, client_id, client_secret)
    resp = await client.post(token_endpoint, data=data, auth=auth)
    resp.raise_for_status()
    return parse_token_response(resp.json())


async def refresh_access_token(
    *,
    token_endpoint: str,
    refresh_token: str,
    client_id: str,
    client_secret: str | None,
    client: httpx.AsyncClient,
) -> TokenSet:
    """Silently obtain a fresh access token — never send the user through launch again."""
    data = {"grant_type": "refresh_token", "refresh_token": refresh_token}
    data, auth = _client_auth(data, client_id, client_secret)
    resp = await client.post(token_endpoint, data=data, auth=auth)
    resp.raise_for_status()
    new = parse_token_response(resp.json())
    # Some servers omit the refresh_token on refresh; keep the existing one.
    if new.refresh_token is None:
        new.refresh_token = refresh_token
    return new
