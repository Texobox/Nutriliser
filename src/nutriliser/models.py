"""Core data model. The parcel-season is the unit of planning, checking and recording."""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class FertiliserClass(str, Enum):
    MINERAL_N = "mineral_n"
    LIQUID_ORGANIC = "liquid_organic"      # slurry, liquid digestate
    SOLID_ORGANIC = "solid_organic"        # solid manure, compost, high dry-matter digestate


class Outcome(str, Enum):
    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"
    OBLIGATION = "obligation"              # e.g. a formal fertilisation plan is required


class Parcel(BaseModel):
    id: str                                # national parcel id (e.g. the LPIS/IACS parcel id)
    holding_id: str
    area_ha: float
    municipality: Optional[str] = None     # cadastral municipality
    altitude_m: Optional[float] = None
    distance_to_water_m: Optional[float] = None
    soil_type: Optional[str] = None
    geometry: Optional[dict] = None        # GeoJSON geometry


class ParcelSeason(BaseModel):
    parcel_id: str
    season: int
    crop: str                              # crop code used by the model pack
    expected_yield_t_ha: float
    previous_crop: Optional[str] = None
    green_cover: bool = False


class SoilAnalysis(BaseModel):
    parcel_ids: list[str]
    sampled_on: date
    lab: Optional[str] = None
    nmin_kg_ha: Optional[float] = None     # mineral N in the root zone
    p2o5_mg_100g: Optional[float] = None
    k2o_mg_100g: Optional[float] = None
    som_pct: Optional[float] = None
    ph: Optional[float] = None


class PlanLine(BaseModel):
    parcel_id: str
    season: int
    fertiliser: str
    fertiliser_class: FertiliserClass
    n_kg_ha: float
    window_start: date
    window_end: date
    basis: str                             # e.g. "external recommendation", "regional method"
    plan_version: int = 1


class ApplicationRecord(BaseModel):
    parcel_id: str
    season: int
    applied_on: date
    fertiliser: str
    fertiliser_class: FertiliserClass
    quantity: float
    unit: str                              # "kg", "m3", "t"
    n_kg_ha: float                         # total N applied per ha
    from_livestock_manure: bool = False
    source: str = "manual"                 # "manual" | "spreader-import"


class ComplianceResult(BaseModel):
    rule_id: str
    outcome: Outcome
    message: str
    legal_source: Optional[str] = None
    legal_url: Optional[str] = None
    pack: str
    pack_version: str
    rule_status: str = "draft"             # "draft" rules are not yet verified by a domain authority


class ShareScope(BaseModel):
    parcel_ids: list[str] = Field(default_factory=list)   # empty = all parcels of the grantor
    resource_types: list[str]                              # "plan", "records", "soil_analysis", "som"


class ShareGrant(BaseModel):
    id: str
    grantor: str
    recipient: str
    scope: ShareScope
    purpose: str                           # "advice", "inspection", "scheme", "cooperative_reporting"
    expires_at: datetime
    revoked: bool = False
