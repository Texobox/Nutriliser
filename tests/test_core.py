from datetime import datetime, timedelta, timezone

from nutriliser.consent import ConsentService, to_odrl
from nutriliser.ledger import Ledger
from nutriliser.models import ShareGrant, ShareScope
from nutriliser.pipeline import run
from nutriliser.planner import n_balance, plan_season
from nutriliser.som import project_som


def test_plan_prefers_external_rec_and_splits_dressings(ws):
    s = next(x for x in ws.seasons if x.parcel_id == "P-001")
    lines, bal, basis = plan_season(s, ws.soil_for(s.parcel_id), ws.model, ws.recs.recommendation(s.parcel_id, s.season))
    assert basis == "external recommendation"
    assert abs(sum(l.n_kg_ha for l in lines) - 195) < 0.5


def test_method_balance_without_external_rec(ws):
    s = next(x for x in ws.seasons if x.parcel_id == "P-003")
    bal = n_balance(s, ws.soil_for(s.parcel_id), ws.model)
    assert bal.n_to_apply == 25 * 5.5 - 45


def test_som_inputs_raise_trajectory(ws):
    low = project_som(2.0, 10, {}, ws.model.som)
    high = project_som(2.0, 10, {"cereal_straw": 5, "cattle_manure": 3}, ws.model.som)
    assert low[-1] < low[0] and high[-1] > low[-1]


def test_ledger_detects_tampering():
    lg = Ledger()
    lg.append("record", {"n": 1}); lg.append("record", {"n": 2})
    assert lg.verify()
    lg.entries[0].payload["n"] = 99
    assert not lg.verify()


def test_consent_scope_purpose_expiry_revocation():
    cs = ConsentService()
    now = datetime.now(timezone.utc)
    g = cs.grant(ShareGrant(id="g", grantor="f", recipient="a", purpose="advice", expires_at=now + timedelta(days=1),
                            scope=ShareScope(parcel_ids=["P1"], resource_types=["plan"])))
    assert cs.decide("a", "f", "plan", "P1", "advice").allow
    assert not cs.decide("a", "f", "records", "P1", "advice").allow        # resource not in scope
    assert not cs.decide("a", "f", "plan", "P2", "advice").allow           # parcel not in scope
    assert not cs.decide("a", "f", "plan", "P1", "inspection").allow       # other purpose
    assert not cs.decide("a", "f", "plan", "P1", "advice", at=now + timedelta(days=2)).allow  # expired
    cs.revoke("g", "f")
    assert not cs.decide("a", "f", "plan", "P1", "advice").allow
    assert len([e for e in cs.audit if e["event"] == "access"]) == 6
    assert to_odrl(g)["permission"][0]["constraint"][0]["rightOperand"] == "advice"


def test_pipeline_end_to_end(ws):
    rep = run(ws)
    assert rep["ledger_intact"] and len(rep["geojson"]["features"]) == 3
    worst = {f["id"]: f["properties"]["worst_outcome"] for f in rep["geojson"]["features"]}
    assert worst["P-001"] == "block"
    assert [a["allow"] for a in rep["access"]] == [True, False, False]
