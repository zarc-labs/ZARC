"""Structural trace integrity for schema-admitted local engineering records."""
# SPDX-License-Identifier: Apache-2.0


def assess_trace_integrity(workspace):
    """Check identity, reciprocal edges and declared scope, not acceptance."""
    findings = set()

    def flag(code, kind, identity, target=""):
        findings.add((code, kind, identity, target))

    def index(role, collection, identity):
        rows = {}
        for _, document in workspace.role(role):
            for record in document.get(collection, []):
                key = record[identity]
                if key in rows:
                    flag("TRACE_DUPLICATE_ID", role, key)
                else:
                    rows[key] = record
        return rows

    needs = index("needs", "needs", "need_id")
    requirements = index("requirements", "requirements", "requirement_id")
    designs = index("design", "designs", "design_id")
    verifications = index("verification", "verifications", "verification_id")
    evidence = index("evidence", "evidence", "evidence_id")
    declarations = workspace.role("conformance")
    declaration = declarations[0][1] if len(declarations) == 1 else {}
    if len(declarations) != 1:
        flag("TRACE_DECLARATION_CARDINALITY", "workspace", workspace.workspace_id)
    config = workspace.configuration_id
    profiles = set(workspace.profiles)
    declared = set(declaration.get("profiles", []))
    if (declaration.get("configuration_id") != config
            or declaration.get("requirement_set") != workspace.manifest.get("requirement_set")
            or not declared or not declared <= profiles):
        flag("TRACE_DECLARATION_SCOPE", "workspace", workspace.workspace_id)

    used_needs = set()
    for rid, row in requirements.items():
        if row.get("configuration_id") != config:
            flag("TRACE_CONFIGURATION", "requirements", rid)
        if row.get("profile") not in declared or row.get("profile") not in profiles:
            flag("TRACE_PROFILE", "requirements", rid)
        if not str(row.get("owner", "")).strip():
            flag("TRACE_OWNER_MISSING", "requirements", rid)
        for field in ("need_ids", "design_ids", "verification_ids"):
            if not row.get(field):
                flag("TRACE_ALLOCATION_MISSING", "requirements", rid, field)
        for nid in row.get("need_ids", []):
            used_needs.add(nid)
            if nid not in needs:
                flag("TRACE_TARGET_MISSING", "requirements", rid, nid)
    for nid in sorted(needs.keys() - used_needs):
        flag("TRACE_ORPHAN", "needs", nid)

    def edges(left, right, left_role, right_role, forward, reverse):
        for lid, row in left.items():
            for rid in row.get(forward, []):
                if rid not in right:
                    flag("TRACE_TARGET_MISSING", left_role, lid, rid)
                elif lid not in right[rid].get(reverse, []):
                    flag("TRACE_REVERSE_MISSING", left_role, lid, rid)
        for rid, row in right.items():
            if not row.get(reverse):
                flag("TRACE_ORPHAN", right_role, rid)
            for lid in row.get(reverse, []):
                if lid not in left:
                    flag("TRACE_TARGET_MISSING", right_role, rid, lid)
                elif rid not in left[lid].get(forward, []):
                    flag("TRACE_REVERSE_MISSING", right_role, rid, lid)

    edges(requirements, designs, "requirements", "design", "design_ids", "requirement_ids")
    edges(requirements, verifications, "requirements", "verification", "verification_ids", "requirement_ids")
    edges(verifications, evidence, "verification", "evidence", "evidence_ids", "verification_ids")
    for vid, row in verifications.items():
        if row.get("configuration_id") != config:
            flag("TRACE_CONFIGURATION", "verification", vid)
    for eid, row in evidence.items():
        scope = row.get("scope", {})
        if row.get("configuration_id") != config or scope.get("configuration_id") != config:
            flag("TRACE_CONFIGURATION", "evidence", eid)
        allocated = {rid for vid in row.get("verification_ids", [])
                     for rid in verifications.get(vid, {}).get("requirement_ids", [])}
        scoped = set(scope.get("requirement_ids", []))
        if not scoped or not scoped <= allocated or not scoped <= requirements.keys():
            flag("TRACE_EVIDENCE_SCOPE", "evidence", eid)
        for vid in row.get("verification_ids", []):
            if vid in verifications and not scoped.intersection(verifications[vid].get("requirement_ids", [])):
                flag("TRACE_EVIDENCE_SCOPE", "evidence", eid, vid)
    for eid in declaration.get("evidence_ids", []):
        if eid not in evidence:
            flag("TRACE_TARGET_MISSING", "conformance", declaration.get("declaration_id", ""), eid)
    # Any structural defect blocks overall closure, even when it cannot be
    # attributed to one row. Retain the identity-level findings for repair.
    return [{"code": code, "kind": kind, "identity": identity, "target": target}
            for code, kind, identity, target in sorted(findings)]
