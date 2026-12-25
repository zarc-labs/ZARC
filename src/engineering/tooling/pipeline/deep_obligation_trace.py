"""Derive the complete revision-bound obligation trace and explicit gap ledger."""
# SPDX-License-Identifier: Apache-2.0
from collections import Counter, defaultdict
import re


def allocation_refs(value):
    return sorted(item.strip() for item in value.split(";") if item.strip() not in ("", "-"))


def audit(trace, allocations, blobs, reviews, completion=None):
    """No new normative source: derive planned work IDs and preserve missing evidence."""
    rows = trace.get("rows")
    revision = trace.get("source_commit")
    manifest = trace.get("requirements_manifest_sha256")
    if (trace.get("schema") != "zarc.bidirectional-trace/1"
            or trace.get("acceptance") != "NOT RUN"
            or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision)
            or not isinstance(manifest, str) or not re.fullmatch(r"[a-f0-9]{64}", manifest)
            or not isinstance(rows, list) or not rows):
        raise ValueError("invalid bidirectional trace identity")
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or ids != set(allocations):
        raise ValueError("deep trace allocation inventory mismatch")
    if not set(reviews) <= ids:
        raise ValueError("reviews: unknown technical review; expected every reviewed obligation id to be "
                         "one of the trace allocation ids")
    executed = {}
    if completion is not None:
        if (completion["schema"] != "zarc.completion-inventory/1"
                or completion["source_commit"] != trace["source_commit"]
                or completion["requirements_manifest_sha256"] != trace["requirements_manifest_sha256"]
                or completion["acceptance"] != "NOT RUN"):
            raise ValueError("completion.source_commit / completion.requirements_manifest_sha256: "
                             "execution identity mismatch; expected the completion inventory to name the "
                             "trace revision and requirements manifest")
        executed = {row["requirement_id"]: row for row in completion["rows"]}
        if len(executed) != len(completion["rows"]) or set(executed) != ids:
            raise ValueError("execution obligation inventory mismatch")
    # Discovery-only paths must remain revision-bound without counting as verified links.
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
        if (allocation["Component_ID"] != row["component"]
                or allocation["Scope"] != row["scope"]
                or allocation_refs(allocation["Interface_IDs"]) != sorted(row["interfaces"])
                or allocation_refs(allocation["ADR_IDs"]) != sorted(row["adrs"])):
            raise ValueError("architecture allocation mismatch: " + rid)
        if clause and allocation["Parent_ID"] != row["parent_id"]:
            raise ValueError("architecture clause parent mismatch")
        for field in ("Capability_ID", "Subsystem", "Disposition", "Evidence_Plan"):
            if not allocation.get(field):
                raise ValueError("missing architecture trace field")
        adr_paths = []
        for adr in row["adrs"]:
            candidates = [p for p in blobs if p.startswith("docs/architecture/adr/"+adr+"-")
                          and p.endswith(".md")]
            if len(candidates) != 1:
                raise ValueError("missing or ambiguous ADR: "+adr)
            adr_paths.extend(candidates)
        workflows = {ref.get("workflow", row["workflow"]) for ref in row.get("workflow_test_refs", [])}
        if row["workflow"]:
            workflows.add(row["workflow"])
        paths = sorted(set(row["design_paths"] + row["source_paths"] + row["test_paths"]
                           + adr_paths) | workflows)
        discovery = row.get("discovery_only")
        discovery_paths = set()
        if discovery:
            link = discovery["candidate_link"]
            discovery_paths.update([discovery["design"], *discovery["source_paths"], *discovery["test_paths"]])
            if link["workflow"]:
                discovery_paths.add(link["workflow"])
            discovery_paths.update(ref.get("workflow", link["workflow"]) for ref in link.get("workflow_test_refs", []))
        pins = {}
        for path in sorted(set(paths) | discovery_paths):
            digest = blobs.get(path)
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{40}", digest):
                raise ValueError("missing tracked trace artifact: "+path)
            pins[path] = digest
        review = reviews.get(rid, {})
        flags = []
        if discovery: flags.append("DISCOVERY_ONLY_LINK")
        if not row["workflow"]: flags.append("PRIMARY_WORKFLOW_UNASSIGNED")
        native_paths = {path for path in row["source_paths"] if path.startswith("src/runtime/")
                        and path.rsplit(".", 1)[-1].lower() in {"c", "cc", "cpp", "cxx", "h", "hh", "hpp", "hxx"}}
        anchored_paths = {anchor["path"] for anchor in row.get("native_source_anchors", [])}
        missing_native_anchors = sorted(native_paths - anchored_paths)
        if missing_native_anchors: flags.append("NATIVE_SOURCE_ANCHOR_REVIEW_OPEN")
        if not row["design_paths"]: flags.append("DESIGN_LINK_MISSING")
        if not row["source_paths"]: flags.append("SOURCE_OR_RESPONSIBILITY_LINK_MISSING")
        if not row["test_paths"]: flags.append("TEST_ARTIFACT_LINK_MISSING")
        if row["test_link_state"] != "SELECTOR LINKED": flags.append("TEST_SELECTOR_MISSING")
        state = review.get("review_status", "PENDING")
        if state != "RECORDED": flags.append("TECHNICAL_REVIEW_"+state)
        run = executed.get(rid)
        if run is None:
            flags.append("EXACT_EXECUTION_NOT_JOINED")
        elif run["execution_state"] != "LINKED UNIT TESTS PASSED":
            flags.append("EXACT_UNIT_EXECUTION_NOT_PASSING")
        if row["workflow"] or row.get("workflow_test_refs"):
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
                 "discovery_artifact_paths": sorted(discovery_paths),
                 "native_paths_without_definition_anchor": missing_native_anchors,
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
            "artifact": paths, "discovery_artifact": sorted(discovery_paths), "scope": [row["scope"]],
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
