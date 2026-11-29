from datetime import date

from nutriliser.compliance import in_closed_period
from nutriliser.models import ApplicationRecord, Outcome, Parcel


def test_closed_period_wraps_new_year():
    assert in_closed_period(date(2027, 12, 20), "11-15", "03-01")
    assert in_closed_period(date(2027, 2, 28), "11-15", "03-01")
    assert not in_closed_period(date(2027, 3, 1), "11-15", "03-01")
    assert not in_closed_period(date(2027, 11, 14), "11-15", "03-01")


def test_general_closed_period_blocks_slurry(ws):
    p = ws.parcels["P-001"]
    res = ws.engine.check_application(date(2027, 2, 10), "liquid_organic", 80, p)
    assert [r.rule_id for r in res] == ["demo.closed.liquid-organic.general"]
    assert res[0].outcome == Outcome.BLOCK and res[0].legal_source


def test_municipality_exception_overrides_general(ws):
    p = ws.parcels["P-002"]                       # zone A
    season = next(s for s in ws.seasons if s.parcel_id == p.id)   # green cover
    res = ws.engine.check_application(date(2027, 2, 10), "liquid_organic", 80, p, season)
    assert all(r.rule_id != "demo.closed.liquid-organic.general" for r in res)
    res = ws.engine.check_application(date(2027, 1, 5), "liquid_organic", 80, p, season)
    assert any(r.rule_id == "demo.closed.liquid-organic.green-cover-zone-a" for r in res)


def test_altitude_rule_selected_above_800m(ws):
    p = ws.parcels["P-003"]
    res = ws.engine.check_application(date(2027, 11, 5), "liquid_organic", 50, p)
    assert [r.rule_id for r in res] == ["demo.closed.liquid-organic.altitude-800"]


def test_plan_obligation_above_reference(ws):
    p = ws.parcels["P-001"]
    season = next(s for s in ws.seasons if s.parcel_id == p.id)
    assert ws.engine.check_season_totals(p, season, 195)[0].outcome == Outcome.OBLIGATION
    assert ws.engine.check_season_totals(p, season, 150) == []


def test_holding_manure_cap(ws):
    parcels = [Parcel(id="X", holding_id="H", area_ha=1.0)]
    rec = lambda n: ApplicationRecord(parcel_id="X", season=2027, applied_on=date(2027, 4, 1), fertiliser="m",
                                      fertiliser_class="solid_organic", quantity=1, unit="t", n_kg_ha=n,
                                      from_livestock_manure=True)
    assert ws.engine.check_holding_manure_cap(parcels, [rec(175)], 2027)[0].outcome == Outcome.BLOCK
    assert ws.engine.check_holding_manure_cap(parcels, [rec(160)], 2027)[0].outcome == Outcome.WARN
    assert ws.engine.check_holding_manure_cap(parcels, [rec(100)], 2027) == []


def test_every_rule_cites_a_source_and_status(ws):
    for r in ws.engine.pack.rules:
        assert r.source.get("act") and r.status in {"verified", "draft", "placeholder", "example"}


def test_single_dose_warning(ws):
    p = ws.parcels["P-001"]
    res = ws.engine.check_application(date(2027, 4, 10), "mineral_n", 120, p)
    assert [r.rule_id for r in res] == ["demo.single-dose.mineral-n"]
