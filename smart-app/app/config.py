"""Environment-driven settings.

Defaults target the public SMART App Launcher (https://launch.smarthealthit.org),
so the app runs end-to-end against synthetic patients with no registration and no
cloud account. Override via environment variables (see ``.env.example``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # Where this app is reachable. The redirect URI is BASE_URL + REDIRECT_PATH and
    # must be registered with the authorization server EXACTLY (trailing slash included).
    base_url: str = os.environ.get("BASE_URL", "http://localhost:8000")
    redirect_path: str = os.environ.get("REDIRECT_PATH", "/callback")

    # OAuth client identity. A public client (PKCE only) works against the launcher with
    # zero registration. Set CLIENT_SECRET to operate as a true confidential client — the
    # token is exchanged with client authentication and never leaves the server either way.
    client_id: str = os.environ.get("CLIENT_ID", "hls_fhir_interop_demo")
    client_secret: str | None = os.environ.get("CLIENT_SECRET") or None

    # iss allow-list: an EHR launch is only honored if its `iss` starts with one of these.
    # An unvalidated iss is a launch-forgery vector (see the book's build chapter).
    trusted_iss: list[str] = field(
        default_factory=lambda: _split(
            os.environ.get("TRUSTED_ISS", "https://launch.smarthealthit.org")
        )
    )

    # FHIR base for the *standalone* (patient-facing) launch, where there is no EHR to
    # supply an iss. The launcher's R4 endpoint enforces the full SMART auth flow.
    standalone_iss: str = os.environ.get(
        "STANDALONE_ISS", "https://launch.smarthealthit.org/v/r4/fhir"
    )

    # Least-privilege v2 (`cruds`) scopes. `launch`/`launch/patient` establish patient
    # context; `offline_access` requests a refresh token.
    base_scopes: str = os.environ.get(
        "SCOPES",
        "openid fhirUser offline_access "
        "patient/Patient.rs patient/Observation.rs patient/Condition.rs",
    )

    # Signs the session-id cookie. The cookie holds ONLY an opaque session id; tokens live
    # in server-side session storage, so PHI/tokens are never in the browser. Override in prod.
    session_secret: str = os.environ.get("SESSION_SECRET", "dev-only-change-me")

    @property
    def redirect_uri(self) -> str:
        return f"{self.base_url}{self.redirect_path}"


settings = Settings()
