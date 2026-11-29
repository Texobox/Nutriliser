"""Compliance engine: evaluates plan lines and application records against a rule pack.

No country logic lives here. Rule types are generic; jurisdictions configure them in packs.
Within a rule `group`, only the most specific matching rule (highest priority) applies,
so a location exception (e.g. altitude > 800 m) overrides the general closed period.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from .models import (ApplicationRecord, ComplianceResult, Outcome, Parcel, ParcelSeason, PlanLine)
from .packs import Rule, RulePack


def _md(s: str) -> tuple[int, int]:
    m, d = s.split("-")
    return int(m), int(d)


def in_closed_period(day: date, start: str, end: str) -> bool:
    """True if `day` falls in the [start, end) MM-DD period, which may wrap over New Year."""
    d = (day.month, day.day)
    s, e = _md(start), _md(end)
    if s <= e:
        return s <= d < e
    return d >= s or d < e


def _applies(rule: Rule, fert_class: str | None) -> bool:
    classes = rule.applies_to.get("fertiliser_classes")
    return not classes or fert_class in classes


def _when(rule: Rule, parcel: Parcel, season: ParcelSeason | None) -> bool:
    w = rule.when
    if "altitude_m_gt" in w and not (parcel.altitude_m is not None and parcel.altitude_m > w["altitude_m_gt"]):
        return False
    if "municipality_in" in w and parcel.municipality not in w["municipality_in"]:
        return False
    if "green_cover" in w and (season is None or season.green_cover != w["green_cover"]):
        return False
    return True


def _result(rule: Rule, pack: RulePack, outcome: str, msg: str) -> ComplianceResult:
    return ComplianceResult(rule_id=rule.id, outcome=Outcome(outcome), message=msg,
                            legal_source=rule.source.get("act"), legal_url=rule.source.get("url"),
                            pack=pack.id, pack_version=pack.version, rule_status=rule.status)


class ComplianceEngine:
    def __init__(self, pack: RulePack, model_crops: dict | None = None):
        self.pack = pack
        self.model_crops = model_crops or {}

    def _select(self, rtype: str, parcel: Parcel, season: ParcelSeason | None, fert_class: str | None) -> list[Rule]:
        matching = [r for r in self.pack.rules
                    if r.type == rtype and _applies(r, fert_class) and _when(r, parcel, season)]
        best: dict[str, Rule] = {}
        loose: list[Rule] = []
        for r in matching:
            if r.group is None:
                loose.append(r)
            elif r.group not in best or r.priority > best[r.group].priority:
                best[r.group] = r
        return loose + list(best.values())

    # --- single application / plan line -------------------------------------------------
    def check_application(self, day: date, fert_class: str, n_kg_ha: float, parcel: Parcel,
                          season: ParcelSeason | None = None) -> list[ComplianceResult]:
        out: list[ComplianceResult] = []
        for r in self._select("closed_period", parcel, season, fert_class):
            if in_closed_period(day, r.params["from"], r.params["to"]):
                out.append(_result(r, self.pack, r.outcome,
                                   f"{fert_class} not allowed between {r.params['from']} and {r.params['to']} ({r.title})"))
        for r in self._select("buffer", parcel, season, fert_class):
            d = parcel.distance_to_water_m
            if d is not None and d < r.params["min_distance_m"]:
                out.append(_result(r, self.pack, r.outcome,
                                   f"parcel is {d} m from water; minimum is {r.params['min_distance_m']} m"))
        for r in self._select("single_dose_max", parcel, season, fert_class):
            if n_kg_ha > r.params["max_n_kg_ha"]:
                out.append(_result(r, self.pack, r.outcome,
                                   f"single dose {n_kg_ha} kg N/ha exceeds {r.params['max_n_kg_ha']}"))
        if not out:
            out.append(ComplianceResult(rule_id="-", outcome=Outcome.PASS, message="no rule violated",
                                        pack=self.pack.id, pack_version=self.pack.version, rule_status="n/a"))
        return out

    def check_plan_line(self, line: PlanLine, parcel: Parcel, season: ParcelSeason) -> list[ComplianceResult]:
        res = []
        # A window is compliant only if every day in it is outside closed periods.
        d = line.window_start
        while d <= line.window_end:
            hits = [x for x in self.check_application(d, line.fertiliser_class.value, line.n_kg_ha, parcel, season)
                    if x.outcome != Outcome.PASS]
            if hits:
                for h in hits:
                    h.message = f"window {line.window_start}..{line.window_end}: {h.message}"
                res.extend(hits)
                break
            d = date.fromordinal(d.toordinal() + 1)
        return res

    # --- season / holding level ---------------------------------------------------------
    def check_season_totals(self, parcel: Parcel, season: ParcelSeason, planned_n_kg_ha: float) -> list[ComplianceResult]:
        out = []
        for r in self._select("plan_required_above_reference", parcel, season, None):
            limit = self.model_crops.get(season.crop, {}).get("n_reference_limit_kg_ha")
            if limit is not None and planned_n_kg_ha > limit:
                out.append(_result(r, self.pack, r.outcome,
                                   f"planned {planned_n_kg_ha:.0f} kg N/ha exceeds the reference {limit} kg N/ha "
                                   f"for {season.crop}; a fertilisation plan with yield-based N calculation is required"))
        return out

    def check_holding_manure_cap(self, parcels: list[Parcel], records: list[ApplicationRecord],
                                 season: int) -> list[ComplianceResult]:
        out = []
        area = sum(p.area_ha for p in parcels)
        by_parcel = {p.id: p for p in parcels}
        manure_n = defaultdict(float)
        for rec in records:
            if rec.season == season and rec.from_livestock_manure and rec.parcel_id in by_parcel:
                manure_n[rec.parcel_id] += rec.n_kg_ha * by_parcel[rec.parcel_id].area_ha
        avg = sum(manure_n.values()) / area if area else 0.0
        if not parcels:
            return out
        for r in self._select("holding_annual_cap", parcels[0], None, None):
            cap = r.params["max_kg_n_per_ha"]
            if avg > cap:
                out.append(_result(r, self.pack, r.outcome,
                                   f"livestock-manure N averages {avg:.0f} kg/ha over the holding; cap is {cap}"))
            elif avg > cap * r.params.get("warn_ratio", 0.9):
                out.append(_result(r, self.pack, "warn", f"livestock-manure N at {avg:.0f} of {cap} kg/ha"))
        return out
