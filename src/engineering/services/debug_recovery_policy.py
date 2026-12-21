# SPDX-License-Identifier: Apache-2.0
"""Bounded debug/recovery conflict-policy reference (ZARC-ASR-011).

Resolves declared debug-lifecycle stages against declared safety/security
recovery stages per domain: an enable that conflicts with a recovery stage is
refused unless a joint risk acceptance is recorded by the policy owner. The
acceptance is a recorded declaration, never authority; joint risk acceptance
sign-off, the security review itself and approved supply-chain provenance
verification (traced to ZARC-VER-003) remain external obligations and are
reported NOT RUN / NOT VERIFIED here.
"""
from engineering.services.composition import is_valid_identifier, validate_exact_fields

CONFLICT_FIELDS = ("debug", "recovery")
DEBUG_STAGES = ("debug-access", "trace", "patch", "jtag")
RECOVERY_STAGES = ("reset", "safe-state", "limp-home", "shutdown")
# Declared synthetic conflict pairs: a debug stage that can interfere with a
# recovery stage when both are enabled on the same domain.
CONFLICT_PAIRS = {
    "debug-access": ("reset", "safe-state", "shutdown"),
    "trace": ("safe-state",),
    "patch": ("reset", "safe-state", "limp-home"),
    "jtag": ("reset", "safe-state"),
}
PROVENANCE_TRACE = "ZARC-VER-003"
MAX_DOMAINS = 64
MAX_STAGES = 8


class DebugRecoveryRejection(ValueError):
    """Refusal tied to the declared conflict constraint, not product authority."""


class DebugRecoveryPolicy:
    """Domain-gated debug/recovery reconciliation with owner-recorded acceptance."""

    def __init__(self, *, owner, domains):
        if not is_valid_identifier(owner):
            raise DebugRecoveryRejection("owner must be a valid identifier")
        if type(domains) is not dict or not domains or len(domains) > MAX_DOMAINS:
            raise DebugRecoveryRejection("domains must be a bounded non-empty mapping")
        self._owner = owner
        self._domains = {}
        self._acceptances = {}
        self._enabled = {}
        self._refused = 0
        for domain_id, declaration in domains.items():
            if not is_valid_identifier(domain_id):
                raise DebugRecoveryRejection("domain identifier must be valid")
            try:
                validate_exact_fields(declaration, CONFLICT_FIELDS, source="domain")
            except ValueError as rejection:
                raise DebugRecoveryRejection(str(rejection))
            debug, recovery = declaration["debug"], declaration["recovery"]
            for stages, names in ((debug, DEBUG_STAGES), (recovery, RECOVERY_STAGES)):
                if type(stages) is not list or not stages or len(stages) > MAX_STAGES:
                    raise DebugRecoveryRejection("stage inventory must be a bounded non-empty list")
                if any(s not in names for s in stages) or len(set(stages)) != len(stages):
                    raise DebugRecoveryRejection("unknown or duplicate stage")
            self._domains[domain_id] = {"debug": list(debug), "recovery": list(recovery)}
            self._enabled[domain_id] = []

    def _refuse(self, reason):
        self._refused += 1
        raise DebugRecoveryRejection(reason)

    def _conflicts_with(self, domain_id, stage):
        return [r for r in self._domains[domain_id]["recovery"]
                if r in CONFLICT_PAIRS.get(stage, ())]

    def record_joint_risk_acceptance(self, domain_id, stage, *, actor, rationale):
        if domain_id not in self._domains:
            self._refuse("domain is not declared")
        if actor != self._owner:
            self._refuse("joint risk acceptance requires the declared policy owner")
        if stage not in CONFLICT_PAIRS or stage not in self._domains[domain_id]["debug"]:
            self._refuse("acceptance requires a declared conflicting debug stage")
        if type(rationale) is not str or not 0 < len(rationale) <= 2048:
            self._refuse("rationale must be a bounded non-empty string")
        self._acceptances[(domain_id, stage)] = {
            "actor": actor, "rationale": rationale,
            "acceptance_authority": False, "independent_review": "NOT RUN"}
        return {"domain_id": domain_id, "stage": stage,
                "joint_risk_acceptance": "RECORDED_NOT_SIGNED_OFF",
                "provenance_trace": PROVENANCE_TRACE,
                "provenance_verification": "NOT RUN", "authority_granted": False}

    def enable_debug_stage(self, domain_id, stage, *, actor):
        if domain_id not in self._domains:
            self._refuse("domain is not declared")
        if stage not in self._domains[domain_id]["debug"]:
            self._refuse("stage is not declared for this domain")
        if not is_valid_identifier(actor):
            self._refuse("actor must be a valid identifier")
        conflicts = self._conflicts_with(domain_id, stage)
        if conflicts and (domain_id, stage) not in self._acceptances:
            self._refuse("conflicting enable requires a recorded joint risk acceptance")
        self._enabled[domain_id].append(stage)
        return {"domain_id": domain_id, "stage": stage,
                "conflicting_recovery_stages": conflicts,
                "joint_risk_acceptance": "RECORDED" if conflicts else "NOT_REQUIRED",
                "provenance_trace": PROVENANCE_TRACE,
                "provenance_verification": "NOT RUN",
                "hardware_effect": "NOT RUN", "acceptance": "NOT RUN"}

    def claim_independent_sign_off(self, domain_id, stage):
        self._refuse("joint risk acceptance sign-off and independent review are external")

    def report(self):
        unresolved = 0
        for domain_id, declaration in self._domains.items():
            for stage in declaration["debug"]:
                if self._conflicts_with(domain_id, stage) \
                        and (domain_id, stage) not in self._acceptances:
                    unresolved += 1
        return {"schema": "zarc.debug-recovery-policy/1", "owner": self._owner,
                "domains": len(self._domains),
                "enabled": sum(len(v) for v in self._enabled.values()),
                "acceptances_recorded": len(self._acceptances),
                "unresolved_conflicts": unresolved,
                "verdict": "HOLD" if unresolved else "RECORDED",
                "security_review": "NOT RUN", "independent_review": "NOT RUN",
                "provenance_trace": PROVENANCE_TRACE,
                "provenance_verification": "NOT RUN",
                "refused_count": self._refused, "authority_granted": False,
                "acceptance": "NOT RUN"}
