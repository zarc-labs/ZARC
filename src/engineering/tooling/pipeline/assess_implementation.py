"""Produce a revision-bound technical assessment and design worklist."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import subprocess

from engineering.pipeline.generate_implementation_register import make
from engineering.pipeline.generate_independent_review_pack import publish
from engineering.pipeline.record_unit_execution import checkout_identity
from engineering.pipeline.reconcile_completion import reconcile

ROOT = Path(__file__).resolve().parents[4]
ASSESSMENT_PATH = Path("docs/design/engineering-services/implementation-assessments.json")
ANCHOR_PATH = Path("docs/design/engineering-services/interface-anchor-reconciliation.json")
REQUIREMENTS = Path("docs/requirements/5.0.0")
ARCHITECTURE = Path("docs/architecture/5.0.0")
ALLOCATION_FIELDS = ("kind", "parent_id", "scope", "gate", "component", "interfaces", "adrs", "verification_strategy")
# The tables that determine a row's allocation identity. A review of the allocation is
# established only when they are unchanged from the revision the record names.
ALLOCATION_SOURCES = (REQUIREMENTS / "requirements.csv", REQUIREMENTS / "clauses.csv",
                      ARCHITECTURE / "traceability" / "requirements-traceability.csv",
                      ARCHITECTURE / "traceability" / "clause-traceability.csv")
REVIEW_STATES = {"PARTIAL", "NOT_DEMONSTRATED", "EXTERNAL_GATE", "PHYSICAL_GATE",
                 "CONDITIONAL", "NOT_VERIFIED", "NOT_APPLICABLE", "IMPLEMENTED"}
# Review depth is recorded, never inferred from the reviewer's prose. A source
# inspection is not a technical review: no execution or independent review exists.
REVIEW_DEPTHS = {"EVIDENCE_GAP_ONLY", "DISCOVERY_ONLY", "SOURCE_INSPECTION_ONLY",
                 "TECHNICAL_REVIEW_RECORDED"}
# An obligation without a primary software component or interface carries this sentinel.
SENTINEL = "-"
# No acceptance is run here, so "acceptance" is a constant and nothing may be
# derived from it. A work item is open unless a recorded disposition implements it
# or excludes it from scope; that is the honest basis of the gap list, not a
# computed result.
OPEN_BASIS = ("Rows carrying neither an IMPLEMENTED nor a NOT_APPLICABLE technical "
              "disposition; acceptance is NOT RUN for every row, so this is an inventory of "
              "unfinished work, not a failure count.")
CLOSED_DISPOSITIONS = {"IMPLEMENTED", "NOT_APPLICABLE"}


def is_open(row):
    """A row is open unless a recorded disposition implements it or excludes it from scope."""
    return row["disposition"] not in CLOSED_DISPOSITIONS


def tracked_blobs(root):
    """Use the clean checkout index, not guessed path identities."""
    entries = subprocess.check_output(["git", "ls-files", "-s", "-z"], cwd=root)
    result = {}
    for entry in entries.decode("utf-8").split("\0"):
        if not entry:
            continue
        metadata, path = entry.split("\t", 1)
        mode, digest, stage = metadata.split()
        if stage != "0" or path in result:
            raise ValueError("unmerged checkout index")
        if mode in {"100644", "100755"}:
            result[path] = digest
    return result


def commit_identity(root, revision):
    """A review revision must name a commit in this history, not merely look like one."""
    if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("invalid review revision: " + repr(revision))
    resolved = subprocess.run(["git", "rev-parse", "--verify", "--quiet", revision + "^{commit}"],
                              cwd=root, capture_output=True, text=True)
    if resolved.returncode != 0 or resolved.stdout.strip() != revision:
        raise ValueError("review revision does not name a commit in this repository: " + revision)
    ancestry = subprocess.run(["git", "merge-base", "--is-ancestor", revision, "HEAD"], cwd=root,
                              capture_output=True)
    if ancestry.returncode != 0:
        raise ValueError("review revision is not an ancestor of this checkout: " + revision)
    return revision


def tree_blobs(root, revision):
    """Tracked blob identities of a revision's tree; the working tree is never used."""
    output = subprocess.check_output(["git", "ls-tree", "-r", "-z", "--full-tree", revision], cwd=root)
    result = {}
    for entry in output.decode("utf-8").split("\0"):
        if not entry:
            continue
        metadata, path = entry.split("\t", 1)
        mode, kind, digest = metadata.split()
        if kind != "blob":
            continue
        if path in result:
            raise ValueError("duplicate tree entry: " + path)
        if mode in {"100644", "100755"}:
            result[path] = digest
    return result


def review_trees(root, reviews):
    """Load the exact tree each record claims; a record cannot name a tree that does not exist."""
    records = reviews.get("records") if isinstance(reviews, dict) else None
    if not isinstance(records, list):
        raise ValueError("invalid assessment records")
    revisions = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("invalid assessment record")
        revisions.update((record.get("reviewed_base"), record.get("allocation_review_base")))
    return {revision: tree_blobs(root, commit_identity(root, revision))
            for revision in sorted(revisions)}


def allocation_identity(item):
    """Snapshot row-level allocation, including verification and applicability scope."""
    return {key: item[key] for key in ALLOCATION_FIELDS}


def check_interface_anchors(register, decisions, resolve=None):
    """Require a reason for catalog anchors that are not primary allocations."""
    if decisions.get("schema") != "zarc.interface-anchor-reconciliation/1":
        raise ValueError("unsupported interface anchor reconciliation")
    resolve = resolve or (lambda revision: commit_identity(ROOT, revision))
    reviewed_base = resolve(decisions.get("reviewed_base"))
    rows = {r["id"]: r for r in register["rows"]}
    expected = set()
    for entry in register["interface_worklists"]:
        iid = entry["id"]
        declared = entry["architecture"]["Requirements"]
        for rid in (v.strip() for v in declared.split(";")):
            if not rid or rid == SENTINEL:
                continue
            if rid not in rows:
                raise ValueError("unknown catalog requirement: " + rid)
            if iid not in rows[rid]["interfaces"]:
                expected.add((iid, rid))
    recorded = set()
    for item in decisions["secondary_anchors"]:
        key = (item["interface_id"], item["requirement_id"])
        if key in recorded or not isinstance(item["finding"], str) or not item["finding"].strip():
            raise ValueError("duplicate or empty interface anchor disposition")
        recorded.add(key)
    if expected != recorded:
        raise ValueError("interface anchor dispositions differ from current allocations")
    return {"secondary_anchor_count": len(recorded), "reviewed_base": reviewed_base,
            "acceptance": "NOT RUN"}


def reviewed_rows(register, reviews, blobs, trees):
    """Validate explicit reviews against the trees and inputs they claim to have reviewed."""
    if reviews.get("schema") != "zarc.implementation-assessments/3":
        raise ValueError("unsupported assessment schema")
    records = reviews.get("records")
    if not isinstance(records, list):
        raise ValueError("invalid assessment records")
    controlled = {item["id"]: item for item in register["rows"]}
    withdrawn = (register.get("workflow_resolution") or {}).get("withdrawn_workflows") or {}
    output = {}
    fields = {"requirement_id", "requirement", "acceptance_criteria", "disposition", "finding",
              "review_method", "review_depth", "reviewed_base", "candidate_link",
              "reviewed_files", "reviewed_allocation", "allocation_review_base"}
    for record in records:
        if not isinstance(record, dict) or set(record) != fields:
            raise ValueError("invalid assessment record fields")
        rid = record["requirement_id"]
        if not isinstance(rid, str) or rid not in controlled or rid in output:
            raise ValueError("unknown or duplicate assessment identity")
        for key in ("requirement", "acceptance_criteria", "finding", "review_method", "reviewed_base"):
            if not isinstance(record[key], str) or not record[key].strip():
                raise ValueError("missing assessment text: " + rid)
        if not re.fullmatch(r"[a-f0-9]{40}", record["reviewed_base"]):
            raise ValueError("invalid reviewed commit: " + rid)
        if not isinstance(record["allocation_review_base"], str) or not re.fullmatch(r"[a-f0-9]{40}", record["allocation_review_base"]):
            raise ValueError("invalid allocation review revision: " + rid)
        depth = record["review_depth"]
        if not isinstance(depth, str) or depth not in REVIEW_DEPTHS:
            raise ValueError("invalid recorded review depth: " + rid)
        allocation = record["reviewed_allocation"]
        if not isinstance(allocation, dict) or set(allocation) != set(ALLOCATION_FIELDS):
            raise ValueError("invalid reviewed allocation: " + rid)
        if any(not isinstance(allocation[k], str) for k in ALLOCATION_FIELDS if k not in {"interfaces", "adrs"}) or any(
                not isinstance(allocation[k], list) or any(not isinstance(v, str) for v in allocation[k])
                for k in ("interfaces", "adrs")):
            raise ValueError("invalid reviewed allocation values: " + rid)
        state = record["disposition"]
        if not isinstance(state, str) or state not in REVIEW_STATES:
            raise ValueError("invalid technical disposition: " + rid)
        pins = record["reviewed_files"]
        if (not isinstance(pins, dict) or not pins
                or any(not isinstance(path, str) or not path
                       or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{40}", digest)
                       for path, digest in pins.items())):
            # A review pins the Git blob identity it inspected; a content digest of
            # another format cannot be compared with one and is refused.
            raise ValueError("reviewed file identities must be Git blob identities: " + rid)
        link = record["candidate_link"]
        if link is not None:
            if not isinstance(link, dict) or link.get("requirement_id") != rid:
                raise ValueError("invalid reviewed candidate link: " + rid)
            paths = [link["design"], *link["source_paths"], *link["test_paths"]]
            if not set(paths) <= pins.keys():
                raise ValueError("review omits candidate file identities: " + rid)
        if state in {"PARTIAL", "IMPLEMENTED"} and link is None:
            raise ValueError("implementation disposition lacks candidate link: " + rid)
        base = trees.get(record["reviewed_base"])
        allocation_base = trees.get(record["allocation_review_base"])
        if base is None or allocation_base is None:
            raise ValueError("reviewed revision is not an established commit: " + rid)
        item = controlled[rid]
        reasons = []

        def note(reason):
            if reason not in reasons:
                reasons.append(reason)

        if (record["requirement"] != item["requirement"]
                or record["acceptance_criteria"] != item["acceptance_criteria"]):
            note("CONTROLLED_TEXT_CHANGED")
        if allocation != allocation_identity(item):
            note("ALLOCATION_CHANGED")
        if link != (item["candidate"] or {}).get("additional_links"):
            note("CANDIDATE_LINK_CHANGED")
        # The recorded identity must be the content of the claimed revision. This is
        # what makes the record establish something, rather than assert it.
        unestablished = [{"path": path, "reviewed_blob": digest, "reviewed_base_blob": base.get(path)}
                         for path, digest in sorted(pins.items()) if base.get(path) != digest]
        if unestablished:
            note("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE")
        changed_files = []
        for path, digest in sorted(pins.items()):
            current = blobs.get(path)
            if current == digest:
                continue
            changed_files.append({"path": path, "reviewed_blob": digest, "current_blob": current,
                                  "withdrawn_by": withdrawn.get(path)})
            if current is None:
                # A withdrawn workflow is a recorded decision; either way the reviewed
                # artefact is no longer in this revision.
                note("REVIEWED_ARTEFACT_WITHDRAWN" if path in withdrawn else "REVIEWED_FILE_REMOVED")
            else:
                note("REVIEWED_FILE_CHANGED")
        superseded = sorted(path.as_posix() for path in ALLOCATION_SOURCES
                            if allocation_base.get(path.as_posix()) != blobs.get(path.as_posix()))
        if superseded:
            # The allocation inputs changed after the revision the allocation review
            # names, so that review no longer describes the current allocation.
            note("ALLOCATION_REVIEW_BASE_SUPERSEDED")
        output[rid] = {"disposition": "STALE_REVIEW" if reasons else state,
                       "review_status": "STALE" if reasons else "RECORDED",
                       "review_finding": record["finding"],
                       "review_method": record["review_method"],
                       "review_depth": record["review_depth"],
                       "reviewed_base": record["reviewed_base"],
                       "reviewed_allocation": allocation, "allocation_review_base": record["allocation_review_base"],
                       "reviewed_files": pins, "stale_reasons": reasons,
                       "changed_reviewed_files": changed_files,
                       "unestablished_reviewed_files": unestablished,
                       "superseded_allocation_sources": superseded}
    return output


def assess(register, execution, reviews, blobs, trees):
    inventory = reconcile(register, execution)
    reviewed = reviewed_rows(register, reviews, blobs, trees)
    controlled = {item["id"]: item for item in register["rows"]}
    rows = []
    for row in inventory["rows"]:
        rid = row["requirement_id"]
        item = controlled[rid]
        candidate = item["candidate"] or {}
        link = candidate.get("additional_links", {})
        review = reviewed.get(rid, {"disposition": "NOT ASSESSED", "review_status": "PENDING",
                                    "review_finding": "", "review_method": "", "review_depth": "PENDING",
                                    "reviewed_base": None, "reviewed_files": {}, "stale_reasons": [],
                                    "changed_reviewed_files": [], "unestablished_reviewed_files": [],
                                    "superseded_allocation_sources": [],
                                    "reviewed_allocation": None, "allocation_review_base": None})
        # A reviewer assertion is not a test result. In particular a failing or
        # absent explicit unit result cannot be represented as verified implementation.
        review = dict(review)
        if review["disposition"] == "IMPLEMENTED" and row["execution_state"] != "LINKED UNIT TESTS PASSED":
            review.update(disposition="NOT_VERIFIED", review_status="REQUIRES_EVIDENCE")
        # Only a record that still stands contributes its depth; a stale or missing
        # record contributes nothing, whatever depth it carried before.
        depth = review["review_depth"] if review["review_status"] == "RECORDED" else "PENDING"
        if review["review_status"] == "STALE":
            actions = ["REVIEW_CHANGED_INPUTS"]
        elif review["review_status"] != "RECORDED":
            actions = list(row["next_action"])
        elif depth == "EVIDENCE_GAP_ONLY" and link:
            actions = ["INSPECT_SOURCE_AND_TEST_SEMANTICS"]
        elif depth == "EVIDENCE_GAP_ONLY":
            actions = ["DISCOVER_IMPLEMENTATION_OR_RECORD_GAP"]
        elif depth == "DISCOVERY_ONLY":
            actions = ["RECONCILE_CANDIDATE_MAPPING_AND_REQUIRED_EVIDENCE"]
        elif depth == "SOURCE_INSPECTION_ONLY":
            # The inspection recorded no execution and no independent review.
            actions = ["COMPLETE_EXECUTION_AND_INDEPENDENT_REVIEW"]
        elif review["disposition"] == "PARTIAL":
            actions = ["REVIEW_REMAINING_ACCEPTANCE_CRITERIA"]
        else:
            actions = ["RETAIN_AND_REVIEW_TECHNICAL_DISPOSITION"]
        rows.append({**row, **review, "review_depth": depth,
                     "candidate_design": link.get("design", candidate.get("design")),
                     "candidate_test_paths": link.get("test_paths", []), "next_action": actions,
                     "acceptance": "NOT RUN"})
    pending = sum(row["review_status"] != "RECORDED" for row in rows)
    semantic_pending = sum(row["review_depth"] != "TECHNICAL_REVIEW_RECORDED" for row in rows)

    def design_worklist(entries, key):
        result = []
        for entry in entries:
            allocated = set(entry["allocated_ids"])
            relevant = [row for row in rows if row["requirement_id"] in allocated]
            if {row["requirement_id"] for row in relevant} != allocated:
                raise ValueError("unknown design allocation")
            workflow_evidence = sorted(
                {(row["workflow"] or "", ref["job"], ref["selector"], ref["test_path"])
                 for row in relevant for ref in row["workflow_test_refs"]})
            result.append({**entry, "allocation_kind": key,
                           "assessment_counts": dict(Counter(row["disposition"] for row in relevant)),
                           "open_requirement_ids": sorted(row["requirement_id"] for row in relevant
                                                          if is_open(row)),
                           "open_requirement_basis": OPEN_BASIS,
                           "source_paths": sorted({path for row in relevant for path in row["candidate_sources"]}),
                           "design_references": sorted({row["candidate_design"] for row in relevant
                                                        if row["candidate_design"]}),
                           "verification_selectors": sorted({test["test_id"] for row in relevant
                                                             for test in row["test_execution"]}),
                           # Unit selectors alone understate the required evidence: the
                           # workflow selectors are an independent verification path.
                           "workflow_test_selectors": [{"workflow": workflow, "job": job,
                                                        "selector": selector, "test_path": test_path}
                                                       for workflow, job, selector, test_path in workflow_evidence]})
        return result
    components = design_worklist(register["component_worklists"], "COMPONENT")
    interfaces = design_worklist(register["interface_worklists"], "INTERFACE")
    # The expectation comes from the register's own allocations, so a legitimate
    # baseline change cannot trip a hard-coded count; a shortfall is reported as a delta.
    # The sentinel marks an obligation without a primary component; it is not one.
    allocated_components = {row["component"] for row in register["rows"]
                            if row["component"] not in {"", SENTINEL}}
    allocated_interfaces = {iid for row in register["rows"] for iid in row["interfaces"]
                            if iid not in {"", SENTINEL}}
    component_ids = [entry["id"] for entry in register["component_worklists"]]
    interface_ids = [entry["id"] for entry in register["interface_worklists"]]
    if len(set(component_ids)) != len(component_ids) or len(set(interface_ids)) != len(interface_ids):
        raise ValueError("duplicate design worklist identity")
    uncovered = (sorted(allocated_components - set(component_ids)), sorted(allocated_interfaces - set(interface_ids)))
    if uncovered[0] or uncovered[1]:
        raise ValueError("design worklists omit allocated identities: "
                         + f"{len(uncovered[0])} components {uncovered[0][:5]}, "
                           f"{len(uncovered[1])} interfaces {uncovered[1][:5]}")
    source_inspections = sum(1 for row in rows if row["review_depth"] == "SOURCE_INSPECTION_ONLY")
    technical_reviews = sum(1 for row in rows if row["review_depth"] == "TECHNICAL_REVIEW_RECORDED")
    completeness = "COMPLETE" if pending == 0 and semantic_pending == 0 else "INCOMPLETE"
    return {"schema": "zarc.implementation-assessment-report/1",
            "source_commit": inventory["source_commit"],
            "requirements_manifest_sha256": inventory["requirements_manifest_sha256"],
            "development_verdict": inventory["development_verdict"], "acceptance": "NOT RUN",
            "assessment_counts": dict(Counter(row["disposition"] for row in rows)),
            "recorded_reviews": len(rows) - pending, "pending_reviews": pending,
            "technical_reviews_recorded": technical_reviews,
            "source_inspections_recorded": source_inspections,
            "semantic_reviews_pending": semantic_pending,
            "review_completeness": completeness,
            "open_rows": sum(1 for row in rows if is_open(row)), "gap_basis": OPEN_BASIS,
            "design_worklist_counts": {"COMPONENT": len(components), "INTERFACE": len(interfaces)},
            "review_depth_counts": dict(Counter(row["review_depth"] for row in rows)),
            "next_action_counts": dict(Counter(action for row in rows for action in row["next_action"])),
            "rows": rows, "component_worklists": components, "interface_worklists": interfaces,
            "limitations": ["Technical dispositions are explicit review records, not inferred from links.",
                            "Changed controlled text, allocation, candidate links or reviewed files invalidate a record.",
                            "A pin must equal the Git blob identity of the revision it names; a record that fails this establishes nothing.",
                            "A reviewed artefact withdrawn from the tree leaves the review without its evidence and requiring renewal.",
                            "A source inspection is not a technical review; no execution or independent review is recorded here.",
                            "Unit results do not replace workflow, native, independent or physical evidence.",
                            "Design worklists are inputs to detailed design and ICDs, not completed designs.",
                            "Open work lists are rows neither implemented nor out of scope, not failures.",
                            "No acceptance is granted by this report."]}


def require_complete_status(report, required):
    """--require-complete judges review completion only, never open engineering work."""
    return int(bool(required) and report["review_completeness"] != "COMPLETE")


def write_reports(report, out):
    """Publish the complete report set in one rename; a partial set is never visible."""
    def as_json(content):
        return json.dumps(content, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    open_rows = [row for row in report["rows"] if is_open(row)]
    rows = report["rows"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True)
                         if isinstance(v, (list, dict)) else v for k, v in row.items()})
    lines = ["# Technical implementation assessment", "",
             "Source commit: " + report["source_commit"], "",
             "Recorded dispositions: " + str(report["recorded_reviews"]),
             "Pending or stale dispositions: " + str(report["pending_reviews"]),
             "Recorded exact-revision technical reviews: " + str(report["technical_reviews_recorded"]),
             "Recorded source inspections without execution or independent review: "
             + str(report["source_inspections_recorded"]),
             "Pending source-level reviews or discovery: " + str(report["semantic_reviews_pending"]),
             "Review completeness: " + report["review_completeness"],
             "Open work rows: " + str(len(open_rows)) + " of " + str(len(rows)),
             "Acceptance: NOT RUN", "", "## Open work", "", report["gap_basis"], "",
             "## Dispositions", ""]
    lines.extend("- " + state + ": " + str(count) for state, count in sorted(report["assessment_counts"].items()))
    lines.extend(["", "## Limitations", ""] + ["- " + item for item in report["limitations"]])
    publish(out, [
        ("implementation-assessment.json", as_json(report), "utf-8"),
        ("implementation-gaps.json", as_json(
            {"source_commit": report["source_commit"],
             "requirements_manifest_sha256": report["requirements_manifest_sha256"],
             "acceptance": "NOT RUN", "gap_basis": report["gap_basis"],
             "open_rows": len(open_rows), "total_rows": len(rows), "rows": open_rows}), "utf-8"),
        ("component-design-worklist.json", as_json(report["component_worklists"]), "utf-8"),
        ("interface-design-worklist.json", as_json(report["interface_worklists"]), "utf-8"),
        ("implementation-traceability.csv", buffer.getvalue(), "utf-8-sig"),
        ("traceability-report.md", "\n".join(lines) + "\n", "utf-8")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--require-complete", action="store_true",
                        help="exit non-zero unless every obligation carries a recorded review at "
                             "source-inspection depth or deeper; open engineering work never "
                             "changes the exit status")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    out = (root / args.out).resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("output must be under build/")
    revision = checkout_identity(root)
    register = make(root)
    decisions = json.loads((root / ANCHOR_PATH).read_text(encoding="utf-8"))
    anchor_summary = check_interface_anchors(register, decisions,
                                             resolve=lambda value: commit_identity(root, value))
    reviews = json.loads((root / ASSESSMENT_PATH).read_text(encoding="utf-8"))
    report = assess(register, json.loads(args.execution.read_text(encoding="utf-8")), reviews,
                    tracked_blobs(root), review_trees(root, reviews))
    if report["source_commit"] != revision or checkout_identity(root) != revision:
        raise ValueError("checkout changed during assessment")
    report["interface_anchor_reconciliation"] = anchor_summary
    write_reports(report, out)
    print(json.dumps({"recorded_reviews": report["recorded_reviews"],
                      "pending_reviews": report["pending_reviews"],
                      "technical_reviews_recorded": report["technical_reviews_recorded"],
                      "source_inspections_recorded": report["source_inspections_recorded"],
                      "semantic_reviews_pending": report["semantic_reviews_pending"],
                      "review_completeness": report["review_completeness"],
                      "open_rows": report["open_rows"],
                      "assessment_counts": report["assessment_counts"], "acceptance": "NOT RUN"},
                     sort_keys=True))
    return require_complete_status(report, args.require_complete)


if __name__ == "__main__":
    raise SystemExit(main())
