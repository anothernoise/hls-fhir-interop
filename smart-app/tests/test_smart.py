"""Unit tests for the pure SMART/OAuth helpers and the network calls (httpx mocked).

No live network: discovery/token calls use httpx.MockTransport, so `uv run pytest`
is fast and offline.
"""

from __future__ import annotations

import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import smart


def test_pkce_pair_is_valid_s256():
    verifier, challenge = smart.make_pkce_pair()
    # Verifier length is within the RFC 7636 range (43–128 chars).
    assert 43 <= len(verifier) <= 128
    # Challenge is the unpadded base64url SHA-256 of the verifier.
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    assert challenge == expected
    assert "=" not in challenge


def test_pkce_pairs_are_unique():
    assert smart.make_pkce_pair()[0] != smart.make_pkce_pair()[0]


def test_is_trusted_iss():
    allowed = ["https://launch.smarthealthit.org"]
    assert smart.is_trusted_iss("https://launch.smarthealthit.org/v/r4/fhir", allowed)
    assert not smart.is_trusted_iss("https://evil.example.com/fhir", allowed)
    assert not smart.is_trusted_iss("", allowed)


def test_build_authorize_url_has_required_params():
    url = smart.build_authorize_url(
        authorize_endpoint="https://auth.example/authorize",
        client_id="cid",
        redirect_uri="http://localhost:8000/callback",
        scope="openid patient/Patient.rs launch",
        state="xyz",
        aud="https://fhir.example",
        code_challenge="chal",
        launch="abc123",
    )
    q = parse_qs(urlparse(url).query)
    assert q["response_type"] == ["code"]
    assert q["client_id"] == ["cid"]
    assert q["redirect_uri"] == ["http://localhost:8000/callback"]
    assert q["aud"] == ["https://fhir.example"]
    assert q["code_challenge"] == ["chal"]
    assert q["code_challenge_method"] == ["S256"]
    assert q["state"] == ["xyz"]
    assert q["launch"] == ["abc123"]


def test_build_authorize_url_omits_launch_when_absent():
    url = smart.build_authorize_url(
        authorize_endpoint="https://auth.example/authorize",
        client_id="cid",
        redirect_uri="http://localhost:8000/callback",
        scope="openid",
        state="xyz",
        aud="https://fhir.example",
        code_challenge="chal",
    )
    assert "launch=" not in url


def test_parse_token_response_computes_expiry():
    tokens = smart.parse_token_response(
        {
            "access_token": "AT",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": "patient/Patient.rs",
            "refresh_token": "RT",
            "patient": "123",
        },
        now=1000.0,
    )
    assert tokens.access_token == "AT"
    assert tokens.patient == "123"
    assert tokens.refresh_token == "RT"
    assert tokens.expires_at == 1000.0 + 3600
    # expired uses wall-clock now(), which is far past now=1000 → True.
    assert tokens.expired is True


async def test_discover_reads_well_known():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/.well-known/smart-configuration")
        return httpx.Response(
            200,
            json={
                "authorization_endpoint": "https://auth.example/authorize",
                "token_endpoint": "https://auth.example/token",
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        cfg = await smart.discover("https://fhir.example/", client=client)
    assert cfg.authorize_endpoint == "https://auth.example/authorize"
    assert cfg.token_endpoint == "https://auth.example/token"


async def test_exchange_code_public_client_posts_verifier():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = parse_qs(request.content.decode())
        captured.update(body)
        return httpx.Response(
            200,
            json={"access_token": "AT", "token_type": "Bearer", "expires_in": 300, "patient": "p1"},
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        tokens = await smart.exchange_code(
            token_endpoint="https://auth.example/token",
            code="the-code",
            redirect_uri="http://localhost:8000/callback",
            client_id="cid",
            code_verifier="the-verifier",
            client_secret=None,
            client=client,
        )
    assert tokens.access_token == "AT"
    assert captured["code_verifier"] == ["the-verifier"]
    # Public client sends client_id in the body (no Basic auth).
    assert captured["client_id"] == ["cid"]


async def test_refresh_keeps_existing_refresh_token_when_omitted():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"access_token": "AT2", "token_type": "Bearer", "expires_in": 300}
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        tokens = await smart.refresh_access_token(
            token_endpoint="https://auth.example/token",
            refresh_token="RT-original",
            client_id="cid",
            client_secret=None,
            client=client,
        )
    assert tokens.access_token == "AT2"
    assert tokens.refresh_token == "RT-original"
