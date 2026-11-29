"""REST API (OpenAPI at /docs). In-memory state for the lab prototype.

    uvicorn nutriliser.api:app --reload
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from .consent import to_odrl
from .models import ApplicationRecord, ShareGrant
from .pipeline import load_workspace
from .planner import plan_season
from .som import project_som

ROOT = Path(__file__).resolve().parents[2]


def create_app(examples: Path = ROOT / "examples", packs: Path = ROOT / "examples" / "packs" / "demo") -> FastAPI:
    ws = load_workspace(examples, packs)
    owners = {pid: f"farmer:{p.holding_id}" for pid, p in ws.parcels.items()}
    app = FastAPI(title="Nutriliser", version="0.1.0",
                  description="Fertilisation planning, compliance checking, records and soil-health decision support.")

    def parcel(pid: str):
        if pid not in ws.parcels:
            raise HTTPException(404, "unknown parcel")
        return ws.parcels[pid]

    def authorise(requester: str, resource: str, pid: str, purpose: str):
        d = ws.consent.decide(requester, owners[pid], resource, pid, purpose)
        if not d.allow:
            raise HTTPException(403, d.reason)

    @app.get("/packs")
    def packs_info():
        return {"rule_pack": ws.engine.pack.label, "sha256": ws.engine.pack.sha256,
                "rules": [{"id": r.id, "title": r.title, "status": r.status, "source": r.source}
                          for r in ws.engine.pack.rules],
                "model_pack": f"{ws.model.id}@{ws.model.version}"}

    class CheckIn(BaseModel):
        parcel_id: str
        day: date
        fertiliser_class: str
        n_kg_ha: float

    @app.post("/check")
    def check(c: CheckIn):
        season = next((s for s in ws.seasons if s.parcel_id == c.parcel_id), None)
        return ws.engine.check_application(c.day, c.fertiliser_class, c.n_kg_ha, parcel(c.parcel_id), season)

    @app.get("/parcels/{pid}/plan")
    def plan(pid: str, x_requester: str = Header(...), purpose: str = "advice"):
        authorise(x_requester, "plan", pid, purpose)
        season = next(s for s in ws.seasons if s.parcel_id == pid)
        lines, bal, basis = plan_season(season, ws.soil_for(pid), ws.model, ws.recs.recommendation(pid, season.season))
        return {"basis": basis, "n_balance": bal.__dict__,
                "season_checks": ws.engine.check_season_totals(parcel(pid), season, sum(l.n_kg_ha for l in lines)),
                "lines": [{"line": l, "checks": ws.engine.check_plan_line(l, parcel(pid), season)} for l in lines]}

    @app.post("/records")
    def add_record(rec: ApplicationRecord, x_requester: str = Header(...)):
        if x_requester != owners[rec.parcel_id]:
            raise HTTPException(403, "only the farmer records applications")
        season = next((s for s in ws.seasons if s.parcel_id == rec.parcel_id), None)
        res = ws.engine.check_application(rec.applied_on, rec.fertiliser_class.value, rec.n_kg_ha,
                                          parcel(rec.parcel_id), season)
        e = ws.ledger.append("record", rec.model_dump(mode="json"))
        ws.records.append(rec)
        return {"ledger_seq": e.seq, "hash": e.hash, "checks": res}

    @app.get("/parcels/{pid}/records")
    def records(pid: str, x_requester: str = Header(...), purpose: str = "advice"):
        authorise(x_requester, "records", pid, purpose)
        return [r for r in ws.ledger.of_kind("record") if r["parcel_id"] == pid]

    @app.get("/ledger/verify")
    def verify():
        return {"entries": len(ws.ledger.entries), "intact": ws.ledger.verify()}

    @app.post("/shares")
    def share(g: ShareGrant, x_requester: str = Header(...)):
        if g.grantor != x_requester:
            raise HTTPException(403, "grants are issued by the data owner")
        ws.consent.grant(g)
        return {"grant": g, "odrl": to_odrl(g)}

    @app.delete("/shares/{gid}")
    def revoke(gid: str, x_requester: str = Header(...)):
        try:
            ws.consent.revoke(gid, x_requester)
        except (KeyError, PermissionError) as e:
            raise HTTPException(403, str(e))
        return {"revoked": gid}

    @app.get("/audit")
    def audit(x_requester: str = Header(...)):
        return [a for a in ws.consent.audit if a.get("owner", a.get("by")) == x_requester]

    class SomIn(BaseModel):
        som_pct_now: float
        years: int = 10
        inputs_t_dm_ha: dict[str, float] = {}

    @app.post("/som/project")
    def som(s: SomIn):
        return {"som_pct": project_som(s.som_pct_now, s.years, s.inputs_t_dm_ha, ws.model.som)}

    return app


app = create_app()
