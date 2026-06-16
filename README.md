# hls-fhir-interop

> Companion lab for the [**Health & Life Science Solution Architect**](https://github.com/anothernoise/hls-sa)
> handbook — **Part 2: Healthcare data & interoperability**.

A reference architecture for **ingesting clinical data and exposing it over FHIR R4**, with
a small **SMART on FHIR** app on top. The goal is to teach the interoperability patterns an
HLS Solution Architect must know, with deployable examples on each major cloud's managed
FHIR service.

## What you build

```mermaid
flowchart LR
  HL7["HL7v2 / CSV<br/>source feeds"] --> Conv["Converter<br/>(HL7v2 → FHIR)"]
  Conv --> Store["Managed FHIR store"]
  Store --> API["FHIR REST API<br/>(R4)"]
  API --> SMART["SMART on FHIR<br/>web app"]
  Store --> Export["Bulk export<br/>($export) → analytics"]
```

- **Ingestion** — take an HL7v2 ADT feed (and a flat-file fallback) and convert messages to
  FHIR resources (`Patient`, `Encounter`, `Observation`).
- **Storage** — load into a managed FHIR store.
- **Access** — query via the FHIR REST API; launch a minimal SMART on FHIR app that reads a
  patient's data with an OAuth2 scope.
- **Export** — use FHIR Bulk Data `$export` to feed downstream analytics (links to
  [`hls-lakehouse-rwd`](https://github.com/anothernoise/hls-lakehouse-rwd)).

## Cloud variants

The same architecture, three managed FHIR services. Pick one to deploy:

| Cloud | Managed FHIR service | Folder |
| --- | --- | --- |
| AWS | HealthLake | `deploy/aws/` |
| GCP | Cloud Healthcare API (FHIR store) | `deploy/gcp/` |
| Azure | Azure Health Data Services | `deploy/azure/` |

## Repo layout

```
.
├── docs/architecture.md      # design write-up + trade-offs
├── ingestion/                # HL7v2 → FHIR converter (Python)
├── smart-app/                # minimal SMART on FHIR client
├── deploy/{aws,gcp,azure}/   # IaC per cloud (Terraform)
└── samples/                  # sample HL7v2 messages + synthetic patients
```

> **Status:** scaffold. Architecture and lab instructions are documented; IaC and
> converter code are stubbed for build-out. See `docs/architecture.md`.

## Getting started

```bash
# explore a public FHIR sandbox first (no cloud account needed)
curl -s 'https://hapi.fhir.org/baseR4/Patient?_count=1' | jq '.entry[0].resource.resourceType'
```

Then follow the cloud-specific guide under `deploy/<cloud>/README.md` (to be added).

## Synthetic data only

All samples are **synthetic** (e.g. Synthea-generated). **Never** commit real PHI to this or
any public repo — this is the first rule of the handbook's Part 3 (compliance).

## License

Code is MIT-licensed (see [LICENSE](LICENSE)). The companion handbook text is CC-BY-4.0.
