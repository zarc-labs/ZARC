# SPDX-License-Identifier: Apache-2.0
"""Bounded ASIL safety-profile declaration reference (ZARC-SAF-001).

Declares one selected safety profile: ASIL level, optional decomposition
record, FTTI budget, freedom-from-interference criteria per shared resource,
safety-manual reference and assumed-of-use constraints. Every declaration is
recorded, never approved: an independent safety assessment, safety-manual
review and product admission remain external obligations, reported NOT RUN
here, and no result authorizes a vehicle, a function or a release.
"""
from engineering.services.composition import is_valid_identifier, validate_exact_fields

ASIL_LEVELS = ("QM", "A", "B", "C", "D")
DECOMPOSABLE = ("C", "D")
PROFILE_FIELDS = ("profile_id", "asil", "ftti_ms", "shared_resources",
                  "manual_ref", "use_constraints")
MAX_RESOURCES = 32
MAX_CONSTRAINTS = 32
MAX_FTTI_MS = 10000


class SafetyProfileRejection(ValueError):
    """Refusal tied to the declared profile constraint, not product authority."""


class SafetyProfileDeclaration:
    """Owner-declared ASIL profile with FFI coverage and honest open states."""

    def __init__(self, *, owner, profile_id, asil, ftti_ms, shared_resources,
                 manual_ref, use_constraints):
        if not is_valid_identifier(owner):
            raise SafetyProfileRejection("owner must be a valid identifier")
        declaration = {"profile_id": profile_id, "asil": asil, "ftti_ms": ftti_ms,
                       "shared_resources": shared_resources, "manual_ref": manual_ref,
                       "use_constraints": use_constraints}
        try:
            validate_exact_fields(declaration, PROFILE_FIELDS, source="profile")
        except ValueError as rejection:
            raise SafetyProfileRejection(str(rejection))
        if not is_valid_identifier(profile_id) or not is_valid_identifier(manual_ref):
            raise SafetyProfileRejection("profile and manual identity must be valid")
        if asil not in ASIL_LEVELS:
            raise SafetyProfileRejection("asil must be QM, A, B, C or D")
        if type(ftti_ms) is not int or not 0 < ftti_ms <= MAX_FTTI_MS:
            raise SafetyProfileRejection("ftti_ms must be a bounded positive integer")
        resources = shared_resources
        if type(resources) is not list or len(resources) > MAX_RESOURCES \
                or not all(is_valid_identifier(r) for r in resources) \
                or len(set(resources)) != len(resources):
            raise SafetyProfileRejection("shared_resources must be a bounded unique list")
        constraints = use_constraints
        if type(constraints) is not list or len(constraints) > MAX_CONSTRAINTS \
                or any(type(c) is not str or not 0 < len(c) <= 512 for c in constraints):
            raise SafetyProfileRejection("use_constraints must be bounded strings")
        self._owner = owner
        self._profile = dict(declaration)
        self._ffi = {}
        self._decomposition = None
        self._refused = 0

    def _refuse(self, reason):
        self._refused += 1
        raise SafetyProfileRejection(reason)

    def record_ffi(self, resource, *, actor, criteria):
        if resource not in self._profile["shared_resources"]:
            self._refuse("resource is not a declared shared resource")
        if actor != self._owner:
            self._refuse("FFI criteria require the declared profile owner")
        if type(criteria) is not str or not 0 < len(criteria) <= 2048:
            self._refuse("criteria must be a bounded non-empty string")
        self._ffi[resource] = {"actor": actor, "criteria": criteria,
                               "evidence": "NOT PRODUCED"}
        return {"resource": resource, "ffi_criteria": "RECORDED",
                "ffi_evidence": "NOT PRODUCED", "authority_granted": False}

    def record_decomposition(self, *, asil_target, rationale, actor):
        if self._profile["asil"] not in DECOMPOSABLE:
            self._refuse("decomposition is declared only for C or D profiles")
        if actor != self._owner:
            self._refuse("decomposition record requires the declared profile owner")
        if asil_target not in ("A", "B", "QM") or asil_target == self._profile["asil"]:
            self._refuse("decomposition target must be a distinct lower level")
        if type(rationale) is not str or not 0 < len(rationale) <= 2048:
            self._refuse("rationale must be a bounded non-empty string")
        self._decomposition = {"asil_target": asil_target, "rationale": rationale,
                               "approval": "NOT APPROVED",
                               "independent_assessment": "NOT RUN"}
        return {"asil": self._profile["asil"], "asil_target": asil_target,
                "decomposition": "RECORDED_NOT_APPROVED", "authority_granted": False}

    def claim_independent_assessment(self):
        self._refuse("independent safety assessment is an external obligation")

    def claim_manual_review(self):
        self._refuse("safety-manual review is an external obligation")

    def report(self):
        missing = [r for r in self._profile["shared_resources"] if r not in self._ffi]
        decomposition_state = ("NOT_DECLARED" if self._decomposition is None
                               else "RECORDED_NOT_APPROVED")
        hold = bool(missing) or (self._profile["asil"] in DECOMPOSABLE
                                 and self._decomposition is None)
        return {"schema": "zarc.safety-profile-declaration/1",
                "owner": self._owner, "profile_id": self._profile["profile_id"],
                "asil": self._profile["asil"], "ftti_ms": self._profile["ftti_ms"],
                "shared_resources": len(self._profile["shared_resources"]),
                "ffi_covered": len(self._ffi), "ffi_missing": missing,
                "decomposition": decomposition_state,
                "use_constraints": len(self._profile["use_constraints"]),
                "manual_review": "NOT RUN", "independent_assessment": "NOT RUN",
                "product_admission": "NOT RUN",
                "verdict": "HOLD" if hold else "DECLARED",
                "refused_count": self._refused, "authority_granted": False,
                "acceptance": "NOT RUN"}
