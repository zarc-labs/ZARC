# SPDX-License-Identifier: Apache-2.0
"""Bounded lockstep/split-lock configuration reference (ZARC-PL-014).

Explicitly configures a selected lockstep or split-lock core mode and
reconciles declared vendor assumptions against the declared firmware topology.
The reference is synthetic: it reads no real silicon, produces no vendor
diagnostic status and grants no authority. Approved vendor diagnostic status,
mode evidence on the physical target and the vendor assumption reconciliation
sign-off remain external obligations, reported NOT PRODUCED / NOT RUN here.
"""
from engineering.services.composition import is_valid_identifier, validate_exact_fields

MODES = ("lockstep", "split-lock")
CORE_FIELDS = ("lockstep_capable", "group", "assumptions")
LOCKSTEP_CONTRADICTORY = ("single-core-only", "no-lockstep")
SPLIT_LOCK_CONTRADICTORY = ("lockstep-paired",)
MAX_CORES = 64
MAX_ASSUMPTIONS = 8


class LockstepRejection(ValueError):
    """Refusal tied to the declared configuration constraint, not product authority."""


class LockstepConfiguration:
    """Declared core-mode configuration reconciled against vendor assumptions."""

    def __init__(self, *, owner, mode, cores):
        if not is_valid_identifier(owner):
            raise LockstepRejection("owner must be a valid identifier")
        if mode not in MODES:
            raise LockstepRejection("mode must be lockstep or split-lock")
        if type(cores) is not dict or not cores or len(cores) > MAX_CORES:
            raise LockstepRejection("cores must be a bounded non-empty mapping")
        self._owner = owner
        self._mode = mode
        self._cores = {}
        self._refused = 0
        for core_id, declaration in cores.items():
            if not is_valid_identifier(core_id):
                raise LockstepRejection("core identifier must be valid")
            try:
                validate_exact_fields(declaration, CORE_FIELDS, source="core")
            except ValueError as rejection:
                raise LockstepRejection(str(rejection))
            if type(declaration["lockstep_capable"]) is not bool:
                raise LockstepRejection("lockstep_capable must be a boolean")
            group = declaration["group"]
            if group is not None and not is_valid_identifier(group):
                raise LockstepRejection("group must be an identifier or null")
            assumptions = declaration["assumptions"]
            if type(assumptions) is not list or len(assumptions) > MAX_ASSUMPTIONS:
                raise LockstepRejection("assumptions must be a bounded list")
            if any(type(a) is not str or not 0 < len(a) <= 128 for a in assumptions):
                raise LockstepRejection("assumptions must be bounded non-empty strings")
            if len(set(assumptions)) != len(assumptions):
                raise LockstepRejection("duplicate vendor assumption")
            self._cores[core_id] = {"lockstep_capable": declaration["lockstep_capable"],
                                    "group": group, "assumptions": list(assumptions)}

    def _refuse(self, reason):
        self._refused += 1
        raise LockstepRejection(reason)

    def reconcile(self):
        """Check the declared mode against topology and vendor assumptions."""
        groups = {}
        for core_id, declaration in self._cores.items():
            group = declaration["group"]
            if group is not None:
                groups.setdefault(group, []).append(core_id)
            contradictory = (LOCKSTEP_CONTRADICTORY if self._mode == "lockstep"
                             else SPLIT_LOCK_CONTRADICTORY)
            if any(a in contradictory for a in declaration["assumptions"]):
                self._refuse("vendor assumption contradicts the selected mode")
        if self._mode == "lockstep":
            if any(not d["lockstep_capable"] for d in self._cores.values()):
                self._refuse("lockstep mode requires every core lockstep-capable")
            if len(self._cores) % 2:
                self._refuse("lockstep mode requires an even core count")
            if sorted(map(len, groups.values())) != [2] * len(groups) or len(groups) * 2 != len(self._cores):
                self._refuse("lockstep topology must pair every core into groups of two")
        else:
            if groups:
                self._refuse("split-lock mode forbids paired core groups")
        return {"schema": "zarc.lockstep-configuration/1", "owner": self._owner,
                "mode": self._mode, "cores": len(self._cores),
                "groups": {g: sorted(c) for g, c in sorted(groups.items())},
                "reconciled": True,
                "vendor_diagnostics": "NOT PRODUCED",
                "mode_evidence": "NOT RUN", "physical_effect": "NOT RUN",
                "authority_granted": False, "acceptance": "NOT RUN"}

    def claim_vendor_status(self, status):
        self._refuse("approved vendor diagnostic status is an external obligation")

    def report(self):
        return {"schema": "zarc.lockstep-configuration-report/1",
                "owner": self._owner, "mode": self._mode,
                "cores": len(self._cores), "refused_count": self._refused,
                "vendor_diagnostics": "NOT PRODUCED", "mode_evidence": "NOT RUN",
                "authority_granted": False, "acceptance": "NOT RUN"}
