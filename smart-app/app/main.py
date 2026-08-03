"""FastAPI SMART on FHIR reference app.

Routes map onto the book's 7-step build:
  /launch      – EHR launch: validate iss, discover, redirect to authorize (steps 1–4)
  /standalone  – standalone (patient-facing) launch
  /callback    – validate state, exchange code+PKCE for tokens (step 4)
  /patient     – call FHIR with the Bearer token, refresh if expired (steps 5–6)
  /logout      – drop the server-side session
  /healthz     – liveness

Tokens and PHI stay in the server-side session store; the browser only ever holds a
signed session id. Every FHIR call is logged (who/what/when) per the HIPAA-audit note.
"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import fhir, session, smart
from .config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
audit = logging.getLogger("smart-app.audit")

app = FastAPI(title="hls-fhir-interop — SMART on FHIR reference app")
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret, session_cookie="sid")

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _error(request: Request, message: str, status: int = 400) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "error.html", {"message": message}, status_code=status
    )


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {"redirect_uri": settings.redirect_uri, "settings": settings},
    )


async def _begin_authorization(
    request: Request, *, iss: str, launch: str | None
) -> RedirectResponse:
    """Shared by EHR and standalone launch: discover, build the PKCE authorize redirect."""
    verifier, challenge = smart.make_pkce_pair()
    state = smart.make_state()

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            cfg = await smart.discover(iss, client=client)
        except httpx.HTTPError as exc:
            return _error(request, f"SMART discovery failed for {iss}: {exc}")

    # Server-side session: create it and stash everything the callback will need.
    sid = session.new_session()
    scope = settings.base_scopes + (" launch" if launch else " launch/patient")
    session.get(sid).update(  # type: ignore[union-attr]
        {
            "state": state,
            "code_verifier": verifier,
            "iss": iss,
            "token_endpoint": cfg.token_endpoint,
        }
    )
    request.session["sid"] = sid

    url = smart.build_authorize_url(
        authorize_endpoint=cfg.authorize_endpoint,
        client_id=settings.client_id,
        redirect_uri=settings.redirect_uri,
        scope=scope,
        state=state,
        aud=iss,
        code_challenge=challenge,
        launch=launch,
    )
    audit.info("authorize redirect iss=%s launch=%s", iss, bool(launch))
    return RedirectResponse(url)


@app.get("/launch")
async def launch(request: Request, iss: str = "", launch: str = ""):
    """EHR launch entry point. The EHR opens this with `iss` + `launch`."""
    if not smart.is_trusted_iss(iss, settings.trusted_iss):
        return _error(
            request,
            f"Untrusted or missing iss: {iss!r}. Add it to TRUSTED_ISS to allow this EHR.",
            status=403,
        )
    return await _begin_authorization(request, iss=iss, launch=launch or None)


@app.get("/standalone")
async def standalone(request: Request):
    """Standalone (patient-facing) launch — no EHR, so use the configured FHIR base."""
    return await _begin_authorization(request, iss=settings.standalone_iss, launch=None)


@app.get("/callback")
async def callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    error_description: str = "",
):
    if error:
        detail = f"{error}: {error_description}" if error_description else error
        return _error(request, f"Authorization server returned an error: {detail}")
    sess = session.get(request.session.get("sid"))
    if not sess:
        return _error(request, "No session — start from the launch page.", status=440)
    if not state or state != sess.get("state"):
        return _error(request, "State mismatch — possible CSRF. Aborting.", status=400)

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            tokens = await smart.exchange_code(
                token_endpoint=sess["token_endpoint"],
                code=code,
                redirect_uri=settings.redirect_uri,
                client_id=settings.client_id,
                code_verifier=sess["code_verifier"],
                client_secret=settings.client_secret,
                client=client,
            )
        except httpx.HTTPError as exc:
            return _error(request, f"Token exchange failed: {exc}")

    # One-time values no longer needed; keep tokens + context server-side only.
    sess.pop("state", None)
    sess.pop("code_verifier", None)
    sess["tokens"] = tokens
    audit.info("token issued patient=%s scope=%s", tokens.patient, tokens.scope)
    return RedirectResponse("/patient")


async def _valid_tokens(sess: dict) -> smart.TokenSet | None:
    tokens: smart.TokenSet | None = sess.get("tokens")
    if tokens is None:
        return None
    if tokens.expired and tokens.refresh_token:
        async with httpx.AsyncClient(timeout=15) as client:
            tokens = await smart.refresh_access_token(
                token_endpoint=sess["token_endpoint"],
                refresh_token=tokens.refresh_token,
                client_id=settings.client_id,
                client_secret=settings.client_secret,
                client=client,
            )
        sess["tokens"] = tokens
        audit.info("token refreshed patient=%s", tokens.patient)
    return tokens


@app.get("/patient", response_class=HTMLResponse)
async def patient(request: Request):
    sess = session.get(request.session.get("sid"))
    if not sess:
        return _error(request, "No session — start from the launch page.", status=440)
    tokens = await _valid_tokens(sess)
    if tokens is None:
        return _error(request, "Not authorized yet — launch the app first.", status=440)
    if not tokens.patient:
        return _error(
            request,
            "No patient in context. This app expects a patient launch "
            "(EHR launch, or standalone with launch/patient).",
        )

    fhir_base = sess["iss"]
    async with httpx.AsyncClient(timeout=20) as client:
        try:
            audit.info("FHIR read Patient/%s", tokens.patient)
            pat = await fhir.get_patient(fhir_base, tokens.patient, tokens.access_token, client=client)
            audit.info("FHIR search Observation patient=%s", tokens.patient)
            obs = await fhir.search(
                fhir_base,
                "Observation",
                {"patient": tokens.patient, "category": "vital-signs", "_count": "20"},
                tokens.access_token,
                client=client,
            )
            audit.info("FHIR search Condition patient=%s", tokens.patient)
            conds = await fhir.search(
                fhir_base,
                "Condition",
                {"patient": tokens.patient, "_count": "20"},
                tokens.access_token,
                client=client,
            )
        except httpx.HTTPError as exc:
            return _error(request, f"FHIR read failed: {exc}")

    return templates.TemplateResponse(
        request,
        "patient.html",
        {
            "patient": fhir.patient_view(pat),
            "observations": [fhir.observation_view(o) for o in obs],
            "conditions": [fhir.condition_view(c) for c in conds],
            "granted_scope": tokens.scope,
            "patient_id": tokens.patient,
        },
    )


@app.get("/logout")
async def logout(request: Request):
    session.drop(request.session.get("sid"))
    request.session.clear()
    return RedirectResponse("/")
