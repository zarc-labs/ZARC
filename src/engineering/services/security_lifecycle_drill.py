# SPDX-License-Identifier: Apache-2.0
"""Bounded security-lifecycle drill reference (ZARC-SEC-001).

Exercises one simulated security lifecycle against a declared service level:
SBOM completeness over a declared component inventory, simulated CVE intake and
response measured against the declared budget, key rotation and revocation
exercises, and incident records that identify affected configurations. Every
result is a synthetic drill outcome: a full release SBOM, a real component CVE
response, actual incident handling and the independent residual-risk decision
remain external obligations. Residual risk is recorded OWNER_PENDING and never
accepted here; no drill grants authority or asserts acceptance.
"""
from engineering.services.composition import is_valid_identifier

SEVERITIES = ("low", "medium", "high", "critical")
MAX_COMPONENTS = 128
MAX_CVES = 64
MAX_BUDGET_MS = 86400000


class LifecycleDrillRejection(ValueError):
    """Refusal tied to the declared drill constraint, not product authority."""


class SecurityLifecycleDrill:
    """Owner-gated simulated lifecycle drill with honest open states."""

    def __init__(self, *, owner, service_level):
        if not is_valid_identifier(owner):
            raise LifecycleDrillRejection("owner must be a valid identifier")
        if type(service_level) is not dict or not service_level:
            raise LifecycleDrillRejection("service_level must be a non-empty mapping")
        level = {}
        for severity, budget in service_level.items():
            if severity not in SEVERITIES:
                raise LifecycleDrillRejection("unknown severity")
            if type(budget) is not int or not 0 < budget <= MAX_BUDGET_MS:
                raise LifecycleDrillRejection("budget must be a bounded positive integer")
            level[severity] = budget
        self._owner = owner
        self._level = level
        self._components = set()
        self._sbom = set()
        self._sbom_checked = False
        self._cves = {}
        self._rotations = 0
        self._revocations = 0
        self._incidents = []
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise LifecycleDrillRejection(reason)

    def declare_components(self, components, *, actor):
        if actor != self._owner:
            self._refuse("component declaration requires the drill owner")
        if type(components) is not list or not components or len(components) > MAX_COMPONENTS \
                or not all(is_valid_identifier(c) for c in components) \
                or len(set(components)) != len(components):
            self._refuse("components must be a bounded unique identifier list")
        self._components = set(components)
        self._sbom_checked = False
        return {"components": len(self._components), "sbom_complete": None}

    def check_sbom(self, sbom_entries, *, actor):
        if actor != self._owner:
            self._refuse("SBOM check requires the drill owner")
        if not self._components:
            self._refuse("no component inventory declared")
        if type(sbom_entries) is not list or not all(is_valid_identifier(e) for e in sbom_entries):
            self._refuse("SBOM entries must be identifiers")
        self._sbom = set(sbom_entries)
        missing = sorted(self._components - self._sbom)
        self._sbom_checked = True
        return {"sbom_complete": not missing, "missing": missing,
                "acceptance": "NOT RUN", "authority_granted": False}

    def intake_cve(self, cve_ref, *, severity, affected_configs, actor):
        if actor != self._owner:
            self._refuse("CVE intake requires the drill owner")
        if severity not in SEVERITIES:
            self._refuse("unknown severity")
        if not is_valid_identifier(cve_ref) or cve_ref in self._cves:
            self._refuse("CVE reference must be valid and unique")
        if type(affected_configs) is not list or not affected_configs \
                or not all(is_valid_identifier(c) for c in affected_configs):
            self._refuse("affected_configs must be a non-empty identifier list")
        self._cves[cve_ref] = {"severity": severity,
                               "affected_configs": list(affected_configs),
                               "response": None}
        return {"cve_ref": cve_ref, "state": "INTAKED", "service_level_ms": self._level[severity]}

    def respond_cve(self, cve_ref, *, action, elapsed_ms, actor):
        if actor != self._owner:
            self._refuse("CVE response requires the drill owner")
        record = self._cves.get(cve_ref)
        if record is None:
            self._refuse("CVE was not intaked")
        if record["response"] is not None:
            self._refuse("CVE already responded")
        if type(action) is not str or not 0 < len(action) <= 256:
            self._refuse("action must be a bounded non-empty string")
        if type(elapsed_ms) is not int or not 0 < elapsed_ms <= MAX_BUDGET_MS:
            self._refuse("elapsed_ms must be a bounded positive integer")
        budget = self._level[record["severity"]]
        outcome = "MET" if elapsed_ms <= budget else "BREACH"
        record["response"] = {"outcome": outcome, "elapsed_ms": elapsed_ms,
                              "budget_ms": budget}
        return {"cve_ref": cve_ref, "service_level": outcome,
                "elapsed_ms": elapsed_ms, "budget_ms": budget,
                "acceptance": "NOT RUN", "authority_granted": False}

    def exercise_key_rotation(self, key_ref, *, actor):
        if actor != self._owner or not is_valid_identifier(key_ref):
            self._refuse("rotation exercise requires the owner and a valid key reference")
        self._rotations += 1
        return {"key_ref": key_ref, "exercise": "SIMULATED", "acceptance": "NOT RUN"}

    def exercise_key_revocation(self, key_ref, *, actor):
        if actor != self._owner or not is_valid_identifier(key_ref):
            self._refuse("revocation exercise requires the owner and a valid key reference")
        self._revocations += 1
        return {"key_ref": key_ref, "exercise": "SIMULATED", "acceptance": "NOT RUN"}

    def record_incident(self, cve_ref, *, actor):
        if actor != self._owner:
            self._refuse("incident record requires the drill owner")
        record = self._cves.get(cve_ref)
        if record is None:
            self._refuse("incident requires an intaked CVE")
        self._incidents.append({"cve_ref": cve_ref,
                                "affected_configs": list(record["affected_configs"]),
                                "residual_risk": "OWNER_PENDING"})
        return {"cve_ref": cve_ref, "affected_configs": record["affected_configs"],
                "residual_risk": "OWNER_PENDING", "authority_granted": False}

    def decide_residual_risk(self, cve_ref):
        self._refuse("the independent residual-risk decision is an external obligation")

    def report(self):
        breaches = sum(1 for r in self._cves.values()
                       if r["response"] and r["response"]["outcome"] == "BREACH")
        pending = sum(1 for i in self._incidents if i["residual_risk"] == "OWNER_PENDING")
        missing_sbom = self._sbom_checked and (self._components - self._sbom)
        hold = bool(breaches) or bool(missing_sbom) or pending > 0 or not self._sbom_checked
        return {"schema": "zarc.security-lifecycle-drill/1", "owner": self._owner,
                "components": len(self._components), "sbom_complete": not missing_sbom,
                "cves": len(self._cves), "service_level_breaches": breaches,
                "rotations": self._rotations, "revocations": self._revocations,
                "incidents": len(self._incidents), "residual_risk_pending": pending,
                "verdict": "HOLD" if hold else "DRILLED",
                "independent_review": "NOT RUN", "refused_count": self._refused,
                "authority_granted": False, "acceptance": "NOT RUN"}
