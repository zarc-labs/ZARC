"""Semantic configuration validation for the H0 workspace."""

from __future__ import annotations

from dataclasses import dataclass, field

from .serialization import canonical_bytes
from .model import LoadedWorkspace, change_signature, compute_observed_changes
from .provenance import assess_provenance
from .trace_integrity import assess_trace_integrity

_VISIBILITIES = {"public", "contract", "restricted"}
_RESULT_STATES = {"PASS", "FAIL", "SKIPPED", "UNAVAILABLE", "PARTIAL"}
_EVIDENCE_CLASSES = {"SUPPLIER_RECORD", "SYNTHETIC_HOST", "SIL", "HIL", "PHYSICAL", "INDEPENDENT"}


@dataclass
class ValidationResult:
    errors: list[dict] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    section_error_count: int = 0

    def error(self, code: str, message: str, location: str = "") -> None:
        self.errors.append({"code": code, "message": message, "location": location})

    def warn(self, code: str, message: str, location: str = "") -> None:
        self.warnings.append({"code": code, "message": message, "location": location})

    def begin_section(self) -> None:
        """Mark the start of a validation section.

        check() then records FAIL instead of a caller-supplied PASS whenever
        the section appended errors after this point, so emitted reports never
        mislabel a failed section as PASS (see issue #1369).
        """
        self.section_error_count = len(self.errors)

    def check(self, name: str, status: str, detail: str = "") -> None:
        if status == "PASS" and len(self.errors) > self.section_error_count:
            status = "FAIL"
        self.checks.append({"check": name, "status": status, "detail": detail})

    @property
    def verdict(self) -> str:
        return "FAIL" if self.errors else "PASS"

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "checks": self.checks,
        }


def validate_workspace(workspace: LoadedWorkspace) -> ValidationResult:
    result = ValidationResult()
    for item in workspace.load_errors:
        result.error(item["code"], item["message"], item.get("location", ""))
    if not workspace.data_by_role:
        return result

    result.begin_section()
    _check_configuration(workspace, result)
    result.begin_section()
    _check_sources(workspace, result)
    result.begin_section()
    _check_inventories(workspace, result)
    if not workspace.load_errors:
        result.begin_section()
        provenance = assess_provenance(workspace.manifest, workspace.role("inventory"))
        for finding in provenance["errors"]:
            result.error(finding["code"], "declared provenance could not be resolved", finding["location"])
        result.check("accountable_provenance", provenance["verdict"],
                     f"{len(provenance['records'])} resolved fact origins")
    result.begin_section()
    _check_need_requirement_links(workspace, result)
    result.begin_section()
    _check_design_and_verification_links(workspace, result)
    result.begin_section()
    _check_evidence(workspace, result)
    if not workspace.load_errors:
        result.begin_section()
        findings = assess_trace_integrity(workspace)
        for finding in findings:
            result.error(finding["code"], "structural trace inconsistency",
                         f"{finding['kind']}:{finding['identity']}:{finding['target']}")
        result.check("reciprocal_trace_integrity", "FAIL" if findings else "PASS",
                     f"{len(findings)} structural findings")
    result.begin_section()
    _check_conformance(workspace, result)
    result.begin_section()
    _check_change_declaration(workspace, result)
    result.begin_section()
    _check_permissions(workspace, result)
    return result


def _workspace_config(workspace: LoadedWorkspace) -> str:
    return str(workspace.manifest.get("configuration_id", ""))


def _check_configuration(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    config = _workspace_config(workspace)
    if not config:
        result.error("CONFIGURATION_MISSING", "workspace configuration_id is empty", "workspace.json")
        return
    records = []
    for role in ("requirements", "design", "verification", "evidence", "conformance"):
        for path, data in workspace.role(role):
            for collection in ("requirements", "designs", "verifications", "evidence"):
                for record in data.get(collection, []):
                    if "configuration_id" in record:
                        records.append((path, record.get("configuration_id")))
            if "configuration_id" in data:
                records.append((path, data.get("configuration_id")))
    mismatches = [(path, value) for path, value in records if value != config]
    for path, value in mismatches:
        result.error(
            "CONFIGURATION_MISMATCH",
            f"configuration_id {value!r} does not match workspace configuration {config!r}",
            path,
        )
    result.check("configuration_identity", "PASS" if not mismatches else "FAIL", config)
    if workspace.manifest.get("active_revision") not in workspace.manifest.get("revisions", []):
        result.error(
            "REVISION_INVALID",
            "active_revision is not listed in workspace revisions",
            "workspace.json",
        )
    if workspace.manifest.get("baseline_revision") not in workspace.manifest.get("revisions", []):
        result.error(
            "REVISION_INVALID",
            "baseline_revision is not listed in workspace revisions",
            "workspace.json",
        )


def _check_sources(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    sources = {source.get("source_id"): source for source in workspace.manifest.get("sources", [])}
    if not sources:
        result.error("SOURCE_AUTHORITY_MISSING", "no source authorities are declared", "workspace.json")
    for source_id, source in sources.items():
        for source_field in ("organization", "owner", "revision"):
            if not source.get(source_field):
                result.error(
                    "SOURCE_AUTHORITY_INCOMPLETE",
                    f"source {source_id} is missing {source_field}",
                    "workspace.json",
                )
    result.check("source_authorities", "PASS" if sources else "FAIL", f"{len(sources)} declared")


def _check_inventories(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    schema = workspace.schemas.get("zarc.inventory/1.0.0", {})
    optional_known = set(
        schema.get("properties", {})
        .get("facts", {})
        .get("items", {})
        .get("properties", {})
        .get("optional_status", {})
        .get("x-known-values", [])
    )
    source_ids = {source.get("source_id") for source in workspace.manifest.get("sources", [])}
    revisions = set(workspace.manifest.get("revisions", []))
    all_facts = workspace.facts()
    seen_ids: set[str] = set()
    conflicts: dict[tuple, set] = {}
    items: dict[str, dict] = {}

    for path, inventory in workspace.role("inventory"):
        inventory_revision = inventory.get("revision")
        if inventory_revision not in revisions:
            result.error("REVISION_UNDECLARED", f"inventory revision {inventory_revision!r} is not declared", path)
        for index, item in enumerate(inventory.get("items", [])):
            item_id = item.get("item_id")
            if item_id in items and canonical_bytes(items[item_id]) != canonical_bytes(item):
                result.error(
                    "ITEM_REVISION_CONFLICT",
                    f"item {item_id} changed identity or ownership between revisions",
                    f"{path}:/items/{index}",
                )
            items.setdefault(item_id, item)
        for index, fact in enumerate(inventory.get("facts", [])):
            location = f"{path}:/facts/{index}"
            fact_id = fact.get("fact_id")
            if fact_id in seen_ids:
                result.error("FACT_ID_DUPLICATE", f"duplicate fact id {fact_id}", location)
            seen_ids.add(fact_id)
            if fact.get("revision") != inventory_revision:
                result.error(
                    "FACT_REVISION_MISMATCH",
                    f"fact revision {fact.get('revision')!r} does not match inventory revision {inventory_revision!r}",
                    location,
                )
            if fact.get("authority") not in source_ids:
                result.error(
                    "AUTHORITY_UNKNOWN",
                    f"fact authority {fact.get('authority')!r} is not a declared source",
                    location,
                )
            value_type = fact.get("value_type")
            value = fact.get("value")
            type_ok = (
                (value_type in ("number", "integer") and isinstance(value, (int, float)) and not isinstance(value, bool))
                or (value_type == "string" and isinstance(value, str))
                or (value_type == "boolean" and isinstance(value, bool))
            )
            if not type_ok:
                result.error(
                    "VALUE_TYPE_MISMATCH",
                    f"value {value!r} does not match declared value_type {value_type!r}",
                    location,
                )
            optional_status = fact.get("optional_status")
            if optional_known and optional_status is not None and optional_status not in optional_known:
                result.warn(
                    "UNKNOWN_OPTIONAL_VALUE",
                    f"optional_status {optional_status!r} is not a known value; reported, not refused",
                    location,
                )
            if fact.get("authority_kind") == "derived" and not fact.get("derived_from"):
                result.error("PROVENANCE_INVALID", "derived fact has no derived_from references", location)
            if fact.get("authority_kind") == "source" and fact.get("derived_from"):
                result.error("PROVENANCE_INVALID", "source fact must not declare derived_from", location)
            if fact.get("sensitivity") not in _VISIBILITIES:
                result.error(
                    "VISIBILITY_INVALID",
                    f"sensitivity {fact.get('sensitivity')!r} is not a supported visibility",
                    location,
                )
            key = (fact.get("subject_id"), fact.get("attribute"), fact.get("revision"))
            conflicts.setdefault(key, set()).add(
                (canonical_bytes(value), canonical_bytes(fact.get("unit")))
            )

    fact_ids = {fact.get("fact_id"): fact for fact in all_facts}
    for fact in all_facts:
        for reference in fact.get("derived_from", []) or []:
            if reference not in fact_ids:
                result.error(
                    "PROVENANCE_UNRESOLVED",
                    f"derived_from references unknown fact {reference}",
                    fact.get("_source_file", ""),
                )
        if fact.get("subject_id") not in items:
            result.error(
                "ITEM_UNKNOWN",
                f"fact subject {fact.get('subject_id')!r} is not declared in items",
                fact.get("_source_file", ""),
            )
    for key, values in conflicts.items():
        if len(values) > 1:
            result.error(
                "CONFLICTING_REVISION",
                f"independently revised values conflict at {key[0]}.{key[1]} revision {key[2]}",
                f"{key[0]}.{key[1]}",
            )
    result.check(
        "inventory_identity",
        "FAIL" if any(item["code"] == "FACT_ID_DUPLICATE" for item in result.errors) else "PASS",
    )
    result.check(
        "conflict_detection",
        "FAIL" if any(item["code"] == "CONFLICTING_REVISION" for item in result.errors) else "PASS",
    )


def _check_need_requirement_links(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    needs = {}
    for path, data in workspace.role("needs"):
        for need in data.get("needs", []):
            if need.get("need_id") in needs:
                result.error("NEED_DUPLICATE", f"duplicate need {need.get('need_id')}", path)
            needs[need.get("need_id")] = need
    for path, data in workspace.role("requirements"):
        ids = set()
        for requirement in data.get("requirements", []):
            rid = requirement.get("requirement_id")
            if rid in ids:
                result.error("REQUIREMENT_DUPLICATE", f"duplicate requirement {rid}", path)
            ids.add(rid)
            for need_id in requirement.get("need_ids", []):
                if need_id not in needs:
                    result.error("NEED_UNRESOLVED", f"requirement {rid} references unknown need {need_id}", path)
            if not requirement.get("statement"):
                result.error("REQUIREMENT_INCOMPLETE", f"requirement {rid} has no statement", path)
            if requirement.get("profile") not in workspace.profiles:
                result.error(
                    "PROFILE_UNSUPPORTED",
                    f"requirement {rid} profile {requirement.get('profile')!r} is not supported by the workspace",
                    path,
                )
    result.check("need_requirement_links", "PASS" if needs else "FAIL", f"{len(needs)} needs")


def _check_design_and_verification_links(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    requirements = {
        req.get("requirement_id")
        for _, data in workspace.role("requirements")
        for req in data.get("requirements", [])
    }
    designs: dict[str, dict] = {}
    for path, data in workspace.role("design"):
        for design in data.get("designs", []):
            design_id = design.get("design_id")
            if design_id in designs:
                result.error("DESIGN_DUPLICATE", f"duplicate design {design_id}", path)
            designs[design_id] = design
            for rid in design.get("requirement_ids", []):
                if rid not in requirements:
                    result.error("DESIGN_REQUIREMENT_UNRESOLVED", f"design {design_id} references unknown {rid}", path)
    verifications: dict[str, dict] = {}
    evidence_ids = {
        evidence.get("evidence_id")
        for _, data in workspace.role("evidence")
        for evidence in data.get("evidence", [])
    }
    for path, data in workspace.role("verification"):
        for verification in data.get("verifications", []):
            vid = verification.get("verification_id")
            if vid in verifications:
                result.error("VERIFICATION_DUPLICATE", f"duplicate verification {vid}", path)
            verifications[vid] = verification
            for rid in verification.get("requirement_ids", []):
                if rid not in requirements:
                    result.error("VERIFICATION_REQUIREMENT_UNRESOLVED", f"{vid} references unknown {rid}", path)
            for evidence_id in verification.get("evidence_ids", []):
                if evidence_id not in evidence_ids:
                    result.error("VERIFICATION_EVIDENCE_UNRESOLVED", f"{vid} references unknown evidence {evidence_id}", path)
    referenced_designs = {
        design_id
        for _, data in workspace.role("requirements")
        for req in data.get("requirements", [])
        for design_id in req.get("design_ids", [])
    }
    referenced_verifications = {
        verification_id
        for _, data in workspace.role("requirements")
        for req in data.get("requirements", [])
        for verification_id in req.get("verification_ids", [])
    }
    for design_id in sorted(set(designs) - referenced_designs):
        result.warn("ORPHAN_DESIGN", f"design {design_id} is not referenced by a requirement")
    for vid in sorted(set(verifications) - referenced_verifications):
        result.warn("ORPHAN_VERIFICATION", f"verification {vid} is not referenced by a requirement")
    result.check("design_verification_links", "PASS")


def _check_evidence(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    verifications = {
        verification.get("verification_id")
        for _, data in workspace.role("verification")
        for verification in data.get("verifications", [])
    }
    seen = set()
    referenced = {
        evidence_id
        for _, data in workspace.role("verification")
        for verification in data.get("verifications", [])
        for evidence_id in verification.get("evidence_ids", [])
    }
    for path, data in workspace.role("evidence"):
        for evidence in data.get("evidence", []):
            evidence_id = evidence.get("evidence_id")
            if evidence_id in seen:
                result.error("EVIDENCE_DUPLICATE", f"duplicate evidence {evidence_id}", path)
            seen.add(evidence_id)
            if evidence.get("result_state") not in _RESULT_STATES:
                result.error("EVIDENCE_STATE_INVALID", f"{evidence_id} has invalid result_state", path)
            if evidence.get("evidence_class") not in _EVIDENCE_CLASSES:
                result.error("EVIDENCE_CLASS_INVALID", f"{evidence_id} has invalid evidence_class", path)
            for vid in evidence.get("verification_ids", []):
                if vid not in verifications:
                    result.error("EVIDENCE_VERIFICATION_UNRESOLVED", f"{evidence_id} references unknown {vid}", path)
            digest = evidence.get("artifact_sha256", "")
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                result.error("EVIDENCE_DIGEST_INVALID", f"{evidence_id} has an invalid artifact digest", path)
    for evidence_id in sorted(seen - referenced):
        result.warn("ORPHAN_EVIDENCE", f"evidence {evidence_id} is not referenced by a verification")
    result.check("evidence_records", "PASS", f"{len(seen)} records")


def _check_conformance(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    for path, declaration in workspace.role("conformance"):
        level = declaration.get("level")
        evidence_ids = declaration.get("evidence_ids", [])
        verdicts = declaration.get("verdicts", [])
        if level == "C0":
            if evidence_ids:
                result.error("CONFORMANCE_C0_EVIDENCE", "C0 declaration must not cite evidence identifiers", path)
            if verdicts:
                result.error("CONFORMANCE_C0_VERDICT", "C0 declaration must not assert a verdict", path)
            if declaration.get("disposition") != "DECLARED":
                result.error("CONFORMANCE_C0_DISPOSITION", "C0 disposition must be DECLARED", path)
        elif level in {"C1", "C2", "C3"}:
            if not evidence_ids:
                result.error("CONFORMANCE_EVIDENCE_MISSING", f"{level} declaration has no evidence identifiers", path)
            evidence = {
                item.get("evidence_id"): item
                for _, data in workspace.role("evidence")
                for item in data.get("evidence", [])
            }
            for evidence_id in evidence_ids:
                record = evidence.get(evidence_id)
                if not record:
                    result.error("CONFORMANCE_EVIDENCE_UNRESOLVED", f"unknown evidence {evidence_id}", path)
                elif record.get("result_state") == "FAIL":
                    result.error("CONFORMANCE_EVIDENCE_FAILED", f"evidence {evidence_id} has FAIL state", path)
            if level in {"C2", "C3"}:
                for evidence_id in evidence_ids:
                    record = evidence.get(evidence_id, {})
                    if record.get("evidence_class") not in {"INDEPENDENT", "PHYSICAL"}:
                        result.error(
                            "EVIDENCE_CLASS_UNSUPPORTED",
                            f"{level} cannot be supported by {record.get('evidence_class')} evidence",
                            path,
                        )
            for verdict in verdicts:
                if not verdict.get("evidence_id"):
                    result.error("CONFORMANCE_VERDICT_UNSUPPORTED", "verdict has no evidence identifier", path)
            if declaration.get("configuration_id") != _workspace_config(workspace):
                result.error("CONFORMANCE_CONFIGURATION", "declaration configuration does not match workspace", path)
        else:
            result.error("CONFORMANCE_LEVEL_INVALID", f"unknown conformance level {level!r}", path)
        for deviation in declaration.get("deviations", []):
            if not deviation.get("owner"):
                result.error("DEVIATION_OWNER_MISSING", "deviation has no accountable owner", path)
    result.check("conformance_declaration", "PASS")


def _check_change_declaration(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    changes = [data for _, data in workspace.role("change_request")]
    if not changes:
        return
    change = changes[0]
    if change.get("from_revision") != workspace.manifest.get("baseline_revision"):
        result.error("CHANGE_REVISION_MISMATCH", "change from_revision does not match baseline_revision", "change-request.json")
    if change.get("to_revision") != workspace.manifest.get("active_revision"):
        result.error("CHANGE_REVISION_MISMATCH", "change to_revision does not match active_revision", "change-request.json")
    observed = compute_observed_changes(workspace)
    declared = change.get("changes", [])
    observed_signatures = {change_signature(item) for item in observed}
    declared_signatures = {
        change_signature(
            {
                "subject_id": item.get("subject_id"),
                "attribute": item.get("attribute"),
                "from_value": item.get("from_value"),
                "from_unit": item.get("from_unit"),
                "to_value": item.get("to_value"),
                "to_unit": item.get("to_unit"),
            }
        )
        for item in declared
    }
    missing = observed_signatures - declared_signatures
    extra = declared_signatures - observed_signatures
    if missing or extra:
        result.error(
            "CHANGE_DECLARATION_MISMATCH",
            f"declared change does not match observed inventory change "
            f"(undeclared={len(missing)}, unobserved={len(extra)})",
            "change-request.json",
        )
    result.check(
        "change_declaration",
        "PASS" if not missing and not extra else "FAIL",
        f"{len(observed)} observed change(s)",
    )


def _check_permissions(workspace: LoadedWorkspace, result: ValidationResult) -> None:
    for path, data in workspace.role("permissions"):
        roles = data.get("roles", [])
        names = [role.get("role") for role in roles]
        if len(names) != len(set(names)):
            result.error("PERMISSION_ROLE_DUPLICATE", "permission roles are not unique", path)
        for role in roles:
            for sensitivity in role.get("allowed_sensitivities", []):
                if sensitivity not in _VISIBILITIES:
                    result.error("PERMISSION_VISIBILITY_INVALID", f"unknown visibility {sensitivity}", path)
        for classification in data.get("field_classification", []):
            for key in ("subject_id", "attribute", "sensitivity"):
                if not classification.get(key):
                    result.error("PERMISSION_RULE_INCOMPLETE", f"field rule is missing {key}", path)
    result.check("permission_rules", "PASS")
