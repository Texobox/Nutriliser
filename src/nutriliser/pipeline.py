"""End-to-end pipeline: ingest → consent → plan → check → time → record → map."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .compliance import ComplianceEngine
from .connectors.mock import FileSoilSensorSource, FileRecommendationSource
from .consent import ConsentService
from .ledger import Ledger
from .models import (ApplicationRecord, Outcome, Parcel, ParcelSeason, ShareGrant, ShareScope, SoilAnalysis)
from .packs import load_model_pack, load_rule_pack
from .planner import plan_season
from .som import project_som
from .timing import suitable_days


@dataclass
class Workspace:
    parcels: dict[str, Parcel]
    seasons: list[ParcelSeason]
    soil: list[SoilAnalysis]
    records: list[ApplicationRecord]
    recs: FileRecommendationSource
    iot: FileSoilSensorSource
    engine: ComplianceEngine
    model: object
    ledger: Ledger = field(default_factory=Ledger)
    consent: ConsentService = field(default_factory=ConsentService)

    def soil_for(self, parcel_id: str) -> SoilAnalysis | None:
        hits = [s for s in self.soil if parcel_id in s.parcel_ids]
        return max(hits, key=lambda s: s.sampled_on) if hits else None


def load_workspace(examples: Path, packs: Path) -> Workspace:
    fc = json.loads((examples / "parcels.geojson").read_text())
    parcels = {f["id"]: Parcel(**f["properties"], geometry=f["geometry"]) for f in fc["features"]}
    rule_pack = load_rule_pack(packs / "rules.yaml")
    model = load_model_pack(packs / "model.yaml")
    return Workspace(
        parcels=parcels,
        seasons=[ParcelSeason(**s) for s in json.loads((examples / "seasons.json").read_text())],
        soil=[SoilAnalysis(**s) for s in json.loads((examples / "soil_analyses.json").read_text())],
        records=[ApplicationRecord(**r) for r in json.loads((examples / "records.json").read_text())],
        recs=FileRecommendationSource(examples / "recommendations.json"),
        iot=FileSoilSensorSource(examples / "soil_readings.json"),
        engine=ComplianceEngine(rule_pack, model.crops),
        model=model,
    )


def run(ws: Workspace, owner: str = "farmer:H1") -> dict:
    report: dict = {"rule_pack": ws.engine.pack.label, "rule_pack_sha256": ws.engine.pack.sha256,
                    "model_pack": f"{ws.model.id}@{ws.model.version}", "parcels": {}}
    features = []

    # Consent: the farmer shares plans and records with an advisor for advice, for 90 days.
    now = datetime.now(timezone.utc)
    grant = ws.consent.grant(ShareGrant(id="g1", grantor=owner, recipient="advisor:A1",
                                        scope=ShareScope(resource_types=["plan", "records"]),
                                        purpose="advice", expires_at=now + timedelta(days=90)))

    for season in ws.seasons:
        parcel = ws.parcels[season.parcel_id]
        soil = ws.soil_for(parcel.id)
        lines, bal, basis = plan_season(season, soil, ws.model, ws.recs.recommendation(parcel.id, season.season))
        planned_total = sum(l.n_kg_ha for l in lines)
        checks = ws.engine.check_season_totals(parcel, season, planned_total)
        line_out = []
        for line in lines:
            res = ws.engine.check_plan_line(line, parcel, season)
            days = suitable_days(line, ws.iot.daily_soil(parcel.id), parcel, season, ws.engine, ws.model.timing)
            line_out.append({**line.model_dump(mode="json"),
                             "checks": [r.model_dump(mode="json") for r in res],
                             "suitable_days": [d.isoformat() for d in days[:5]]})
        ws.ledger.append("plan", {"parcel_id": parcel.id, "season": season.season, "lines": line_out})

        recs = [r for r in ws.records if r.parcel_id == parcel.id]
        rec_out = []
        for rec in recs:
            res = ws.engine.check_application(rec.applied_on, rec.fertiliser_class.value, rec.n_kg_ha, parcel, season)
            ws.ledger.append("record", rec.model_dump(mode="json"))
            rec_out.append({**rec.model_dump(mode="json"), "checks": [r.model_dump(mode="json") for r in res]})

        som_base = soil.som_pct if soil and soil.som_pct else 2.0
        som = {
            "straw_removed": project_som(som_base, 10, {}, ws.model.som),
            "straw_incorporated_plus_manure": project_som(
                som_base, 10, {"cereal_straw": 5.0, "cattle_manure": 3.0}, ws.model.som),
        }
        report["parcels"][parcel.id] = {
            "crop": season.crop, "basis": basis,
            "n_balance": bal.__dict__, "planned_n_kg_ha": planned_total,
            "season_checks": [c.model_dump(mode="json") for c in checks],
            "plan": line_out, "records": rec_out, "som_projection_pct": som,
        }
        worst = _worst([c["outcome"] for l in line_out for c in l["checks"]]
                       + [c["outcome"] for r in rec_out for c in r["checks"]]
                       + [c.outcome.value for c in checks])
        features.append({"type": "Feature", "id": parcel.id, "geometry": parcel.geometry,
                         "properties": {"crop": season.crop, "planned_n_kg_ha": planned_total,
                                        "basis": basis, "worst_outcome": worst,
                                        "som_pct_in_10y": som["straw_incorporated_plus_manure"][-1]}})

    cap = ws.engine.check_holding_manure_cap(list(ws.parcels.values()), ws.records, 2027)
    report["holding_checks"] = [c.model_dump(mode="json") for c in cap]

    # Access decisions, all audited
    report["access"] = [
        ws.consent.decide("advisor:A1", owner, "plan", "P-001", "advice").__dict__,
        ws.consent.decide("coop:C1", owner, "records", "P-001", "cooperative_reporting").__dict__,
    ]
    ws.consent.revoke(grant.id, owner)
    report["access"].append(ws.consent.decide("advisor:A1", owner, "plan", "P-001", "advice").__dict__)
    report["audit_log"] = ws.consent.audit
    report["ledger_entries"] = len(ws.ledger.entries)
    report["ledger_intact"] = ws.ledger.verify()
    report["geojson"] = {"type": "FeatureCollection", "features": features}
    return report


_ORDER = {"pass": 0, "warn": 1, "obligation": 2, "block": 3}


def _worst(outcomes: list[str]) -> str:
    return max(outcomes, key=lambda o: _ORDER[o]) if outcomes else Outcome.PASS.value
