"""Requirement-to-need-to-design-to-verification-to-evidence traceability."""

from __future__ import annotations

from .model import LoadedWorkspace
from .trace_integrity import assess_trace_integrity


def build_trace(workspace: LoadedWorkspace) -> dict:
    needs = {
        need.get("need_id"): need
        for _, data in workspace.role("needs")
        for need in data.get("needs", [])
    }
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
    declarations = workspace.role("conformance")
    declaration = declarations[0][1] if len(declarations) == 1 else {}
    integrity = (assess_trace_integrity(workspace) if not workspace.load_errors else
                 [{"code": "TRACE_INPUT_INVALID", "kind": "workspace",
                   "identity": workspace.workspace_id, "target": ""}])
    declared_profiles = set(declaration.get("profiles", []))

    rows = []
    referenced_designs: set[str] = set()
    referenced_verifications: set[str] = set()
    referenced_evidence: set[str] = set()
    unresolved = 0

    for requirement in requirements:
        rid = requirement.get("requirement_id")
        blockers: list[str] = []
        need_refs = requirement.get("need_ids", [])
        design_refs = requirement.get("design_ids", [])
        verification_refs = requirement.get("verification_ids", [])
        referenced_designs.update(design_refs)
        referenced_verifications.update(verification_refs)

        missing_needs = [need_id for need_id in need_refs if need_id not in needs]
        missing_designs = [design_id for design_id in design_refs if design_id not in designs]
        missing_verifications = [
            verification_id for verification_id in verification_refs if verification_id not in verifications
        ]
        if missing_needs:
            blockers.append(f"NEED_UNRESOLVED:{','.join(missing_needs)}")
        if missing_designs:
            blockers.append(f"DESIGN_UNRESOLVED:{','.join(missing_designs)}")
        if missing_verifications:
            blockers.append(f"VERIFICATION_UNRESOLVED:{','.join(missing_verifications)}")

        evidence_ids: list[str] = []
        evidence_states: list[str] = []
        for verification_id in verification_refs:
            verification = verifications.get(verification_id, {})
            if verification.get("applicability") == "UNKNOWN":
                blockers.append(f"APPLICABILITY_UNKNOWN:{verification_id}")
            elif verification.get("applicability") == "NOT_APPLICABLE":
                blockers.append(f"APPLICABILITY_NOT_APPLICABLE:{verification_id}")
            for evidence_id in verification.get("evidence_ids", []):
                evidence_ids.append(evidence_id)
                referenced_evidence.add(evidence_id)
                record = evidence.get(evidence_id)
                if record is None:
                    evidence_states.append("MISSING")
                    blockers.append(f"EVIDENCE_UNRESOLVED:{evidence_id}")
                elif rid not in record.get("scope", {}).get("requirement_ids", []):
                    evidence_states.append("OUT_OF_SCOPE")
                    blockers.append(f"EVIDENCE_OUT_OF_SCOPE:{evidence_id}")
                elif record.get("invalidated"):
                    evidence_states.append("INVALIDATED")
                    blockers.append(f"EVIDENCE_INVALIDATED:{evidence_id}")
                elif record.get("result_state") != "PASS":
                    evidence_states.append(str(record.get("result_state")))
                    blockers.append(f"EVIDENCE_NOT_PASS:{evidence_id}")
                else:
                    evidence_states.append("PASS")
            if not verification.get("evidence_ids"):
                evidence_states.append("MISSING")
                blockers.append(f"EVIDENCE_MISSING:{verification_id}")

        if requirement.get("profile") not in declared_profiles:
            blockers.append(f"PROFILE_UNDECLARED:{requirement.get('profile')}")

        status = "UNRESOLVED" if blockers else "TRACEABLE"
        if blockers:
            unresolved += 1
        rows.append(
            {
                "requirement_id": rid,
                "profile": requirement.get("profile"),
                "need_ids": need_refs,
                "design_ids": design_refs,
                "verification_ids": verification_refs,
                "evidence_ids": evidence_ids,
                "evidence_states": sorted(set(evidence_states)),
                "links_complete": not (missing_needs or missing_designs or missing_verifications),
                "status": status,
                "blockers": blockers,
            }
        )

    orphans = {
        "designs": sorted(set(designs) - referenced_designs),
        "verifications": sorted(set(verifications) - referenced_verifications),
        "evidence": sorted(set(evidence) - referenced_evidence),
    }
    return {
        # The structural join has an outcome; a verdict would read as a verification
        # result on a record that carries none, and this artifact ships in the package.
        "closure": "BLOCKED" if unresolved or integrity else "STRUCTURALLY_COMPLETE",
        "integrity_findings": integrity,
        "acceptance_state": "NOT RUN",
        "counts": {
            "requirements": len(rows),
            "traceable": len(rows) - unresolved,
            "unresolved": unresolved,
            "needs": len(needs),
            "designs": len(designs),
            "verifications": len(verifications),
            "evidence": len(evidence),
        },
        "conformance": {
            "declaration_id": declaration.get("declaration_id"),
            "level": declaration.get("level"),
            "declared_profiles": sorted(declared_profiles),
            "requirement_set": declaration.get("requirement_set"),
            "claims_evidence": bool(declaration.get("evidence_ids")),
        },
        "orphans": orphans,
        "requirements": rows,
    }
