"""Build forward and reverse trace indexes from controlled records and candidate links."""
# SPDX-License-Identifier: Apache-2.0
from collections import defaultdict


def build_trace(register, needs, requirements, clauses, verification):
    """Report links and unresolved entries, never infer execution or acceptance."""
    rows = register["rows"]
    indexed = {row["id"]: row for row in rows}
    if (len(indexed) != len(rows) or set(requirements) & set(clauses)
            or set(indexed) != set(requirements) | set(clauses)
            or set(verification) != set(requirements)):
        raise ValueError("controlled and implementation trace identities differ")
    reserved = [row["Verification_ID"] for row in verification.values()]
    if any(not value for value in reserved) or len(reserved) != len(set(reserved)):
        raise ValueError("duplicate or empty verification identity")
    reverse = {key: defaultdict(set) for key in (
        "needs", "components", "interfaces", "design_paths", "source_paths",
        "test_paths", "unit_tests", "verification_ids", "native_symbols",
        "adrs", "owners", "profiles", "clauses", "scopes", "gates",
        "primary_workflows", "workflow_paths", "verification_methods",
        "parent_need_context", "parent_verification_context",
        "parent_owner_context", "parent_profile_context")}
    # Discovery links are traceable without promoting them to source/test implementation.
    discovery = {}
    for entry in register.get("discovery_only", []):
        rid = entry["id"]
        if rid not in indexed or rid in discovery or (indexed[rid]["candidate"] or {}).get("additional_links"):
            raise ValueError("invalid discovery-only identity: " + rid)
        discovery[rid] = entry
    for key in ("discovery_source_paths", "discovery_test_paths", "discovery_design_paths", "discovery_workflows"):
        reverse[key] = defaultdict(set)
    workflow_reverse = defaultdict(set)
    forward = []
    without_selectors = []
    without_candidate = []
    need_ids = {}
    for rid, source in requirements.items():
        ids = source["Stakeholder_needs"].split(";")
        if (not ids or len(ids) != len(set(ids)) or ids[0] != source["Parent"]
                or not set(ids) <= set(needs)):
            raise ValueError("invalid stakeholder need trace: " + rid)
        need_ids[rid] = ids
        ver = verification[rid]
        if (ver["Method"] != source["Verification_method"]
                or ver["Evidence"] != "NOT RUN" or source["Evidence"] != "NOT RUN"):
            raise ValueError("verification plan or evidence drift: " + rid)
        if ver["Verification_ID"] != "V-" + rid:
            raise ValueError("verification identity convention drift: " + rid)
    for rid, item in indexed.items():
        is_clause = rid in clauses
        source = clauses[rid] if is_clause else requirements[rid]
        parent = source["Parent_ID"] if is_clause else ""
        if ((is_clause and parent not in requirements)
                or item["kind"] != ("clause" if is_clause else "requirement")
                or item["parent_id"] != parent
                or item["scope"] != source["Scope"]
                or item["requirement"] != source["Requirement"]
                or item["acceptance_criteria"] != source["Acceptance"]
                or item["acceptance"] != "NOT RUN"):
            raise ValueError("controlled row or clause context drift: " + rid)
        if item["gate"] != source.get("Gate", ""):
            raise ValueError("controlled gate drift: " + rid)
        if not is_clause and item["verification_strategy"] != verification[rid]["Method"]:
            raise ValueError("controlled verification method drift: " + rid)
        parent_source = requirements[parent] if is_clause else source
        direct_needs = [] if is_clause else need_ids[rid]
        parent_need_context = need_ids[parent] if is_clause else []
        candidate = item["candidate"] or {}
        link = candidate.get("additional_links", {})
        design_paths = sorted({p for p in (candidate.get("design"), link.get("design")) if p})
        unit_tests = link.get("unit_test_ids", [])
        workflow_refs = link.get("workflow_test_refs", [])
        row = {
            "id": rid, "kind": item["kind"], "parent_id": parent,
            "stakeholder_needs": direct_needs, "parent_need_context": parent_need_context,
            "owner": source.get("Owner"), "parent_owner_context": parent_source["Owner"] if is_clause else None,
            "profile": source.get("Profile"), "parent_profile_context": parent_source["Profile"] if is_clause else None,
            "scope": item["scope"], "gate": item["gate"],
            "requirement": item["requirement"], "acceptance_criteria": item["acceptance_criteria"],
            "component": item["component"], "interfaces": item["interfaces"], "adrs": item["adrs"],
            "verification_id": None if is_clause else verification[rid]["Verification_ID"],
            "parent_verification_context": verification[parent]["Verification_ID"] if is_clause else None,
            "verification_method": item["verification_strategy"],
            "design_paths": design_paths, "source_paths": candidate.get("paths", []),
            "test_paths": link.get("test_paths", []), "unit_tests": unit_tests,
            "workflow": link.get("workflow"), "workflow_test_refs": workflow_refs,
            "native_source_anchors": link.get("native_source_anchors", []),
            "candidate_scope": link.get("scope", candidate.get("scope")),
            "candidate_reference": candidate.get("test_reference"),
            "discovery_only": discovery.get(rid),
            "test_link_state": "SELECTOR LINKED" if unit_tests or workflow_refs else "NOT LINKED",
            "execution": "NOT JOINED", "acceptance": "NOT RUN",
        }
        forward.append(row)
        if not candidate:
            without_candidate.append(rid)
        if not unit_tests and not workflow_refs:
            without_selectors.append(rid)
        for key in ("interfaces", "adrs", "design_paths", "source_paths", "test_paths", "unit_tests"):
            for value in row[key]:
                reverse[key][value].add(rid)
        for key, value in (("owners", row["owner"]), ("profiles", row["profile"])):
            if value:
                reverse[key][value].add(rid)
        for key, value in (("scopes", row["scope"]), ("gates", row["gate"]),
                           ("verification_methods", row["verification_method"]),
                           ("primary_workflows", row["workflow"])):
            if value:
                reverse[key][value].add(rid)
        if row["workflow"]:
            reverse["workflow_paths"][row["workflow"]].add(rid)
        if is_clause:
            reverse["clauses"][parent].add(rid)
            for need in row["parent_need_context"]:
                reverse["parent_need_context"][need].add(rid)
            for key in ("parent_verification_context", "parent_owner_context", "parent_profile_context"):
                if row[key]:
                    reverse[key][row[key]].add(rid)
        if rid in discovery:
            entry = discovery[rid]
            for key, values in (
                ("discovery_source_paths", entry["source_paths"]),
                ("discovery_test_paths", entry["test_paths"]),
                ("discovery_design_paths", [entry["design"]]),
                ("discovery_workflows", [entry["candidate_link"]["workflow"]]
                 if entry["candidate_link"]["workflow"] else []),
            ):
                for value in values:
                    reverse[key][value].add(rid)
            for ref in entry["candidate_link"].get("workflow_test_refs", []):
                reverse["discovery_workflows"][ref.get("workflow", entry["candidate_link"]["workflow"])].add(rid)
        for anchor in row["native_source_anchors"]:
            reverse["native_symbols"][anchor["path"] + "::" + anchor["symbol"]].add(rid)
        if row["component"] != "-":
            reverse["components"][row["component"]].add(rid)
        for value in direct_needs:
            reverse["needs"][value].add(rid)
        if row["verification_id"]:
            reverse["verification_ids"][row["verification_id"]].add(rid)
        for ref in workflow_refs:
            workflow = ref.get("workflow", row["workflow"])
            if not workflow:
                raise ValueError("workflow selector without workflow: " + rid)
            reverse["workflow_paths"][workflow].add(rid)
            workflow_reverse[(workflow, ref["job"], ref["test_path"], ref["selector"])].add(rid)
    for need in needs:
        reverse["needs"][need]
    return {
        "schema": "zarc.bidirectional-trace/1",
        "source_commit": register["source_commit"],
        "requirements_manifest_sha256": register["requirements_manifest_sha256"],
        "rows": forward,
        "reverse": {key: {value: sorted(ids) for value, ids in sorted(index.items())}
                    for key, index in reverse.items()},
        "workflow_reverse": [{"workflow": key[0], "job": key[1], "test_path": key[2],
                              "selector": key[3], "requirement_ids": sorted(ids)}
                             for key, ids in sorted(workflow_reverse.items())],
        "without_candidate": sorted(without_candidate),
        "without_test_selectors": sorted(without_selectors),
        "needs_without_requirements": sorted(n for n, ids in reverse["needs"].items() if not ids),
        "limitations": [
            "Candidate references identify partial design and implementation, not verified coverage.",
            "Clause parent context is not a direct stakeholder need, verification or acceptance link.",
            "Ownership, profile, ADR and parent-clause indexes describe relationships, not approvals.",
            "Reserved verification identities do not identify executed evidence.",
            "Execution outcomes, applicable configuration and independent approval remain separate.",
        ],
        "acceptance": "NOT RUN",
    }
