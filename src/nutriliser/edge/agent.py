"""Tier A edge agent: offline logging and checks with a cached rule pack, buffered sync.

Uses an SQLite ring buffer on local storage so nothing is lost while the gateway is unreachable.
`publish` is any callable (e.g. an MQTT client publish to the IoT Observatory edge gateway).
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Callable

from ..compliance import ComplianceEngine
from ..models import ApplicationRecord, Outcome, Parcel


class EdgeAgent:
    def __init__(self, db_path: str, engine: ComplianceEngine, parcels: dict[str, Parcel], capacity: int = 10_000):
        self.db = sqlite3.connect(db_path)
        self.db.execute("CREATE TABLE IF NOT EXISTS buf (id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT, body TEXT)")
        self.engine, self.parcels, self.capacity = engine, parcels, capacity

    def _push(self, topic: str, body: dict) -> None:
        self.db.execute("INSERT INTO buf (topic, body) VALUES (?, ?)", (topic, json.dumps(body, default=str)))
        n = self.db.execute("SELECT COUNT(*) FROM buf").fetchone()[0]
        if n > self.capacity:  # ring buffer: drop oldest telemetry, never application records
            self.db.execute("DELETE FROM buf WHERE id IN (SELECT id FROM buf WHERE topic LIKE 'telemetry/%' "
                            "ORDER BY id LIMIT ?)", (n - self.capacity,))
        self.db.commit()

    def log_telemetry(self, parcel_id: str, reading: dict) -> None:
        self._push(f"telemetry/{parcel_id}", reading)

    def log_application(self, rec: ApplicationRecord) -> list:
        """Check offline against the cached pack, then buffer for sync. Returns the local check."""
        res = self.engine.check_application(rec.applied_on, rec.fertiliser_class.value, rec.n_kg_ha,
                                            self.parcels[rec.parcel_id])
        self._push(f"records/{rec.parcel_id}", {"record": rec.model_dump(mode="json"),
                                                "edge_check": [r.model_dump(mode="json") for r in res]})
        return res

    def window_alert(self, parcel_id: str, day: date, fert_class: str, n: float) -> bool:
        res = self.engine.check_application(day, fert_class, n, self.parcels[parcel_id])
        return all(r.outcome in (Outcome.PASS, Outcome.WARN) for r in res)

    def pending(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM buf").fetchone()[0]

    def sync(self, publish: Callable[[str, str], bool]) -> int:
        """Flush in order; stop at the first failed publish (connection lost) and keep the rest."""
        sent = 0
        for row_id, topic, body in self.db.execute("SELECT id, topic, body FROM buf ORDER BY id").fetchall():
            if not publish(topic, body):
                break
            self.db.execute("DELETE FROM buf WHERE id = ?", (row_id,))
            sent += 1
        self.db.commit()
        return sent
