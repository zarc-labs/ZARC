# SPDX-License-Identifier: Apache-2.0
"""B09 engineering exchange pipeline: needs through change-impact.

Completes the stage chain the exchange pipeline mandates -- needs,
requirements, architecture, design, test cases, evidence, traceability,
controlled configurations, supplier packages, recipient verification,
change-impact analysis and reusable engineering artifacts -- over two
separately configured synthetic environments (one supplier, one or more
recipients). ZARC-VER-001, ZARC-VER-011, ZARC-VER-021, ZARC-ENG-004,
ZARC-ENG-006 and ZARC-ENG-009 are exercised here as record structure and
offline checks only.

The architecture and test-case-plan record contracts are validated
in-code (zarc.architecture/1, zarc.test-case-plan/1), following the
established pattern of zarc.prepared-pilot-plan/1 and
zarc.supplier-contract/1, because the published schema files under
interfaces/schemas/local-engineering are digest-pinned by
coverage-manifest.json and cannot change in this track (integration
item B09-II-01).

Nothing in this module fabricates a verdict. Traceability closure is a
structural statement, recipient decisions are recorded separately from
source verdicts, cross-configuration evidence reuse is never authorized
here, and independent organizational adoption remains a separate gate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .change_impact import assess_impact
from .input_inspection import inspect_workspace
from .model import LoadedWorkspace, load_workspace
from .package import generate_package
from .permissions import build_view
from .serialization import load_json, sha256_object
from .trace import build_trace
from .validate import validate_workspace
from .verify_package import verify_package

ARCHITECTURE_SCHEMA = "zarc.architecture/1"
TEST_CASE_PLAN_SCHEMA = "zarc.test-case-plan/1"
CASE_KINDS = ("POSITIVE", "NEGATIVE", "BOUNDARY")
# Disclosure levels are ordered; a recipient ceiling admits this level and
# every level below it.
DISCLOSURE_ORDER = ("internal-review", "supplier-export", "public")

_IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}")
_SHA = re.compile(r"[0-9a-f]{64}")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _identifier(value) -> bool:
    return isinstance(value, str) and _IDENT.fullmatch(value) is not None


def _exact(value: dict, keys, message: str) -> None:
    _require(isinstance(value, dict) and set(value) == set(keys), message)


# ---------------------------------------------------------------------------
# Architecture stage (ZARC-VER-001: requirement-to-architecture allocation)
# ---------------------------------------------------------------------------

def validate_architecture(document, *, requirement_ids, design_ids) -> dict:
    """Validate a zarc.architecture/1 record against the workspace identities.

    Every allocation edge must resolve to a declared requirement and design
    identity; the check is structural and asserts no implementation verdict.
    """
    _exact(document, ("schema", "architecture_id", "configuration_id",
                      "requirement_set", "provenance", "components",
                      "interfaces"), "invalid architecture shape")
    _require(document["schema"] == ARCHITECTURE_SCHEMA, "invalid architecture schema")
    _require(_identifier(document["architecture_id"]), "invalid architecture id")
    _require(_identifier(document["configuration_id"]), "invalid configuration id")
    _require(isinstance(document["requirement_set"], str)
             and document["requirement_set"].strip(), "invalid requirement set")
    _exact(document["provenance"], ("derived", "source"), "invalid provenance shape")
    _require(isinstance(document["provenance"]["derived"], bool)
             and isinstance(document["provenance"]["source"], str)
             and document["provenance"]["source"].strip(), "invalid provenance")

    known_requirements = set(requirement_ids)
    known_designs = set(design_ids)
    _require(bool(known_requirements), "no requirements to allocate")

    interfaces = document["interfaces"]
    _require(isinstance(interfaces, list) and len(interfaces) <= 256, "invalid interface list")
    interface_ids = set()
    for entry in interfaces:
        _exact(entry, ("interface_id", "description"), "invalid interface record")
        _require(_identifier(entry["interface_id"]), "invalid interface id")
        _require(entry["interface_id"] not in interface_ids, "duplicate interface id")
        _require(isinstance(entry["description"], str) and entry["description"].strip(),
                 "interface description required")
        interface_ids.add(entry["interface_id"])

    components = document["components"]
    _require(isinstance(components, list) and 1 <= len(components) <= 256,
             "invalid component list")
    component_ids = set()
    for component in components:
        _exact(component, ("component_id", "description", "requirement_ids",
                           "interface_ids", "design_ids"), "invalid component record")
        _require(_identifier(component["component_id"]), "invalid component id")
        _require(component["component_id"] not in component_ids, "duplicate component id")
        _require(isinstance(component["description"], str) and component["description"].strip(),
                 "component description required")
        _require(isinstance(component["requirement_ids"], list)
                 and 1 <= len(component["requirement_ids"]) <= 64
                 and all(_identifier(r) for r in component["requirement_ids"]),
                 "component must allocate at least one requirement")
        unresolved = sorted(set(component["requirement_ids"]) - known_requirements)
        _require(not unresolved,
                 f"component {component['component_id']} allocates unknown requirements: {unresolved}")
        _require(isinstance(component["interface_ids"], list)
                 and all(_identifier(i) for i in component["interface_ids"]),
                 "invalid component interface list")
        undeclared = sorted(set(component["interface_ids"]) - interface_ids)
        _require(not undeclared,
                 f"component {component['component_id']} binds undeclared interfaces: {undeclared}")
        _require(isinstance(component["design_ids"], list)
                 and 1 <= len(component["design_ids"]) <= 64
                 and all(_identifier(d) for d in component["design_ids"]),
                 "component must reference at least one design")
        unresolved_designs = sorted(set(component["design_ids"]) - known_designs)
        _require(not unresolved_designs,
                 f"component {component['component_id']} references unknown designs: {unresolved_designs}")
        component_ids.add(component["component_id"])

    return dict(document)


def derive_architecture(workspace: LoadedWorkspace, *, derived: bool = True) -> dict:
    """Derive a synthetic architecture record from the workspace design records.

    One component per declared design, bound to the designs' own requirement
    and interface references. The provenance field states the derivation so a
    recipient never mistakes a derived record for an authored one.
    """
    designs = [design for _, data in workspace.role("design") for design in data.get("designs", [])]
    _require(bool(designs), "workspace declares no designs to derive from")
    components: dict[str, dict] = {}
    interfaces = {}
    for design in designs:
        for interface_id in design.get("interface_ids", []):
            interfaces.setdefault(interface_id, {
                "interface_id": interface_id,
                "description": f"interface {interface_id} as declared by {design.get('design_id')}",
            })
        component = components.setdefault(design["component_id"], {
            "component_id": design["component_id"],
            "description": f"component {design['component_id']} derived from design {design['design_id']}",
            "requirement_ids": [],
            "interface_ids": [],
            "design_ids": [],
        })
        component["requirement_ids"] = sorted(set(component["requirement_ids"])
                                              | set(design.get("requirement_ids", [])))
        component["interface_ids"] = sorted(set(component["interface_ids"])
                                            | set(design.get("interface_ids", [])))
        component["design_ids"] = sorted(set(component["design_ids"]) | {design["design_id"]})
    component_list = [components[key] for key in sorted(components)]
    _require(all(c["requirement_ids"] for c in component_list),
             "a design without requirement allocation cannot seed an architecture")
    return {
        "schema": ARCHITECTURE_SCHEMA,
        "architecture_id": f"ARCH-{workspace.workspace_id}",
        "configuration_id": workspace.configuration_id,
        "requirement_set": workspace.manifest.get("requirement_set", ""),
        "provenance": {
            "derived": derived,
            "source": "synthetic derivation from workspace design records"
                      if derived else "authored by supplier engineering",
        },
        "components": component_list,
        "interfaces": [interfaces[key] for key in sorted(interfaces)],
    }


# ---------------------------------------------------------------------------
# Test-case stage (ZARC-VER-011: positive, negative and boundary coverage)
# ---------------------------------------------------------------------------

def validate_test_case_plan(document, *, requirement_ids, verification_ids) -> dict:
    """Validate a zarc.test-case-plan/1 record against workspace identities."""
    _exact(document, ("schema", "configuration_id", "provenance", "cases", "waivers"),
           "invalid test-case-plan shape")
    _require(document["schema"] == TEST_CASE_PLAN_SCHEMA, "invalid test-case-plan schema")
    _require(_identifier(document["configuration_id"]), "invalid configuration id")
    _exact(document["provenance"], ("derived", "source"), "invalid provenance shape")
    _require(isinstance(document["provenance"]["derived"], bool)
             and isinstance(document["provenance"]["source"], str)
             and document["provenance"]["source"].strip(), "invalid provenance")

    known_requirements = set(requirement_ids)
    known_verifications = set(verification_ids)
    cases = document["cases"]
    _require(isinstance(cases, list) and 1 <= len(cases) <= 1024, "invalid case list")
    case_ids = set()
    for case in cases:
        _exact(case, ("case_id", "requirement_id", "verification_id", "kind",
                      "expected_outcome"), "invalid case record")
        _require(_identifier(case["case_id"]), "invalid case id")
        _require(case["case_id"] not in case_ids, "duplicate case id")
        _require(_identifier(case["requirement_id"])
                 and case["requirement_id"] in known_requirements,
                 f"case {case['case_id']} references an unknown requirement")
        _require(_identifier(case["verification_id"])
                 and case["verification_id"] in known_verifications,
                 f"case {case['case_id']} references an unknown verification")
        _require(case["kind"] in CASE_KINDS, f"case {case['case_id']} has an invalid kind")
        _require(isinstance(case["expected_outcome"], str) and case["expected_outcome"].strip(),
                 f"case {case['case_id']} must state an expected outcome")
        case_ids.add(case["case_id"])

    waivers = document["waivers"]
    _require(isinstance(waivers, list) and len(waivers) <= 256, "invalid waiver list")
    for waiver in waivers:
        _exact(waiver, ("requirement_id", "kind", "reason", "approved", "approver"),
               "invalid waiver record")
        _require(_identifier(waiver["requirement_id"])
                 and waiver["requirement_id"] in known_requirements,
                 "waiver references an unknown requirement")
        _require(waiver["kind"] in CASE_KINDS, "waiver references an invalid kind")
        _require(isinstance(waiver["reason"], str) and waiver["reason"].strip(),
                 "a waiver must document its rationale")
        _require(isinstance(waiver["approved"], bool), "waiver approval must be explicit")
        _require(isinstance(waiver["approver"], str) and 1 <= len(waiver["approver"].strip()) <= 120,
                 "waiver needs a named approver")
    return dict(document)


def derive_test_case_plan(workspace: LoadedWorkspace) -> dict:
    """Derive a synthetic one-positive/negative/boundary case per requirement.

    Expected outcomes are placeholders of the derivation, not executed
    results; execution state stays with the evidence and verification roles.
    """
    requirements = [req for _, data in workspace.role("requirements")
                    for req in data.get("requirements", [])]
    verifications = [item for _, data in workspace.role("verification")
                     for item in data.get("verifications", [])]
    verification_of = {rid: vids for item in verifications for rid in item["requirement_ids"]
                       for vids in [item["verification_id"]]}
    cases = []
    for req in requirements:
        rid = req["requirement_id"]
        verification_id = verification_of.get(rid)
        _require(verification_id is not None,
                 f"requirement {rid} has no verification to anchor test cases")
        for kind in CASE_KINDS:
            cases.append({
                "case_id": f"TC-{rid}-{kind}",
                "requirement_id": rid,
                "verification_id": verification_id,
                "kind": kind,
                "expected_outcome": f"synthetic {kind.lower()} expectation for {rid}",
            })
    return {
        "schema": TEST_CASE_PLAN_SCHEMA,
        "configuration_id": workspace.configuration_id,
        "provenance": {
            "derived": True,
            "source": "synthetic derivation from workspace requirement and verification records",
        },
        "cases": cases,
        "waivers": [],
    }


def case_coverage(plan: dict, requirement_ids) -> dict:
    """Per-requirement case-kind coverage with waiver disposition (ZARC-VER-011)."""
    covered: dict[str, dict[str, list[str]]] = {rid: {kind: [] for kind in CASE_KINDS}
                                                for rid in requirement_ids}
    for case in plan.get("cases", []):
        if case["requirement_id"] in covered:
            covered[case["requirement_id"]][case["kind"]].append(case["case_id"])
    waivers: dict[tuple[str, str], dict] = {
        (w["requirement_id"], w["kind"]): w for w in plan.get("waivers", [])
    }
    rows = []
    for rid in sorted(covered):
        missing, waived, unapproved = [], [], []
        for kind in CASE_KINDS:
            if covered[rid][kind]:
                continue
            waiver = waivers.get((rid, kind))
            if waiver is None:
                missing.append(kind)
            elif waiver["approved"]:
                waived.append(kind)
            else:
                unapproved.append(kind)
        rows.append({
            "requirement_id": rid,
            "covered": {kind: sorted(covered[rid][kind]) for kind in CASE_KINDS},
            "missing_kinds": missing,
            "waived_kinds": waived,
            "unapproved_waiver_kinds": unapproved,
            "complete": not (missing or unapproved),
        })
    return {"rows": rows,
            "complete": all(row["complete"] for row in rows),
            "cases": len(plan.get("cases", [])),
            "waivers": len(plan.get("waivers", []))}


# ---------------------------------------------------------------------------
# Pipeline traceability (extends the structural trace with architecture/cases)
# ---------------------------------------------------------------------------

def build_pipeline_trace(workspace: LoadedWorkspace, architecture: dict, plan: dict) -> dict:
    """Join base traceability with architecture allocation and case coverage.

    The closure statement remains structural; acceptance stays NOT RUN and
    no recipient verdict is inferred (ZARC-ENG-009 separation preserved).
    """
    base = build_trace(workspace)
    requirement_ids = [row["requirement_id"] for row in base["requirements"]]
    components_by_requirement: dict[str, list[str]] = {}
    for component in architecture["components"]:
        for rid in component["requirement_ids"]:
            components_by_requirement.setdefault(rid, []).append(component["component_id"])
    coverage = {row["requirement_id"]: row for row in case_coverage(plan, requirement_ids)["rows"]}

    rows = []
    unresolved = 0
    for row in base["requirements"]:
        rid = row["requirement_id"]
        blockers = list(row["blockers"])
        allocated = sorted(components_by_requirement.get(rid, []))
        if not allocated:
            blockers.append(f"ARCHITECTURE_UNALLOCATED:{rid}")
        entry = coverage.get(rid, {"missing_kinds": list(CASE_KINDS),
                                   "unapproved_waiver_kinds": [], "complete": False})
        for kind in entry["missing_kinds"]:
            blockers.append(f"CASE_COVERAGE_MISSING:{kind}:{rid}")
        for kind in entry["unapproved_waiver_kinds"]:
            blockers.append(f"CASE_WAIVER_UNAPPROVED:{kind}:{rid}")
        if blockers:
            unresolved += 1
        rows.append({
            "requirement_id": rid,
            "status": row["status"],
            "component_ids": allocated,
            "case_coverage": {kind: sorted(entry.get("covered", {}).get(kind, []))
                              for kind in CASE_KINDS},
            "case_blockers": [b for b in blockers if b.startswith(("CASE_", "ARCHITECTURE_"))],
            "blockers": blockers,
        })

    integrity = list(base["integrity_findings"])
    closure = "BLOCKED" if unresolved or integrity else "STRUCTURALLY_COMPLETE"
    return {
        "closure": closure,
        "acceptance_state": "NOT RUN",
        "architecture_id": architecture["architecture_id"],
        "architecture_provenance": architecture["provenance"],
        "test_case_plan_cases": len(plan.get("cases", [])),
        "test_case_plan_waivers": len(plan.get("waivers", [])),
        "counts": dict(base["counts"],
                       components=len(architecture["components"]),
                       interfaces=len(architecture["interfaces"]),
                       pipeline_unresolved=unresolved),
        "integrity_findings": integrity,
        "conformance": base["conformance"],
        "base_closure": base["closure"],
        "orphans": dict(base["orphans"],
                        unallocated_requirements=sorted(
                            set(requirement_ids) - set(components_by_requirement))),
        "case_coverage": case_coverage(plan, requirement_ids),
        "requirements": rows,
        "limitations": [
            "Structural join only; no verification result is asserted here.",
            "Architecture and test-case records may be derived (see provenance).",
            "Independent organizational adoption is not exercised.",
        ],
    }


# ---------------------------------------------------------------------------
# Pipeline change-impact analysis (ZARC-VER-021, ZARC-ENG-004)
# ---------------------------------------------------------------------------

def _configuration_identity(workspace: LoadedWorkspace, revision: str) -> str:
    facts = sorted(workspace.facts_by_revision(revision), key=lambda f: (f["subject_id"], f["attribute"]))
    payload = [{"subject_id": f["subject_id"], "attribute": f["attribute"],
                "value": f.get("value"), "unit": f.get("unit")} for f in facts]
    return sha256_object(payload)


def assess_pipeline_impact(workspace: LoadedWorkspace, architecture: dict, plan: dict,
                           case: dict | None = None) -> dict:
    """Map a controlled change onto requirements, components, designs and cases.

    Builds on assess_impact and adds the architecture/test-case projection
    plus before/after configuration identities for the changed revision pair
    (ZARC-ENG-004). Source verdicts are never rewritten.
    """
    impact = assess_impact(workspace, case)
    components_by_requirement: dict[str, list[str]] = {}
    for component in architecture["components"]:
        for rid in component["requirement_ids"]:
            components_by_requirement.setdefault(rid, []).append(component["component_id"])
    cases_by_requirement: dict[str, list[str]] = {}
    for item in plan.get("cases", []):
        cases_by_requirement.setdefault(item["requirement_id"], []).append(item["case_id"])

    baseline = workspace.manifest.get("baseline_revision")
    active = workspace.manifest.get("active_revision")
    before_identity = _configuration_identity(workspace, baseline) if baseline else None
    after_identity = _configuration_identity(workspace, active) if active else None

    entries = []
    for rid in sorted(set(impact["affected_requirements"]) | set(impact["unresolved_requirements"])):
        row = next(item for item in impact["requirements"] if item["requirement_id"] == rid)
        entries.append({
            "requirement_id": rid,
            "status": row["status"],
            "component_ids": sorted(components_by_requirement.get(rid, [])),
            "design_ids": sorted(row["design_ids"]),
            "verification_ids": sorted(row["verification_ids"]),
            "case_ids": sorted(cases_by_requirement.get(rid, [])),
            "reasons": sorted(row["reasons"]),
        })
    mandatory_cases = sorted({case_id for entry in entries for case_id in entry["case_ids"]})
    # The package writer and the recipient both consume the assessment
    # document directly, so the projection extends the base result instead
    # of nesting it: unchanged consumers keep their keys, new consumers get
    # the pipeline view alongside.
    result = dict(impact)
    result["configuration_identity"] = {
        "baseline_revision": baseline,
        "active_revision": active,
        "before_sha256": before_identity,
        "after_sha256": after_identity,
        "identities_differ": bool(before_identity and after_identity and before_identity != after_identity),
    }
    result["pipeline_impact"] = {
        "entries": entries,
        "affected_components": sorted({c for e in entries for c in e["component_ids"]}),
        "affected_designs": sorted(impact["affected_designs"]),
        "mandatory_revalidation_cases": mandatory_cases,
        "regression_selection": impact["regression_selection"],
    }
    result["limitations"] = [
        "Impact projection is structural; re-execution is required, not inferred.",
        "No source evidence verdict is rewritten by this assessment.",
    ]
    return result


# ---------------------------------------------------------------------------
# Two separately configured synthetic environments
# ---------------------------------------------------------------------------

@dataclass
class SupplierEnvironment:
    """One synthetic supplier environment with its own configuration identity."""
    environment_id: str
    organization: str
    configuration_id: str
    profiles: tuple[str, ...]
    source_authority: str
    workspace_root: Path

    def check(self, workspace: LoadedWorkspace) -> list[str]:
        problems = []
        if workspace.configuration_id != self.configuration_id:
            problems.append("CONFIGURATION_MISMATCH")
        if workspace.manifest.get("source_authority") != self.source_authority:
            problems.append("SOURCE_AUTHORITY_MISMATCH")
        declared = set(workspace.profiles)
        if not set(self.profiles) <= declared:
            problems.append("PROFILE_NOT_DECLARED")
        return problems


@dataclass
class RecipientEnvironment:
    """One synthetic recipient environment, separately configured.

    The recipient declares the profiles it accepts and the highest disclosure
    level it may receive. Its reviewer identity and declared independence are
    recorded with the decision and are not independently verified here.
    """
    environment_id: str
    organization: str
    configuration_id: str
    accepted_profiles: tuple[str, ...]
    max_disclosure: str
    reviewer: dict = field(default_factory=lambda: {
        "identity": "RCV-REVIEWER-001",
        "independence": "DECLARED_NOT_INDEPENDENTLY_VERIFIED",
    })

    def __post_init__(self):
        _require(self.environment_id != "" and self.organization != "", "invalid recipient identity")
        _require(self.max_disclosure in DISCLOSURE_ORDER, "invalid disclosure ceiling")


def run_supplier_pipeline(supplier: SupplierEnvironment, out_dir: Path, *,
                          created_utc: str, architecture: dict | None = None,
                          test_case_plan: dict | None = None,
                          change_case: dict | None = None,
                          expected_inventory: Path | None = None) -> dict:
    """Exercise the supplier-side chain and emit a verified exchange package.

    Stages: inspection, semantic validation, architecture, test-case plan,
    pipeline traceability, change-impact projection, disclosure views and the
    generated package. The supplier workspace itself is only read.
    """
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    inspection = inspect_workspace(supplier.workspace_root,
                                   expected_inventory=expected_inventory, offline=True)
    workspace = load_workspace(supplier.workspace_root)
    environment_problems = supplier.check(workspace)
    validation = validate_workspace(workspace)
    if environment_problems:
        validation.error("ENVIRONMENT_MISMATCH",
                         f"supplier environment {supplier.environment_id}: "
                         + ", ".join(environment_problems))

    requirement_ids = [req["requirement_id"] for _, data in workspace.role("requirements")
                       for req in data.get("requirements", [])]
    design_ids = [d["design_id"] for _, data in workspace.role("design")
                  for d in data.get("designs", [])]
    verification_ids = [v["verification_id"] for _, data in workspace.role("verification")
                        for v in data.get("verifications", [])]

    if architecture is None:
        architecture = derive_architecture(workspace)
    if test_case_plan is None:
        test_case_plan = derive_test_case_plan(workspace)
    architecture = validate_architecture(architecture, requirement_ids=requirement_ids,
                                         design_ids=design_ids)
    test_case_plan = validate_test_case_plan(test_case_plan, requirement_ids=requirement_ids,
                                             verification_ids=verification_ids)
    if architecture["configuration_id"] != supplier.configuration_id:
        validation.error("ARCHITECTURE_CONFIGURATION_MISMATCH",
                         "architecture record belongs to another configuration")
    if test_case_plan["configuration_id"] != supplier.configuration_id:
        validation.error("TEST_CASE_CONFIGURATION_MISMATCH",
                         "test-case plan belongs to another configuration")

    traceability = build_pipeline_trace(workspace, architecture, test_case_plan)
    impact = assess_pipeline_impact(workspace, architecture, test_case_plan, change_case)

    views, audits = {}, {}
    for role in ("internal-review", "supplier-export"):
        view, audit = build_view(workspace, role)
        views[role] = view
        audits[role] = audit

    manifest = generate_package(
        workspace, inspection, validation.to_dict(), traceability, impact,
        views, audits, out_dir / "package", created_utc,
    )
    verification = verify_package(out_dir / "package")
    return {
        "supplier_environment": supplier.environment_id,
        "configuration_id": supplier.configuration_id,
        "stages": {
            "inspection": inspection,
            "validation": validation.to_dict(),
            "architecture": architecture,
            "test_case_plan": test_case_plan,
            "traceability": traceability,
            "change_impact": impact,
        },
        "package_id": manifest["package_id"],
        "package_dir": str(out_dir / "package"),
        "package_verification": verification,
        "verdict": "PASS" if validation.verdict == "PASS"
                   and verification.get("verdict") == "PASS" else "FAIL",
        "limitations": [
            "Synthetic supplier environment; not an actual supplier export.",
            "Derived architecture/test-case records are labelled by provenance.",
            "Independent organizational adoption remains a separate gate.",
        ],
    }


def run_recipient_pipeline(package_dir: Path, recipient: RecipientEnvironment, *,
                           decided_utc: str) -> dict:
    """Verify a received package in the recipient environment and record a decision.

    Checks integrity, origin and declared scope against the recipient's own
    configuration (ZARC-ENG-006) and records the recipient decision separately
    from every source verdict (ZARC-ENG-009). The package is read-only input;
    nothing is written into it and no acceptance is inferred from checks.
    """
    package_dir = Path(package_dir).resolve()
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"check": name, "status": "PASS" if passed else "FAIL", "detail": detail})

    verification = verify_package(package_dir)
    check("package_integrity", verification.get("verdict") == "PASS",
          f"integrity verdict {verification.get('verdict')}")

    def load_package_document(path: Path) -> dict:
        # A malformed supplier file is a refused package, not a crash: verify_package
        # already recorded the integrity failure upstream, so an unreadable document
        # degrades to {} here and the decision record stays REJECTED.
        if not path.is_file():
            return {}
        try:
            document = load_json(path)
        except (OSError, ValueError, UnicodeDecodeError):
            return {}
        return document if isinstance(document, dict) else {}

    manifest = load_package_document(package_dir / "manifest.json")

    conformance = load_package_document(package_dir / "artifacts" / "conformance.json")
    conformance_profiles = sorted(conformance.get("profiles", []))
    scope_profile = manifest.get("scope", {}).get("profile")
    disclosure = manifest.get("scope", {}).get("disclosure", "")
    package_configuration = manifest.get("configuration_id", "")

    check("declared_scope_accepted",
          bool(scope_profile) and scope_profile in recipient.accepted_profiles
          and (not conformance_profiles or set(conformance_profiles) <= set(recipient.accepted_profiles)),
          f"package declares {scope_profile!r}/{conformance_profiles}; "
          f"recipient accepts {sorted(recipient.accepted_profiles)}")
    check("disclosure_within_ceiling",
          disclosure in DISCLOSURE_ORDER
          and DISCLOSURE_ORDER.index(disclosure) <= DISCLOSURE_ORDER.index(recipient.max_disclosure),
          f"package disclosure {disclosure!r}, ceiling {recipient.max_disclosure!r}")
    check("configuration_separation",
          bool(package_configuration) and package_configuration != recipient.configuration_id,
          "recipient verifies the supplier configuration; it never merges identities")

    source_verdicts_preserved = verification.get("verdict") == "PASS"
    accepted = all(item["status"] == "PASS" for item in checks)
    decision = {
        "decision_id": f"DEC-{recipient.environment_id}-{sha256_object(manifest)[:12].upper()}"
        if manifest else f"DEC-{recipient.environment_id}-NO-MANIFEST",
        "package_id": manifest.get("package_id", ""),
        "recipient_environment": recipient.environment_id,
        "recipient_organization": recipient.organization,
        "reviewer": dict(recipient.reviewer),
        "state": "ACCEPTED" if accepted else "REJECTED",
        "scope": f"package {manifest.get('package_id', '<unknown>')} under recipient configuration "
                 f"{recipient.configuration_id}",
        "decided_utc": decided_utc,
        "source_verdicts_modified": False,
        "source_verdicts_preserved": source_verdicts_preserved,
    }

    revalidation = []
    impact_document = load_package_document(package_dir / "artifacts" / "impact.json")
    for row in impact_document.get("requirements", []):
        if row.get("status") in {"AFFECTED", "UNRESOLVED"}:
            revalidation.append({
                "requirement_id": row["requirement_id"],
                "status": row["status"],
                "design_ids": sorted(row.get("design_ids", [])),
                "verification_ids": sorted(row.get("verification_ids", [])),
                "reasons": sorted(row.get("reasons", [])),
            })

    return {
        "recipient_environment": recipient.environment_id,
        "checks": checks,
        "decision": decision,
        "revalidation_plan": revalidation,
        "verdict": "PASS" if accepted else "FAIL",
        "limitations": [
            "Reviewer identity and declared independence are recorded, not verified.",
            "Cross-configuration evidence reuse is not authorized by this check.",
            "ACCEPTED records synthetic agreement to this scope only; no product or adoption claim.",
        ],
    }