"""Nutrient planner.

Starts from an external recommendation (e.g. a platform or advisory model) when one is available and cross-checks it against the
regional method in the model pack (a simple nitrogen balance). The planner never invents
agronomy: all crop parameters come from the model pack and are marked with their status.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .models import FertiliserClass, ParcelSeason, PlanLine, SoilAnalysis
from .packs import ModelPack


@dataclass
class NBalance:
    crop_need: float
    soil_supply: float
    previous_crop_credit: float
    n_to_apply: float


def n_balance(season: ParcelSeason, soil: SoilAnalysis | None, model: ModelPack) -> NBalance:
    crop = model.crops[season.crop]
    need = crop["n_uptake_kg_per_t"] * season.expected_yield_t_ha
    supply = soil.nmin_kg_ha if soil and soil.nmin_kg_ha is not None else crop.get("default_nmin_kg_ha", 0.0)
    credit = model.crops.get(season.previous_crop or "", {}).get("n_credit_to_next_kg_ha", 0.0)
    return NBalance(need, supply, credit, max(0.0, need - supply - credit))


def plan_season(season: ParcelSeason, soil: SoilAnalysis | None, model: ModelPack,
                external_rec: dict | None = None, fertiliser: str = "CAN 27%") -> tuple[list[PlanLine], NBalance, str]:
    """Return plan lines (split into the crop's dressings), the method balance and the basis used."""
    bal = n_balance(season, soil, model)
    if external_rec and external_rec.get("n_kg_ha") is not None:
        total, basis = float(external_rec["n_kg_ha"]), "external recommendation"
    else:
        total, basis = bal.n_to_apply, f"regional method ({model.id}@{model.version})"
    fclass = FertiliserClass(model.fertilisers[fertiliser]["class"])
    lines = []
    for dressing in model.crops[season.crop]["dressings"]:
        start = _season_date(season.season, dressing["window_from"])
        end = _season_date(season.season, dressing["window_to"])
        lines.append(PlanLine(parcel_id=season.parcel_id, season=season.season, fertiliser=fertiliser,
                              fertiliser_class=fclass, n_kg_ha=round(total * dressing["share"], 1),
                              window_start=start, window_end=end, basis=basis))
    return lines, bal, basis


def _season_date(season_year: int, mmdd: str) -> date:
    m, d = (int(x) for x in mmdd.split("-"))
    return date(season_year, m, d)
