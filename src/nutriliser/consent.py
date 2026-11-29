"""Farmer-controlled sharing of farm-held data and outputs.

Covers only data the farmer holds (own analyses, plans, records, SOM scenarios).
Data from external platforms stays under those platforms' own access control and is not governed here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .models import ShareGrant


@dataclass
class Decision:
    allow: bool
    reason: str
    grant_id: str | None = None


class ConsentService:
    def __init__(self):
        self.grants: dict[str, ShareGrant] = {}
        self.audit: list[dict] = []

    def grant(self, g: ShareGrant) -> ShareGrant:
        self.grants[g.id] = g
        self.audit.append({"at": _now().isoformat(), "event": "grant", "grant": g.id, "by": g.grantor})
        return g

    def revoke(self, grant_id: str, by: str) -> None:
        g = self.grants[grant_id]
        if g.grantor != by:
            raise PermissionError("only the grantor can revoke")
        g.revoked = True
        self.audit.append({"at": _now().isoformat(), "event": "revoke", "grant": grant_id, "by": by})

    def decide(self, requester: str, owner: str, resource_type: str, parcel_id: str, purpose: str,
               at: datetime | None = None) -> Decision:
        at = at or _now()
        if requester == owner:
            d = Decision(True, "owner")
        else:
            d = Decision(False, "no matching grant")
            for g in self.grants.values():
                if g.grantor != owner or g.recipient != requester or g.revoked:
                    continue
                if g.purpose != purpose or at >= g.expires_at:
                    continue
                if resource_type not in g.scope.resource_types:
                    continue
                if g.scope.parcel_ids and parcel_id not in g.scope.parcel_ids:
                    continue
                d = Decision(True, "grant", g.id)
                break
        self.audit.append({"at": at.isoformat(), "event": "access", "requester": requester, "owner": owner,
                           "resource": resource_type, "parcel": parcel_id, "purpose": purpose,
                           "allow": d.allow, "grant": d.grant_id})
        return d


def to_odrl(g: ShareGrant) -> dict:
    """Express a grant as an ODRL policy (JSON-LD) for interoperability with data-space tooling."""
    return {
        "@context": "http://www.w3.org/ns/odrl.jsonld",
        "@type": "Agreement",
        "uid": f"urn:nutriliser:grant:{g.id}",
        "assigner": g.grantor,
        "assignee": g.recipient,
        "permission": [{
            "action": "read",
            "target": [f"urn:nutriliser:{rt}" for rt in g.scope.resource_types],
            "constraint": [
                {"leftOperand": "purpose", "operator": "eq", "rightOperand": g.purpose},
                {"leftOperand": "dateTime", "operator": "lt", "rightOperand": g.expires_at.isoformat()},
            ] + ([{"leftOperand": "spatial", "operator": "isAnyOf", "rightOperand": g.scope.parcel_ids}]
                 if g.scope.parcel_ids else []),
        }],
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)
