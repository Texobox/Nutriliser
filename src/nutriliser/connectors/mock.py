"""File-backed sources for lab validation and demos (JSON recommendations and daily soil readings)."""
from __future__ import annotations

import json
from pathlib import Path


class FileRecommendationSource:
    def __init__(self, path: str | Path):
        self._data = {(r["parcel_id"], r["season"]): r for r in json.loads(Path(path).read_text())}

    def recommendation(self, parcel_id: str, season: int) -> dict | None:
        return self._data.get((parcel_id, season))


class FileSoilSensorSource:
    def __init__(self, path: str | Path):
        self._data = json.loads(Path(path).read_text())

    def daily_soil(self, parcel_id: str) -> list[dict]:
        return self._data.get(parcel_id, [])
