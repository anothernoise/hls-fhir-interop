"""Unit tests for the pure FHIR view helpers."""

from __future__ import annotations

from app import fhir


def test_patient_view_extracts_name_and_mrn():
    patient = {
        "name": [{"given": ["Geoffrey"], "family": "Abbott"}],
        "gender": "male",
        "birthDate": "1992-07-03",
        "identifier": [
            {"type": {"coding": [{"code": "MR"}]}, "value": "MRN-123"},
            {"value": "other"},
        ],
    }
    view = fhir.patient_view(patient)
    assert view.name == "Geoffrey Abbott"
    assert view.gender == "male"
    assert view.birth_date == "1992-07-03"
    assert view.mrn == "MRN-123"


def test_observation_view_value_quantity():
    obs = {
        "code": {"text": "Body Weight"},
        "valueQuantity": {"value": 68.3, "unit": "kg"},
        "effectiveDateTime": "2015-06-05",
    }
    v = fhir.observation_view(obs)
    assert v["label"] == "Body Weight"
    assert v["value"] == "68.3 kg"
    assert v["date"] == "2015-06-05"


def test_observation_view_blood_pressure_components():
    obs = {
        "code": {"coding": [{"display": "Blood Pressure"}]},
        "component": [
            {"valueQuantity": {"value": 120, "unit": "mmHg"}},
            {"valueQuantity": {"value": 80, "unit": "mmHg"}},
        ],
    }
    v = fhir.observation_view(obs)
    assert v["label"] == "Blood Pressure"
    assert v["value"] == "120 mmHg / 80 mmHg"


def test_condition_view():
    cond = {
        "code": {"text": "Hypertension"},
        "clinicalStatus": {"coding": [{"display": "active"}]},
        "onsetDateTime": "2011-05-27",
    }
    v = fhir.condition_view(cond)
    assert v["label"] == "Hypertension"
    assert v["clinical_status"] == "active"
    assert v["onset"] == "2011-05-27"
