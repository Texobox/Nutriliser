# Nutriliser

Open-source, jurisdiction-configurable nutrient management: plan, time, check and record
fertiliser applications per parcel, project soil organic matter, and share plans and records
on the farmer's terms.

> **Status: lab prototype (0.1.0).** Runs end to end on synthetic data with a fictional
> demo jurisdiction. The demo packs are illustrative and are **not** real legislation or
> agronomic advice.

## Idea

Nutrient rules are local: caps, closed periods with location exceptions, buffers to water,
plan and record obligations. Farmers and advisors handle them on paper, and the data that
could improve decisions (EO, soil sensors, lab analyses, machinery data) rarely reaches the
decision. Nutriliser closes the loop:

```
ingest → consent → plan → check → time → record → map
```

A **country-neutral core** is configured by two kinds of versioned packs:

- **Rule packs (law):** every rule has a generic type, conditions, an outcome
  (pass / warn / block / obligation), a legal source and a review status.
- **Model packs (agronomy):** fertilisation method, crop parameters, soil organic matter
  model and timing thresholds.

A new jurisdiction needs a pack, not code. Data platforms plug in through small connector
adapters. The consent layer governs only farm-held data and outputs; data from external
platforms stays under those platforms' own access control.

## Components

| Module | What it does |
| --- | --- |
| `packs.py` | Loads rule and model packs; records their SHA-256 with every result |
| `compliance.py` | Generic rule types; the most specific matching rule in a group wins |
| `planner.py` | Uses an external recommendation when present, else the pack's N-balance method; splits into dressings |
| `timing.py` | Suitable days from soil moisture and temperature inside legally open windows |
| `som.py` | Hénin–Dupuis soil organic matter projection under rotation and manure scenarios |
| `ledger.py` | Append-only, hash-chained records ledger |
| `consent.py` | Scoped, time-limited, revocable share grants; audit log; ODRL export |
| `edge/agent.py` | Field agent: offline checks with a cached pack, SQLite ring buffer, ordered sync |
| `connectors/` | Source Protocols, file sources for demos, STAC and Open Data Cube adapters |
| `api.py` | REST API (OpenAPI at `/docs`) |

## Quick start

```bash
pip install -e ".[dev]"
python -m nutriliser.demo --out out/      # writes out/plan.geojson and out/report.json
pytest -q
uvicorn nutriliser.api:app --reload       # http://127.0.0.1:8000/docs
```

## Extending

- **Add a jurisdiction:** author `rules.yaml` and `model.yaml` (see
  [docs/pack-format.md](docs/pack-format.md)), add test cases, have the rules reviewed,
  and set `status: verified`.
- **Connect a data platform:** implement `RecommendationSource` and `SoilSensorSource`
  from `connectors/base.py` (and use the STAC / Open Data Cube adapters for EO data) in a
  separate connector package.

## Licence

Apache License 2.0.
