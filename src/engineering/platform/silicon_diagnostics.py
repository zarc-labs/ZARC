# SPDX-License-Identifier: Apache-2.0
"""Bounded silicon-diagnostic reporting reference (ZARC-ASR-012).

Reports validity, readiness and allocated escalation for declared silicon
diagnostic mechanisms (ECC, hardware self-test, fault collection) bound to
approved vendor facilities. The reference is synthetic: it performs no real ECC,
self-test or fault collection, measures no silicon and grants no authority. A
mechanism bound to an unapproved vendor facility is refused at construction;
vendor-assumption qualification and approved benign diagnostic fixtures remain
external obligations.
"""
from engineering.services.composition import is_valid_identifier


class DiagnosticRejection(ValueError):
    """Refusal tied to the declared diagnostic constraint, not product authority."""


MECHANISM_FIELDS = ("kind", "vendor_facility", "escalation_target")
MECHANISM_KINDS = ("ecc", "hardware_self_test", "fault_collection")
STATUSES = ("VALID", "INVALID", "UNKNOWN")
MAX_MECHANISMS = 64


class SiliconDiagnostics:
    """Vendor-facility-bound diagnostic reporting with counted refusals."""

    def __init__(self, *, vendor_facilities, mechanisms):
        if type(vendor_facilities) is not tuple or not vendor_facilities:
            raise DiagnosticRejection("vendor facilities must be a non-empty tuple")
        if not all(is_valid_identifier(v) for v in vendor_facilities):
            raise DiagnosticRejection("vendor facilities must be valid identifiers")
        if len(set(vendor_facilities)) != len(vendor_facilities):
            raise DiagnosticRejection("vendor facilities must be unique")
        if type(mechanisms) is not dict or not mechanisms or len(mechanisms) > MAX_MECHANISMS:
            raise DiagnosticRejection("mechanisms must be a bounded non-empty mapping")
        approved = frozenset(vendor_facilities)
        self._mechanisms = {}
        for mechanism_id, declaration in mechanisms.items():
            if not is_valid_identifier(mechanism_id):
                raise DiagnosticRejection("mechanism identifier must be valid")
            from engineering.services.composition import validate_exact_fields
            try:
                validate_exact_fields(declaration, MECHANISM_FIELDS, source="mechanism")
            except ValueError as rejection:
                raise DiagnosticRejection(str(rejection))
            if declaration["kind"] not in MECHANISM_KINDS:
                raise DiagnosticRejection("unknown diagnostic mechanism kind")
            if declaration["vendor_facility"] not in approved:
                raise DiagnosticRejection("mechanism references an unapproved vendor facility")
            if not is_valid_identifier(declaration["escalation_target"]):
                raise DiagnosticRejection("escalation target must be a valid identifier")
            self._mechanisms[mechanism_id] = dict(declaration)
        self._vendor_facilities = tuple(vendor_facilities)
        self._status = {}
        self._escalated = set()
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise DiagnosticRejection(reason)

    def report(self, mechanism_id, *, status):
        if mechanism_id not in self._mechanisms:
            self._refuse("mechanism is not declared")
        if status not in STATUSES:
            self._refuse("status must be VALID, INVALID or UNKNOWN")
        self._status[mechanism_id] = status
        return {"mechanism_id": mechanism_id, "kind": self._mechanisms[mechanism_id]["kind"],
                "vendor_facility": self._mechanisms[mechanism_id]["vendor_facility"],
                "status": status, "authority_granted": False, "hardware_effect": "NOT RUN",
                "acceptance": "NOT RUN"}

    def readiness(self, mechanism_id):
        if mechanism_id not in self._mechanisms:
            self._refuse("mechanism is not declared")
        if mechanism_id not in self._status:
            return "NOT_REPORTED"
        return "READY" if self._status[mechanism_id] == "VALID" else "NOT_READY"

    def escalate(self, mechanism_id, *, actor):
        if mechanism_id not in self._mechanisms:
            self._refuse("mechanism is not declared")
        if self._status.get(mechanism_id) != "INVALID":
            self._refuse("escalation requires an INVALID diagnostic status")
        target = self._mechanisms[mechanism_id]["escalation_target"]
        if actor != target:
            self._refuse("escalation requires the allocated escalation target")
        if mechanism_id in self._escalated:
            self._refuse("mechanism is already escalated")
        self._escalated.add(mechanism_id)
        return {"mechanism_id": mechanism_id, "state": "ESCALATED",
                "escalation_target": target, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def report_summary(self):
        ready = sum(1 for m in self._mechanisms if self._status.get(m) == "VALID")
        return {"schema": "zarc.silicon-diagnostics/1",
                "vendor_facilities": list(self._vendor_facilities),
                "mechanisms": len(self._mechanisms), "reported": len(self._status),
                "ready": ready, "escalated": len(self._escalated),
                "refused_count": self._refused, "authority_granted": False,
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}
