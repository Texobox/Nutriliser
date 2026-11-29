"""Rule packs (law) and model packs (agronomy).

A pack is a versioned YAML file. Its content hash is recorded with every compliance
result so a past check can always be reproduced against the exact rules used.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Rule:
    id: str
    title: str
    type: str
    params: dict[str, Any]
    outcome: str
    applies_to: dict[str, Any] = field(default_factory=dict)
    when: dict[str, Any] = field(default_factory=dict)
    group: str | None = None
    priority: int = 0
    status: str = "draft"
    source: dict[str, Any] = field(default_factory=dict)
    tests: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class RulePack:
    id: str
    jurisdiction: str
    version: str
    valid_from: str
    rules: list[Rule]
    sha256: str

    @property
    def label(self) -> str:
        return f"{self.id}@{self.version}"


@dataclass
class ModelPack:
    id: str
    jurisdiction: str
    version: str
    crops: dict[str, dict[str, Any]]
    fertilisers: dict[str, dict[str, Any]]
    som: dict[str, Any]
    timing: dict[str, Any]
    sha256: str


def _load(path: Path) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    return yaml.safe_load(raw), hashlib.sha256(raw).hexdigest()


def load_rule_pack(path: str | Path) -> RulePack:
    data, digest = _load(Path(path))
    rules = [Rule(**r) for r in data["rules"]]
    ids = [r.id for r in rules]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate rule ids in pack")
    return RulePack(id=data["id"], jurisdiction=data["jurisdiction"], version=str(data["version"]),
                    valid_from=str(data["valid_from"]), rules=rules, sha256=digest)


def load_model_pack(path: str | Path) -> ModelPack:
    data, digest = _load(Path(path))
    return ModelPack(id=data["id"], jurisdiction=data["jurisdiction"], version=str(data["version"]),
                     crops=data["crops"], fertilisers=data["fertilisers"], som=data["som"],
                     timing=data["timing"], sha256=digest)
