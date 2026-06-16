# Architecture: FHIR interoperability platform

## Problem

A provider organization receives clinical events as **HL7v2** messages from an EHR and needs
to (a) expose them to modern apps over **FHIR R4** and (b) feed a downstream analytics
platform — without exposing PHI inappropriately.

## Forces / NFRs

- **Compliance:** all PHI encrypted at rest and in transit; access audited; HIPAA-aligned.
- **Interoperability:** consumers expect standard FHIR R4, not a bespoke API.
- **Operability:** a small team; prefer managed services over self-hosted FHIR servers.
- **Cost:** managed FHIR stores bill per-request and per-GB — model it before committing.

## Decision

Use the **cloud-managed FHIR store** as the system of record for the API surface, with a
thin stateless **converter** in front for HL7v2→FHIR mapping. Avoid self-hosting HAPI FHIR
in production (operability cost) but use it locally for development.

```mermaid
flowchart TB
  subgraph Ingest
    Feed["HL7v2 ADT feed"] --> Q["Queue / channel"]
    Q --> Conv["Converter (stateless)"]
  end
  Conv --> FHIR["Managed FHIR store"]
  subgraph Access
    FHIR --> REST["FHIR REST API"]
    REST --> App["SMART on FHIR app"]
  end
  FHIR --> Bulk["$export"] --> Lake["Analytics lakehouse"]
  Audit["Audit log"] -.-> FHIR
```

## Trade-offs recorded

- **Managed FHIR vs self-hosted HAPI:** chose managed for operability and built-in audit,
  accepting per-request cost and some vendor lock-in. Mitigated by keeping the converter
  cloud-agnostic and relying only on standard FHIR R4 semantics.
- **Convert-on-ingest vs store-raw-and-convert-on-read:** chose convert-on-ingest for a
  simpler read path and a clean FHIR API; accept that mapping changes require reprocessing.

## What to extend

- Add `$validate` against an implementation guide (e.g. US Core) in the converter.
- Add a Bulk Data client that lands NDJSON in the lakehouse repo.
- Add consent enforcement (Part 3) before the SMART app reaches GA.
