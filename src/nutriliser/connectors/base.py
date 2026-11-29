from __future__ import annotations

from typing import Protocol


class RecommendationSource(Protocol):
    def recommendation(self, parcel_id: str, season: int) -> dict | None: ...


class SoilSensorSource(Protocol):
    def daily_soil(self, parcel_id: str) -> list[dict]: ...
