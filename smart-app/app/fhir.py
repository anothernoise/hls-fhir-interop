"""A thin FHIR R4 read client and small helpers to shape resources for the UI.

Only the reads the granted scopes permit: Patient, Observation (vital signs),
Condition. Every call carries the Bearer token; nothing here writes.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx


def _auth_headers(access_token: str) -> dict:
    return {"Authorization": f"Bearer {access_token}", "Accept": "application/fhir+json"}


async def get_patient(
    fhir_base: str, patient_id: str, access_token: str, *, client: httpx.AsyncClient
) -> dict:
    resp = await client.get(
        f"{fhir_base.rstrip('/')}/Patient/{patient_id}", headers=_auth_headers(access_token)
    )
    resp.raise_for_status()
    return resp.json()


async def search(
    fhir_base: str,
    resource: str,
    params: dict,
    access_token: str,
    *,
    client: httpx.AsyncClient,
) -> list[dict]:
    resp = await client.get(
        f"{fhir_base.rstrip('/')}/{resource}", params=params, headers=_auth_headers(access_token)
    )
    resp.raise_for_status()
    bundle = resp.json()
    return [entry["resource"] for entry in bundle.get("entry", []) if "resource" in entry]


# --------------------------------------------------------------------------- #
# View helpers — turn FHIR resources into flat dicts for the template.         #
# Kept pure so they are trivially testable.                                    #
# --------------------------------------------------------------------------- #


@dataclass
class PatientView:
    name: str
    gender: str
    birth_date: str
    mrn: str


def patient_view(patient: dict) -> PatientView:
    name = "(unknown)"
    names = patient.get("name") or []
    if names:
        n = names[0]
        given = " ".join(n.get("given", []))
        name = f"{given} {n.get('family', '')}".strip() or n.get("text", "(unknown)")
    mrn = ""
    for ident in patient.get("identifier", []) or []:
        type_codings = (ident.get("type") or {}).get("coding") or []
        if any(c.get("code") == "MR" for c in type_codings):
            mrn = ident.get("value", "")
            break
    if not mrn and patient.get("identifier"):
        mrn = patient["identifier"][0].get("value", "")
    return PatientView(
        name=name,
        gender=patient.get("gender", ""),
        birth_date=patient.get("birthDate", ""),
        mrn=mrn,
    )


def _coding_display(concept: dict) -> str:
    if not concept:
        return ""
    if concept.get("text"):
        return concept["text"]
    for coding in concept.get("coding", []) or []:
        if coding.get("display"):
            return coding["display"]
    return ""


def _quantity_str(q: dict) -> str:
    return f"{q.get('value', '')} {q.get('unit', '')}".strip()


def observation_view(obs: dict) -> dict:
    value = ""
    if "valueQuantity" in obs:
        value = _quantity_str(obs["valueQuantity"])
    elif "valueString" in obs:
        value = obs["valueString"]
    elif "valueCodeableConcept" in obs:
        value = _coding_display(obs["valueCodeableConcept"])
    elif "component" in obs:
        # Multi-component obs (e.g. blood pressure = systolic / diastolic).
        parts = [
            _quantity_str(c["valueQuantity"]) for c in obs["component"] if "valueQuantity" in c
        ]
        value = " / ".join(parts)
    return {
        "label": _coding_display(obs.get("code", {})),
        "value": value,
        "date": obs.get("effectiveDateTime", obs.get("issued", "")),
    }


def condition_view(cond: dict) -> dict:
    return {
        "label": _coding_display(cond.get("code", {})),
        "clinical_status": _coding_display(cond.get("clinicalStatus", {})),
        "onset": cond.get("onsetDateTime", ""),
    }
