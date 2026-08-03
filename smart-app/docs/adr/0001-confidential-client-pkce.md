# ADR 0001 — Server-side app, PKCE, tokens held server-side

- **Status:** accepted
- **Date:** 2026-07-27

## Context

The lab needs a runnable SMART on FHIR reference app that demonstrates the full OAuth2
authorization-code flow end-to-end, matching the hls-sa chapter "Building a SMART on FHIR
app: end-to-end". Two client shapes are common: a browser SPA (public client) and a
server-side web app (confidential-capable). The book stresses least privilege, PKCE, and
never exposing tokens/PHI to the browser.

## Decision

Build a **server-side** app (FastAPI) that:

1. **Uses PKCE always.** PKCE is mandatory for public clients and recommended for all; the
   flow is identical whether or not a client secret is configured.
2. **Supports both public and confidential operation** via one env var (`CLIENT_SECRET`).
   Unset → public client (PKCE only), which runs against the SMART App Launcher with zero
   registration. Set → confidential client (HTTP Basic at the token endpoint). The token
   exchange is server-to-server in both cases.
3. **Holds tokens server-side.** The browser cookie carries only a signed, opaque session
   id; access/refresh tokens and patient context live in a server-side session store, so
   PHI and tokens never reach the client. (In-memory store = single-process; swap for
   Redis to scale horizontally.)
4. **Implements the OAuth2/PKCE steps explicitly** rather than via a heavy OAuth library,
   because seeing discovery → PKCE → authorize → token exchange → refresh is the teaching
   goal.

## Consequences

- Runs with no configuration against `launch.smarthealthit.org` (public client + PKCE).
- Demonstrates the confidential path by setting one env var.
- Tokens/PHI are genuinely off the browser — a stronger security posture than a signed
  cookie that merely *contains* the token.
- The in-memory session store is intentionally not production-grade; that is called out
  as a build-out point, consistent with the lab's "starter, not solution" framing.
