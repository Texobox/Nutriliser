"""Append-only, hash-chained ledger for plan versions and application records."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


@dataclass
class Entry:
    seq: int
    kind: str
    payload: dict
    prev_hash: str
    hash: str


class Ledger:
    GENESIS = "0" * 64

    def __init__(self):
        self.entries: list[Entry] = []

    @staticmethod
    def _digest(seq: int, kind: str, payload: dict, prev: str) -> str:
        body = json.dumps({"seq": seq, "kind": kind, "payload": payload, "prev": prev},
                          sort_keys=True, default=str).encode()
        return hashlib.sha256(body).hexdigest()

    def append(self, kind: str, payload: dict) -> Entry:
        prev = self.entries[-1].hash if self.entries else self.GENESIS
        seq = len(self.entries)
        e = Entry(seq, kind, payload, prev, self._digest(seq, kind, payload, prev))
        self.entries.append(e)
        return e

    def verify(self) -> bool:
        prev = self.GENESIS
        for e in self.entries:
            if e.prev_hash != prev or e.hash != self._digest(e.seq, e.kind, e.payload, prev):
                return False
            prev = e.hash
        return True

    def of_kind(self, kind: str) -> list[dict]:
        return [e.payload for e in self.entries if e.kind == kind]
