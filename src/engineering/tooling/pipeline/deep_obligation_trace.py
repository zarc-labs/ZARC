"""Derive the complete revision-bound obligation trace and explicit gap ledger."""
# SPDX-License-Identifier: MIT
import re
from collections import Counter, defaultdict

_ADR_PATH = re.compile(r"docs/architecture/5\.0\.0/adr/(ADR-[0-9]{4})-[^/]+\.md$")


def _refs(value):
    """Normalized semicolon references, matching the controlled allocation form."""
    return [item.strip() for item in value.split(";") if item.strip() and item.strip() != "-"]


def audit(trace, allocations, blobs, reviews, completion=None, withdrawn=()):
    """No new normative source: derive planned work IDs and preserve missing evidence."""
    withdrawn = set(withdrawn)
    rows = trace["rows"]
    # The incoming trace is an interface, not a trusted intermediate: its schema and
    # revision identity are established here rather than assumed.
    if (trace.get("schema") != "zarc.bidirectional-trace/1"
            or not re.fullmatch(r"[a-f0-9]{40}", trace.get("source_commit") or "")
            or not re.fullmatch(r"[a-f0-9]{64}", trace.get("requirements_manifest_sha256") or "")
            or trace.get("acceptance") != "NOT RUN"
            or not isinstance(rows, list) or not rows):
        raise ValueError("invalid bidirectional trace schema or revision identity")
    # ADR identities are indexed once instead of scanning every blob per reference.
    adrs = defaultdict(list)
    for path in blobs:
        match = _ADR_PATH.match(path)
        if match:
            adrs[match.group(1)].append(path)
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or ids != set(allocations):
        raise ValueError("deep trace allocation inventory mismatch")
    if not set(reviews) <= ids:
        raise ValueError("unknown technical review")
    executed = {}
    if completion is not None:
        if (completion["schema"] != "zarc.completion-inventory/1"
                or completion["source_commit"] != trace["source_commit"]
                or completion["requirements_manifest_sha256"] != trace["requirements_manifest_sha256"]
                or completion["acceptance"] != "NOT RUN"):
            raise ValueError("execution identity mismatch")
        executed = {row["requirement_id"]: row for row in completion["rows"]}
        if len(executed) != len(completion["rows"]) or set(executed) != ids:
            raise ValueError("execution obligation inventory mismatch")
    reverse = defaultdict(lambda: defaultdict(set))
    output, gaps, plan_ids = [], Counter(), set()
    for row in rows:
        rid = row["id"]
        allocation = allocations[rid]
        clause = row["kind"] == "clause"
        # This is an engineering work-item ID, not a new SRS verification ID.
        planned = "PLAN-" + rid if clause else row["verification_id"]
        if not planned or planned in plan_ids:
            raise ValueError("duplicate or missing planned verification identity")
        plan_ids.add(planned)
        if allocation["Component_ID"] != row["component"] or allocation["Scope"] != row["scope"]:
            raise ValueError("architecture component or scope drift: " + rid)
        if (sorted(_refs(allocation["Interface_IDs"])) != sorted(row["interfaces"])
                or sorted(_refs(allocation["ADR_IDs"])) != sorted(row["adrs"])):
            raise ValueError("architecture interface or ADR drift: " + rid)
        if clause and allocation["Parent_ID"] != row["parent_id"]:
            raise ValueError("architecture clause parent mismatch")
        for field in ("Capability_ID", "Subsystem", "Disposition", "Evidence_Plan"):
            if not allocation.get(field):
                raise ValueError("missing architecture trace field")
        adr_paths = []
        for adr in row["adrs"]:
            candidates = adrs.get(adr, [])
            if len(candidates) != 1:
                raise ValueError("missing or ambiguous ADR: "+adr)
            adr_paths.extend(candidates)
        workflows = {ref.get("workflow", row["workflow"]) for ref in row.get("workflow_test_refs", [])}
        if row["workflow"]:
            workflows.add(row["workflow"])
        paths = sorted(set(row["design_paths"] + row["source_paths"] + row["test_paths"]
                           + adr_paths) | workflows)
        pins, unlinked = {}, []
        for path in paths:
            digest = blobs.get(path)
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{40}", digest):
                # A declared withdrawal is the only acceptable absent reference: it is
                # retained as a reference without a revision identity, never as a pin.
                if path in withdrawn and path in workflows:
                    unlinked.append(path)
                    continue
                raise ValueError("missing tracked trace artifact: "+path)
            if path in withdrawn:
                raise ValueError("withdrawn artifact is present in this revision: "+path)
            pins[path] = digest
        review = reviews.get(rid, {})
        flags = []
        if not row["design_paths"]: flags.append("DESIGN_LINK_MISSING")
        if not row["source_paths"]: flags.append("SOURCE_OR_RESPONSIBILITY_LINK_MISSING")
        if not row["test_paths"]: flags.append("TEST_ARTIFACT_LINK_MISSING")
        if row["test_link_state"] == "NOT LINKED":
            flags.append("TEST_SELECTOR_MISSING")
        elif row["test_link_state"] != "SELECTOR LINKED":
            flags.append("TEST_SELECTOR_UNRESOLVED")
        if unlinked:
            flags.append("WORKFLOW_REFERENCE_WITHDRAWN")
        state = review.get("review_status", "PENDING")
        if state != "RECORDED": flags.append("TECHNICAL_REVIEW_"+state)
        elif review.get("stale_reasons"):
            # A recorded review that still carries stale metadata contradicts itself.
            flags.append("TECHNICAL_REVIEW_INCONSISTENT")
        run = executed.get(rid)
        if run is None:
            flags.append("EXACT_EXECUTION_NOT_JOINED")
        elif run["execution_state"] != "LINKED UNIT TESTS PASSED":
            flags.append("EXACT_UNIT_EXECUTION_NOT_PASSING")
        if row.get("workflow_test_refs"):
            flags.append("WORKFLOW_EXECUTION_NOT_JOINED")
        flags.append("ACCEPTANCE_NOT_RECORDED")
        gaps.update(flags)
        entry = {**row, "planned_verification_work_id": planned,
                 "planned_id_authority": "DERIVED_WORK_ITEM" if clause else "FROZEN_REGISTER",
                 "architecture_capability": allocation["Capability_ID"],
                 "architecture_subsystem": allocation["Subsystem"],
                 "architecture_disposition": allocation["Disposition"],
                 "architecture_evidence_plan": allocation["Evidence_Plan"],
                 "adr_paths": adr_paths, "artifact_git_blobs": pins,
                 "withdrawn_workflow_references": unlinked,
                 "review_status": state, "review_disposition": review.get("disposition"),
                 "review_stale_reasons": review.get("stale_reasons", []),
                 "review_finding": review.get("review_finding"),
                 "unit_execution_state": run["execution_state"] if run else "NOT JOINED",
                 "unit_execution": run["test_execution"] if run else [],
                 "open_points": flags}
        output.append(entry)
        for key, values in {
            "planned_verification_work_id": [planned], "capability": [entry["architecture_capability"]],
            "subsystem": [entry["architecture_subsystem"]], "adr": row["adrs"],
            "artifact": paths, "scope": [row["scope"]],
            "parent_context": [row["parent_id"]] if clause else [],
            "open_point": flags,
        }.items():
            for value in values:
                reverse[key][value].add(rid)
    return {"schema": "zarc.deep-obligation-trace/1",
            "source_commit": trace["source_commit"],
            "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
            "summary": {"obligations": len(output), "planned_verification_ids": len(plan_ids),
                        "open_points": dict(sorted(gaps.items()))},
            "rows": output,
            "reverse": {k: {v: sorted(r) for v,r in sorted(index.items())}
                        for k,index in sorted(reverse.items())},
            "acceptance": "NOT RUN"}
