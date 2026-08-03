# smart-app — SMART on FHIR reference app

A minimal, **runnable** server-side SMART on FHIR client for the
[hls-sa bootcamp](https://github.com/anothernoise/hls-sa) — the working companion to the
chapter *"Building a SMART on FHIR app: end-to-end"* (Part 8). It performs the full OAuth2
authorization-code + PKCE flow against the public **SMART App Launcher** sandbox and reads a
synthetic patient's demographics, vital signs, and conditions over FHIR R4.

No cloud account, no EHR, and no registration required to run it.

## What it demonstrates

| Book step | Here |
| --- | --- |
| Register / redirect URI | `REDIRECT_URI` shown on the home page; register it *exactly* |
| Pick client type | public (PKCE only) by default; confidential if `CLIENT_SECRET` is set |
| Handle launch | `/launch` validates `iss` against an allow-list, then discovers endpoints |
| Discovery | `{iss}/.well-known/smart-configuration` — no hard-coded endpoints |
| Auth code + PKCE | `state` + `aud` + `code_challenge` (S256) |
| Call FHIR (scoped) | least-privilege v2 scopes: `patient/Patient.rs`, `patient/Observation.rs`, `patient/Condition.rs` |
| Refresh, don't re-launch | auto-refresh on expiry via `offline_access` |
| Keep tokens off the browser | tokens live in a server-side session; the cookie holds only a signed id |

## Run it

Requires [uv](https://docs.astral.sh/uv/) (or any Python 3.11+ + pip).

```bash
cd smart-app
uv run uvicorn app.main:app --port 8000 --reload
```

Open <http://localhost:8000> and either:

- **Standalone launch** — click *Start standalone launch* and pick a synthetic patient; or
- **EHR launch** — open the [SMART App Launcher](https://launch.smarthealthit.org), set the
  *App's Launch URL* to `http://localhost:8000/launch`, pick a patient, and click *Launch*.

Either way you land on a patient-summary page rendered from live FHIR reads.

### Confidential-client mode

Register a confidential client (in the launcher or your EHR), then:

```bash
CLIENT_ID=your_id CLIENT_SECRET=your_secret uv run uvicorn app.main:app --port 8000
```

The token is exchanged with HTTP Basic auth; nothing else changes.

### Docker

```bash
docker build -t hls-smart-app . && docker run --rm -p 8000:8000 hls-smart-app
```

## Test

```bash
uv run pytest
```

Unit tests cover the PKCE pair, the authorize-URL builder, the `iss` allow-list, token
parsing, and (with `httpx` mocked) discovery / token exchange / refresh — no live calls.

## Layout

```
smart-app/
├── app/
│   ├── main.py        # FastAPI routes (/launch, /standalone, /callback, /patient, /logout)
│   ├── smart.py       # PKCE, discovery, authorize URL, token exchange + refresh
│   ├── fhir.py        # thin FHIR read client + view helpers
│   ├── session.py     # in-memory server-side session store
│   ├── config.py      # env-driven settings (defaults target the SMART App Launcher)
│   └── templates/     # index / patient / error
├── tests/test_smart.py
├── docs/adr/0001-confidential-client-pkce.md
├── Dockerfile
└── pyproject.toml
```

## Synthetic data only

This app talks to the SMART App Launcher / HAPI sandboxes, which serve **synthetic**
patients. Never point it at a real endpoint with real PHI as a demo, and never commit PHI.

## Scope

This is the SMART **app** slice of the `hls-fhir-interop` lab. The HL7v2→FHIR converter,
multi-cloud Terraform, and Bulk `$export` remain documented build-out in the repo root.
