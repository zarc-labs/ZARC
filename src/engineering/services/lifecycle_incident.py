# SPDX-License-Identifier: Apache-2.0
"""Bounded lifecycle-incident reference (ZARC-SEC-001.1).

Models a benign simulated security-profile lifecycle incident: affected artifact
identification, accountable owner assignment, authorization and support-record
updates over the declared lifecycle. The reference is synthetic and holds no
real incident data; it grants no authority and asserts no real response.
Residual-risk decisions, coordinated disclosure and independent review remain
external obligations.
"""
from engineering.services.composition import is_valid_identifier


class IncidentRejection(ValueError):
    """Refusal tied to the declared lifecycle-incident constraint, not authority."""


MAX_INCIDENTS = 128
MAX_AFFECTED = 32


def _bounded(value):
    return type(value) is str and 0 < len(value) <= 512


class LifecycleIncident:
    """Owner-assigned incident with authorization gate and counted support updates."""

    def __init__(self, *, owner, artifacts):
        if not is_valid_identifier(owner):
            raise IncidentRejection("owner must be a valid identifier")
        if type(artifacts) is not tuple or not artifacts or not all(
                is_valid_identifier(a) for a in artifacts):
            raise IncidentRejection("artifacts must be a non-empty tuple of identifiers")
        if len(set(artifacts)) != len(artifacts):
            raise IncidentRejection("artifacts must be unique")
        self._owner = owner
        self._artifacts = frozenset(artifacts)
        self._incidents = {}
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise IncidentRejection(reason)

    def raise_incident(self, incident_id, *, affected, reporter):
        if not is_valid_identifier(incident_id):
            self._refuse("incident identifier must be valid")
        if incident_id in self._incidents:
            self._refuse("incident identifier already exists")
        if type(affected) is not list or not affected or len(affected) > MAX_AFFECTED:
            self._refuse("affected artifacts must be a bounded non-empty list")
        if not all(is_valid_identifier(a) for a in affected) or len(set(affected)) != len(affected):
            self._refuse("affected artifacts must be unique valid identifiers")
        unknown = [a for a in affected if a not in self._artifacts]
        if unknown:
            self._refuse("affected artifact is outside the declared inventory")
        if not is_valid_identifier(reporter):
            self._refuse("reporter must be a valid identifier")
        if len(self._incidents) >= MAX_INCIDENTS:
            self._refuse("incident capacity exceeded")
        record = {"incident_id": incident_id, "affected": sorted(affected),
                  "reporter": reporter, "owner": self._owner, "state": "OPEN",
                  "support_updates": []}
        self._incidents[incident_id] = record
        return {**record, "affected": list(record["affected"]),
                "support_updates": [], "authority_granted": False, "acceptance": "NOT RUN"}

    def _require(self, incident_id, actor):
        record = self._incidents.get(incident_id)
        if record is None:
            self._refuse("incident is unknown")
        if actor != record["owner"]:
            self._refuse("action requires the accountable owner")
        return record

    def authorize(self, incident_id, *, actor, authorized):
        record = self._require(incident_id, actor)
        if authorized is not True:
            self._refuse("incident response is not authorized")
        record["state"] = "AUTHORIZED"
        return {**record, "affected": list(record["affected"]),
                "support_updates": list(record["support_updates"]),
                "authority_granted": False, "acceptance": "NOT RUN"}

    def update_support(self, incident_id, *, actor, note):
        record = self._require(incident_id, actor)
        if not _bounded(note):
            self._refuse("support note must be recorded")
        record["support_updates"].append({"sequence": len(record["support_updates"]),
                                          "actor": actor, "note": note})
        record["state"] = "SUPPORT_UPDATED"
        return {**record, "affected": list(record["affected"]),
                "support_updates": list(record["support_updates"]),
                "authority_granted": False, "acceptance": "NOT RUN"}

    def report(self):
        updates = sum(len(r["support_updates"]) for r in self._incidents.values())
        return {"schema": "zarc.lifecycle-incident/1", "owner": self._owner,
                "incidents": len(self._incidents), "support_updates": updates,
                "refused_count": self._refused, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
