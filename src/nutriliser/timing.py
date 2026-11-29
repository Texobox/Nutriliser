"""Application timing from IoT soil readings, inside legally open windows."""
from __future__ import annotations

from datetime import date

from .compliance import ComplianceEngine
from .models import Outcome, Parcel, ParcelSeason, PlanLine


def suitable_days(line: PlanLine, readings: list[dict], parcel: Parcel, season: ParcelSeason,
                  engine: ComplianceEngine, timing: dict) -> list[date]:
    """Days in the plan window where soil conditions suit spreading and no rule blocks it.

    readings: [{"date": "YYYY-MM-DD", "soil_moisture_pct": float, "soil_temp_c": float}, ...]
    timing: model-pack thresholds {min_soil_temp_c, min_soil_moisture_pct, max_soil_moisture_pct}
    """
    out = []
    for r in readings:
        day = date.fromisoformat(r["date"])
        if not (line.window_start <= day <= line.window_end):
            continue
        if r["soil_temp_c"] < timing["min_soil_temp_c"]:
            continue
        if not (timing["min_soil_moisture_pct"] <= r["soil_moisture_pct"] <= timing["max_soil_moisture_pct"]):
            continue
        res = engine.check_application(day, line.fertiliser_class.value, line.n_kg_ha, parcel, season)
        if all(x.outcome in (Outcome.PASS, Outcome.WARN) for x in res):
            out.append(day)
    return out
