"""H0-03: controlled-change impact assessment without rewriting source verdicts."""

from __future__ import annotations

from .model import LoadedWorkspace, change_signature, compute_observed_changes, fact_key


def assess_impact(workspace: LoadedWorkspace, case: dict | None = None) -> dict:
    case = case or {}
    change_document = workspace.one("change_request")
    observed = compute_observed_changes(workspace)
    declared = change_document.get("changes", [])
    observed_signatures = {change_signature(item) for item in observed}
    declared_signatures = {change_signature(item) for item in declared}
    declaration_matches = observed_signatures == declared_signatures
    changed_keys = {fact_key(change) for change in observed}
    old_keys = {fact_key(fact) for fact in workspace.facts_by_revision(workspace.manifest.get("baseline_revision"))}
    new_keys = {fact_key(fact) for fact in workspace.facts_by_revision(workspace.manifest.get("active_revision"))}
    known_keys = old_keys | new_keys

    requirements = [
        requirement
        for _, data in workspace.role("requirements")
        for requirement in data.get("requirements", [])
    ]
    designs = {
        design.get("design_id"): design
        for _, data in workspace.role("design")
        for design in data.get("designs", [])
    }
    verifications = {
        verification.get("verification_id"): verification
        for _, data in workspace.role("verification")
        for verification in data.get("verifications", [])
    }
    evidence = {
        item.get("evidence_id"): item
        for _, data in workspace.role("evidence")
        for item in data.get("evidence", [])
    }

    verification_status: dict[str, dict] = {}
    for verification_id, verification in verifications.items():
        dependencies = set(verification.get("depends_on", []))
        evidence_ids = list(verification.get("evidence_ids", []))
        reasons: list[str] = []
        status = "UNAFFECTED"
        if verification.get("applicability") not in {"KNOWN", "NOT_APPLICABLE"}:
            status = "UNRESOLVED"
            reasons.append("APPLICABILITY_UNKNOWN")
        elif verification.get("applicability") == "NOT_APPLICABLE":
            status = "UNRESOLVED"
            reasons.append("APPLICABILITY_NOT_APPLICABLE")
        elif not dependencies:
            status = "UNRESOLVED"
            reasons.append("NO_DEPENDENCY_DECLARED")
        elif dependencies - known_keys:
            status = "UNRESOLVED"
            reasons.append("DEPENDENCY_UNKNOWN")
        elif not evidence_ids:
            status = "UNRESOLVED"
            reasons.append("MISSING_EVIDENCE")
        elif any(evidence_id not in evidence for evidence_id in evidence_ids):
            status = "UNRESOLVED"
            reasons.append("MISSING_EVIDENCE")
        elif any(evidence[evidence_id].get("invalidated") for evidence_id in evidence_ids if evidence_id in evidence):
            status = "UNRESOLVED"
            reasons.append("INVALIDATED_EVIDENCE")
        elif dependencies & changed_keys:
            status = "AFFECTED"
            reasons.append("DEPENDS_ON_CHANGED_FACT")
        verification_status[verification_id] = {
            "verification_id": verification_id,
            "requirement_ids": verification.get("requirement_ids", []),
            "status": status,
            "reasons": reasons,
            "changed_dependencies": sorted(dependencies & changed_keys),
            "evidence_ids": evidence_ids,
        }

    requirement_status: dict[str, dict] = {}
    for requirement in requirements:
        rid = requirement.get("requirement_id")
        linked = [
            verification_status[verification_id]
            for verification_id in requirement.get("verification_ids", [])
            if verification_id in verification_status
        ]
        if not linked or len(linked) != len(requirement.get("verification_ids", [])):
            status, reasons = "UNRESOLVED", ["NO_VERIFICATION_LINK"]
        elif any(item["status"] == "UNRESOLVED" for item in linked):
            status = "UNRESOLVED"
            reasons = [reason for item in linked for reason in item["reasons"]]
        elif any(item["status"] == "AFFECTED" for item in linked):
            status = "AFFECTED"
            reasons = ["DEPENDS_ON_CHANGED_FACT"]
        else:
            status, reasons = "UNAFFECTED", []
        design_ids = requirement.get("design_ids", [])
        requirement_status[rid] = {
            "requirement_id": rid,
            "status": status,
            "reasons": sorted(set(reasons)),
            "design_ids": design_ids,
            "design_status": "AFFECTED" if status == "AFFECTED" else status,
            "verification_ids": requirement.get("verification_ids", []),
        }

    # Evidence may be referenced by several checks. Retention cannot depend
    # on the traversal order: any changed dependency invalidates the item,
    # and any unresolved applicability prevents otherwise eligible retention.
    evidence_status: list[dict] = []
    references: dict[str, list[dict]] = {}
    for item in verification_status.values():
        for evidence_id in item["evidence_ids"]:
            references.setdefault(evidence_id, []).append(item)
    for evidence_id, items in sorted(references.items()):
        record = evidence.get(evidence_id)
        affected = sorted((item for item in items if item["status"] == "AFFECTED"),
                          key=lambda item: item["verification_id"])
        unresolved = sorted((item for item in items if item["status"] == "UNRESOLVED"),
                            key=lambda item: item["verification_id"])
        chosen = min(items, key=lambda item: item["verification_id"])
        if record is None:
            state, reason = "HELD", "MISSING_EVIDENCE"
        elif record.get("invalidated"):
            state, reason = "HELD", "INVALIDATED_EVIDENCE"
        elif affected:
            chosen = affected[0]
            state, reason = "INVALIDATED", "DEPENDS_ON_CHANGED_FACT"
        elif unresolved:
            chosen = unresolved[0]
            state, reason = "HELD", chosen["reasons"][0] if chosen["reasons"] else "UNRESOLVED"
        elif record.get("result_state") != "PASS":
            state, reason = "HELD", "SOURCE_RESULT_NOT_PASS"
        else:
            state, reason = "RETAINED", ""
        evidence_status.append({
            "evidence_id": evidence_id,
            "verification_id": chosen["verification_id"],
            "state": state,
            "reason": reason,
            "source_verdict": record.get("source_verdict") if record else None,
            "source_verdict_unchanged": True,
            "artifact_sha256": record.get("artifact_sha256") if record else None,
            "identity_preserved": record is not None,
        })

    affected_requirements = sorted(
        rid for rid, item in requirement_status.items() if item["status"] == "AFFECTED"
    )
    unaffected_requirements = sorted(
        rid for rid, item in requirement_status.items() if item["status"] == "UNAFFECTED"
    )
    unresolved_requirements = sorted(
        rid for rid, item in requirement_status.items() if item["status"] == "UNRESOLVED"
    )
    invalidated_evidence = sorted(item["evidence_id"] for item in evidence_status if item["state"] == "INVALIDATED")
    preserved_evidence = sorted(item["evidence_id"] for item in evidence_status if item["state"] == "RETAINED")
    held_evidence = sorted(item["evidence_id"] for item in evidence_status if item["state"] == "HELD")

    affected_designs = sorted(
        {
            design_id
            for rid in affected_requirements
            for design_id in requirement_status[rid]["design_ids"]
            if design_id in designs
        }
    )
    affected_verifications = sorted(
        verification_id
        for verification_id, item in verification_status.items()
        if item["status"] == "AFFECTED"
    )

    expected = {
        "affected": case.get("expected_affected"),
        "unaffected": case.get("expected_unaffected"),
        "unresolved": case.get("expected_unresolved"),
        "invalidated_evidence": case.get("expected_invalidated_evidence"),
        "preserved_evidence": case.get("expected_preserved_evidence"),
        "held_evidence": case.get("expected_held_evidence"),
    }
    actual = {
        "affected": affected_requirements,
        "unaffected": unaffected_requirements,
        "unresolved": unresolved_requirements,
        "invalidated_evidence": invalidated_evidence,
        "preserved_evidence": preserved_evidence,
        "held_evidence": held_evidence,
    }
    differences = []
    for key, expected_values in expected.items():
        if expected_values is None:
            continue
        if sorted(expected_values) != actual[key]:
            differences.append(
                f"{key}: expected {sorted(expected_values)!r}, got {actual[key]!r}"
            )
    oracle_match = not differences if any(value is not None for value in expected.values()) else None

    has_declaration_mismatch = not declaration_matches
    verdict = "PASS"
    if has_declaration_mismatch or oracle_match is False:
        verdict = "FAIL"

    return {
        "verdict": verdict,
        "change_id": change_document.get("change_id"),
        "from_revision": change_document.get("from_revision"),
        "to_revision": change_document.get("to_revision"),
        "changed_attributes": sorted(changed_keys),
        "observed_changes": observed,
        "declared_changes": declared,
        "declaration_matches": declaration_matches,
        "affected_requirements": affected_requirements,
        "unaffected_requirements": unaffected_requirements,
        "unresolved_requirements": unresolved_requirements,
        "affected_designs": affected_designs,
        "affected_verifications": affected_verifications,
        "invalidated_evidence": invalidated_evidence,
        "preserved_evidence": preserved_evidence,
        "held_evidence": held_evidence,
        "requirements": [requirement_status[rid] for rid in sorted(requirement_status)],
        "verifications": [verification_status[vid] for vid in sorted(verification_status)],
        "evidence": sorted(evidence_status, key=lambda item: item["evidence_id"]),
        "decisions": [
            {
                "evidence_id": item["evidence_id"],
                "recipient_decision": "NOT_RECORDED",
                "source_verdict_unchanged": True,
                "scope": item["artifact_sha256"],
            }
            for item in sorted(evidence_status, key=lambda item: item["evidence_id"])
        ],
        "acceptance_gate": "BLOCKED" if unresolved_requirements else "NOT RUN",
        "regression_selection": {
            "mandatory_verifications": sorted(verifications),
            "selected_affected": affected_verifications,
            "unresolved": sorted(
                verification_id
                for verification_id, item in verification_status.items()
                if item["status"] == "UNRESOLVED"
            ),
            "reduction_allowed": False,
            "approval_required": True,
        },
        "oracle_match": oracle_match,
        "oracle_differences": differences,
    }
