"""Produce a revision-bound technical assessment and design worklist."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import subprocess

from engineering.pipeline.generate_implementation_register import make
from engineering.pipeline.record_unit_execution import checkout_identity
from engineering.pipeline.reconcile_completion import reconcile

ASSESSMENT_PATH = Path("docs/design/engineering-services/implementation-assessments.json")
ANCHOR_PATH = Path("docs/design/engineering-services/interface-anchor-reconciliation.json")
ALLOCATION_FIELDS = ("kind", "parent_id", "scope", "gate", "component", "interfaces", "adrs", "verification_strategy")
REVIEW_STATES = {"PARTIAL", "NOT_DEMONSTRATED", "EXTERNAL_GATE", "PHYSICAL_GATE",
                 "CONDITIONAL", "NOT_VERIFIED", "NOT_APPLICABLE", "IMPLEMENTED"}
# The two identity formats the assessment register uses, per record. A record declares
# exactly one of them in `pin_algorithm`; the digest length is a cross-check, never the
# declaration. See docs/design/engineering-services/implementation-assessment.md.
PIN_ALGORITHMS = {"git-blob-sha1": 40, "sha256-blob-bytes": 64}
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


def allocation_identity(item):
    """Snapshot row-level allocation, including verification and applicability scope."""
    return {key: item[key] for key in ALLOCATION_FIELDS}


def repo_relative(path):
    """True for a plain repository-relative POSIX path; the only kind git can be asked about.

    An absolute, drive-qualified, backslashed, parent-escaping or empty string is not a
    candidate identity this repository can resolve, so it never reaches git and never
    gains coverage from a rename; the caller's containment rule still refuses it.
    """
    if not isinstance(path, str) or not path or "\0" in path:
        return False
    if path.startswith("/") or "\\" in path:
        return False
    parts = path.split("/")
    return ".." not in parts and ":" not in parts[0]


def rename_lineage(root, reviewed_base, path, current="HEAD"):
    """As-reviewed paths that git itself records as rename ancestors of a live path.

    A pin names the path its document had at that record's ``reviewed_base``. When the
    repository moves the document afterwards, the live candidate path and the pin key
    differ by a rename the repository recorded, not by a review that never happened. This
    asks git for that lineage over exactly ``reviewed_base..current`` for that one path
    (``git log --follow -M --name-status``) and returns only the paths appearing on an
    ``R`` line of the followed path's own history.

    No path-spelling rule is applied here: no version directory is stripped, no prefix is
    trimmed, and no similarity is judged by this module. A path git does not report as a
    rename has no lineage, and an unresolvable or untracked-looking query returns an empty
    lineage rather than an error, so the containment rule keeps refusing it.
    """
    if not isinstance(reviewed_base, str) or not re.fullmatch(r"[a-f0-9]{40}", reviewed_base):
        raise ValueError("invalid reviewed base revision for rename resolution: " + repr(reviewed_base))
    if current != "HEAD" and not re.fullmatch(r"[a-f0-9]{40}", current):
        raise ValueError("invalid current revision for rename resolution: " + repr(current))
    if not repo_relative(path):
        return frozenset()
    probe = subprocess.run(["git", "log", "--follow", "-M", "--name-status", "--format=",
                            reviewed_base + ".." + current, "--", path],
                           cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                           check=False)
    if probe.returncode != 0:
        # git refused the query (a path outside the repository, a revision it cannot
        # resolve); refusing to answer is never evidence of an identity.
        return frozenset()
    ancestors = set()
    followed = path
    for line in probe.stdout.splitlines():
        fields = line.split("\t")
        # Walk the lineage backwards: an R line names the path the followed document had
        # immediately before the move, which becomes the path followed from here on.
        if len(fields) == 3 and re.fullmatch(r"R\d{3}", fields[0]) and fields[2] == followed:
            ancestors.add(fields[1])
            followed = fields[1]
    return frozenset(ancestors)


def rename_lineage_resolver(root, current="HEAD"):
    """``rename_lineage`` bound to one checkout, memoized per (base, path) query."""
    cache = {}

    def resolve(reviewed_base, path):
        key = (reviewed_base, path)
        if key not in cache:
            cache[key] = rename_lineage(root, reviewed_base, path, current)
        return cache[key]

    return resolve


def check_interface_anchors(register, decisions):
    """Require a reason for catalog anchors that are not primary allocations."""
    if decisions.get("schema") != "zarc.interface-anchor-reconciliation/1":
        raise ValueError("unsupported interface anchor reconciliation")
    if not re.fullmatch(r"[a-f0-9]{40}", decisions.get("reviewed_base", "")):
        raise ValueError("invalid interface anchor review revision")
    rows = {r["id"]: r for r in register["rows"]}
    expected = set()
    for entry in register["interface_worklists"]:
        iid = entry["id"]
        declared = entry["architecture"]["Requirements"]
        for rid in (v.strip() for v in declared.split(";")):
            if not rid or rid == "-":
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
    return {"secondary_anchor_count": len(recorded), "acceptance": "NOT RUN"}


def review_trees(root, reviews):
    """Resolve recorded review revisions; never substitute the current tree."""
    revisions = {record.get(field) for record in reviews["records"]
                 for field in ("reviewed_base", "allocation_review_base")}
    trees = {}
    for revision in revisions:
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("invalid review revision")
        resolved = subprocess.check_output(
            ["git", "rev-parse", "--verify", revision + "^{commit}"], cwd=root,
            stderr=subprocess.PIPE, text=True).strip()
        if resolved != revision:
            raise ValueError("review revision does not name a commit")
        entries = subprocess.check_output(["git", "ls-tree", "-r", "-z", "--full-tree", revision], cwd=root)
        tree = {}
        for entry in entries.decode("utf-8").split("\0"):
            if not entry:
                continue
            metadata, path = entry.split("\t", 1)
            mode, kind, digest = metadata.split()
            if kind == "blob" and mode in {"100644", "100755"}:
                if path in tree:
                    raise ValueError("duplicate historical tree path")
                tree[path] = digest
        trees[revision] = tree
    return trees


def base_content_digests(root, reviews, trees):
    """SHA-256 of the bytes committed at each reviewed base, for content-identity records.

    A record only needs these when it declares ``pin_algorithm: sha256-blob-bytes``;
    ``git-blob-sha1`` records are checked straight against the resolved tree. Missing
    digests are reported as an unresolved identity format by ``reviewed_rows`` rather
    than guessed, so an unavailable revision never turns into a silent pass.
    """
    from .verify_assessment_pins import blob_digests
    requested = {}
    for record in reviews["records"]:
        if record.get("pin_algorithm") != "sha256-blob-bytes":
            continue
        tree = trees.get(record["reviewed_base"], {})
        requested.setdefault(record["reviewed_base"], {}).update(
            {path: tree[path] for path in record["reviewed_files"] if path in tree})
    digests = {}
    for revision, paths in requested.items():
        hashes = blob_digests(root, paths.values())
        digests[revision] = {path: hashes[blob] for path, blob in paths.items()}
    return digests


def reviewed_rows(register, reviews, blobs, trees=None, base_digests=None, lineage=None):
    """Validate explicit reviews; changed inputs never silently retain a verdict.

    ``lineage`` is an optional resolver ``(reviewed_base, live_path) -> as-reviewed paths``
    used only for a candidate path that is not literally one of the record's pin keys, and
    only for a path git records as that live path's rename source at that base. A caller
    that passes no resolver keeps the literal string comparison, so the rule fails closed.
    """
    if reviews.get("schema") != "zarc.implementation-assessments/2":
        raise ValueError("unsupported assessment schema")
    records = reviews.get("records")
    if not isinstance(records, list):
        raise ValueError("invalid assessment records")
    controlled = {item["id"]: item for item in register["rows"]}
    output = {}
    fields = {"requirement_id", "requirement", "acceptance_criteria", "disposition",
              "finding", "review_method", "reviewed_base", "candidate_link", "reviewed_files",
              "reviewed_allocation", "allocation_review_base"}
    optional_fields = {"pin_algorithm", "pin_validation"}
    for record in records:
        if (not isinstance(record, dict) or not fields <= set(record)
                or set(record) - fields - optional_fields):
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
                       or not isinstance(digest, str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", digest)
                       for path, digest in pins.items())):
            raise ValueError("invalid reviewed file identities: " + rid)
        # A pin field declares exactly one digest algorithm. The hex length is a
        # cross-check on the declaration, so an undeclared or self-contradictory
        # record cannot be verified against any revision and is refused here.
        algorithm = record.get("pin_algorithm")
        if algorithm is not None and algorithm not in PIN_ALGORITHMS:
            raise ValueError("unknown pin algorithm: " + rid)
        if algorithm is not None and {len(digest) for digest in pins.values()} != {PIN_ALGORITHMS[algorithm]}:
            raise ValueError("pin identities contradict the declared algorithm: " + rid)
        validation = record.get("pin_validation")
        if validation is not None and (not isinstance(validation, dict)
                                       or set(validation) != {"status", "reported_at", "reason",
                                                              "non_validating_pins"}
                                       or not isinstance(validation["non_validating_pins"], dict)
                                       or not validation["non_validating_pins"]):
            raise ValueError("invalid pin validation declaration: " + rid)
        link = record["candidate_link"]
        if link is not None:
            if not isinstance(link, dict) or link.get("requirement_id") != rid:
                raise ValueError("invalid reviewed candidate link: " + rid)
            paths = [link["design"], *link["source_paths"], *link["test_paths"]]
            # A pin key names the path the document had at this record's own reviewed base.
            # Where the repository moved that document after the review, the live candidate
            # path and the pin key differ by a rename git itself records, so the pin covers
            # the same identity. Only that recorded lineage is consulted - never a
            # path-spelling rule, never a fuzzy match - and a path git cannot place still
            # raises. This widens no other check in this function.
            pin_paths = set(pins)
            for path in paths:
                if path in pin_paths:
                    continue
                if lineage is None or not (set(lineage(record["reviewed_base"], path)) & pin_paths):
                    raise ValueError("review omits candidate file identities: " + rid)
        if state in {"PARTIAL", "IMPLEMENTED"} and link is None:
            raise ValueError("implementation disposition lacks candidate link: " + rid)
        item = controlled[rid]
        reasons = []
        if (record["requirement"] != item["requirement"]
                or record["acceptance_criteria"] != item["acceptance_criteria"]):
            reasons.append("CONTROLLED_TEXT_CHANGED")
        if allocation != allocation_identity(item):
            reasons.append("ALLOCATION_CHANGED")
        if link != (item["candidate"] or {}).get("additional_links"):
            reasons.append("CANDIDATE_LINK_CHANGED")
        changed_files = [{"path": path, "reviewed_blob": digest, "current_blob": blobs.get(path)}
                         for path, digest in sorted(pins.items()) if blobs.get(path) != digest]
        if algorithm is None:
            # No declared identity format: the recorded content identities cannot be
            # tied to a digest function, so the record keeps requiring an explicit
            # revision-bound review instead of being silently re-hashed.
            reasons.append("HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW")
        if changed_files:
            reasons.append("REVIEWED_FILE_CHANGED_OR_MISSING")
        if trees is not None:
            historical = trees.get(record["reviewed_base"])
            if historical is None or record["allocation_review_base"] not in trees:
                raise ValueError("recorded review revision missing from resolved trees: " + rid)
            at_base = (base_digests or {}).get(record["reviewed_base"])
            if algorithm == "sha256-blob-bytes" and at_base is None:
                # The content identities are only checkable against the committed bytes
                # at the reviewed base; without them the format still requires review.
                reasons.append("HISTORICAL_IDENTITY_FORMAT_REQUIRES_REVIEW")
            elif algorithm == "sha256-blob-bytes":
                if any(path not in historical or at_base.get(path) != digest
                       for path, digest in pins.items()):
                    reasons.append("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE")
            elif any(len(digest) == 40 and historical.get(path) != digest for path, digest in pins.items()):
                reasons.append("REVIEWED_IDENTITY_NOT_AT_REVIEWED_BASE")
        output[rid] = {"disposition": "STALE_REVIEW" if reasons else state,
                       "review_status": "STALE" if reasons else "RECORDED",
                       "review_finding": record["finding"],
                       "review_method": record["review_method"],
                       "reviewed_base": record["reviewed_base"],
                       "reviewed_allocation": allocation, "allocation_review_base": record["allocation_review_base"],
                       "reviewed_files": pins, "stale_reasons": reasons, "changed_reviewed_files": changed_files}
    return output


def assess(register, execution, reviews, blobs, trees=None, base_digests=None, lineage=None):
    inventory = reconcile(register, execution)
    reviewed = reviewed_rows(register, reviews, blobs, trees, base_digests, lineage)
    controlled = {item["id"]: item for item in register["rows"]}
    rows = []
    for row in inventory["rows"]:
        rid = row["requirement_id"]
        item = controlled[rid]
        candidate = item["candidate"] or {}
        link = candidate.get("additional_links", {})
        review = reviewed.get(rid, {"disposition": "NOT ASSESSED", "review_status": "PENDING",
                                    "review_finding": "", "review_method": "",
                                    "reviewed_base": None, "reviewed_files": {}, "stale_reasons": [], "changed_reviewed_files": [],
                                    "reviewed_allocation": None, "allocation_review_base": None})
        # A reviewer assertion is not a test result. In particular a failing or
        # absent explicit unit result cannot be represented as verified implementation.
        review = dict(review)
        if review["disposition"] == "IMPLEMENTED" and row["execution_state"] != "LINKED UNIT TESTS PASSED":
            review.update(disposition="NOT_VERIFIED", review_status="REQUIRES_EVIDENCE")
        # An evidence-gap disposition records coverage of the inventory, not
        # completed source-level review. Keep the existing record status for
        # merge compatibility, and expose separate conservative review depth.
        method = review["review_method"]
        if review["review_status"] != "RECORDED":
            depth = "PENDING"
        elif method.startswith("Evidence adequacy review"):
            depth = "EVIDENCE_GAP_ONLY"
        elif method.startswith("Targeted tracked-source and evidence discovery"):
            depth = "DISCOVERY_ONLY"
        else:
            depth = "TECHNICAL_REVIEW_RECORDED"
        review["review_depth"] = depth
        action = ("REVIEW_CHANGED_INPUTS" if review["review_status"] == "STALE"
                  else row["next_action"] if review["review_status"] != "RECORDED"
                  else "INSPECT_SOURCE_AND_TEST_SEMANTICS" if depth == "EVIDENCE_GAP_ONLY" and link
                  else "DISCOVER_IMPLEMENTATION_OR_RECORD_GAP" if depth == "EVIDENCE_GAP_ONLY"
                  else "RECONCILE_CANDIDATE_MAPPING_AND_REQUIRED_EVIDENCE" if depth == "DISCOVERY_ONLY"
                  else "REVIEW_REMAINING_ACCEPTANCE_CRITERIA" if review["disposition"] == "PARTIAL"
                  else "RETAIN_AND_REVIEW_TECHNICAL_DISPOSITION")
        rows.append({**row, **review, "candidate_design": link.get("design", candidate.get("design")),
                     "candidate_test_paths": link.get("test_paths", []), "next_action": action,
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
            result.append({**entry, "allocation_kind": key,
                           "assessment_counts": dict(Counter(row["disposition"] for row in relevant)),
                           "open_requirement_ids": sorted(row["requirement_id"] for row in relevant
                                                          if is_open(row)),
                           "open_requirement_basis": OPEN_BASIS,
                           "source_paths": sorted({path for row in relevant for path in row["candidate_sources"]}),
                           "design_references": sorted({row["candidate_design"] for row in relevant
                                                        if row["candidate_design"]}),
                           "verification_selectors": sorted({test["test_id"] for row in relevant
                                                             for test in row["test_execution"]})})
        return result
    components = design_worklist(register["component_worklists"], "COMPONENT")
    interfaces = design_worklist(register["interface_worklists"], "INTERFACE")
    # The expectation comes from the register's own allocations, so a legitimate
    # baseline change cannot trip a hard-coded count; a shortfall is reported as a delta.
    allocated_components = {row["component"] for row in register["rows"] if row["component"]}
    allocated_interfaces = {iid for row in register["rows"] for iid in row["interfaces"]}
    component_ids = [entry["id"] for entry in register["component_worklists"]]
    interface_ids = [entry["id"] for entry in register["interface_worklists"]]
    if len(set(component_ids)) != len(component_ids) or len(set(interface_ids)) != len(interface_ids):
        raise ValueError("duplicate design worklist identity")
    uncovered = (sorted(allocated_components - set(component_ids)), sorted(allocated_interfaces - set(interface_ids)))
    if uncovered[0] or uncovered[1]:
        raise ValueError("design worklists omit allocated identities: "
                         + f"{len(uncovered[0])} components {uncovered[0][:5]}, "
                           f"{len(uncovered[1])} interfaces {uncovered[1][:5]}")
    return {"schema": "zarc.implementation-assessment-report/1",
            "source_commit": inventory["source_commit"],
            "requirements_manifest_sha256": inventory["requirements_manifest_sha256"],
            "development_verdict": inventory["development_verdict"], "acceptance": "NOT RUN",
            "assessment_counts": dict(Counter(row["disposition"] for row in rows)),
            "recorded_reviews": len(rows) - pending, "pending_reviews": pending,
            "technical_reviews_recorded": len(rows) - semantic_pending,
            "semantic_reviews_pending": semantic_pending,
            "open_rows": sum(1 for row in rows if is_open(row)), "gap_basis": OPEN_BASIS,
            "design_worklist_counts": {"COMPONENT": len(components), "INTERFACE": len(interfaces)},
            "review_depth_counts": dict(Counter(row["review_depth"] for row in rows)),
            "rows": rows, "component_worklists": components, "interface_worklists": interfaces,
            "limitations": ["Technical dispositions are explicit review records, not inferred from links.",
                            "Changed controlled text, allocation, candidate links or reviewed files invalidate a record.",
                            "A reviewed file identity records which bytes were inspected at its declared base; "
                            "reproducing or refreshing a pin is not a re-test, re-qualification or re-verification.",
                            "A pin naming a path the candidate link no longer uses covers that link only where git "
                            "records the path as a rename at the record's own reviewed base; no path-spelling rule "
                            "is applied, so a moved document is still refused without that recorded lineage.",
                            "Records without a declared pin algorithm are treated as unverifiable, not as current.",
                            "Unit results do not replace workflow, native, independent or physical evidence.",
                            "Design worklists are inputs to detailed design and ICDs, not completed designs.",
                            "Open work lists are rows neither implemented nor out of scope, not failures.",
                            "No acceptance is granted by this report."]}


def write_reports(report, out):
    out.mkdir(parents=True, exist_ok=False)
    def write_json(name, content):
        (out / name).write_text(json.dumps(content, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                                encoding="utf-8")
    write_json("implementation-assessment.json", report)
    open_rows = [row for row in report["rows"] if is_open(row)]
    write_json("implementation-gaps.json", {"source_commit": report["source_commit"],
               "requirements_manifest_sha256": report["requirements_manifest_sha256"],
               "acceptance": "NOT RUN", "gap_basis": report["gap_basis"],
               "open_rows": len(open_rows), "total_rows": len(report["rows"]), "rows": open_rows})
    write_json("component-design-worklist.json", report["component_worklists"])
    write_json("interface-design-worklist.json", report["interface_worklists"])
    rows = report["rows"]
    with (out / "implementation-traceability.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True)
                             if isinstance(v, (list, dict)) else v for k, v in row.items()})
    lines = ["# Technical implementation assessment", "",
             "Source commit: " + report["source_commit"], "",
             "Recorded dispositions: " + str(report["recorded_reviews"]),
             "Pending or stale dispositions: " + str(report["pending_reviews"]),
             "Recorded source-level technical reviews: " + str(report["technical_reviews_recorded"]),
             "Pending source-level reviews or discovery: " + str(report["semantic_reviews_pending"]),
             "Open work rows: " + str(len(open_rows)) + " of " + str(len(rows)),
             "Acceptance: NOT RUN", "", "## Open work", "", report["gap_basis"], "",
             "## Dispositions", ""]
    lines.extend("- " + state + ": " + str(count) for state, count in sorted(report["assessment_counts"].items()))
    lines.extend(["", "## Limitations", ""] + ["- " + item for item in report["limitations"]])
    (out / "traceability-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    out = (root / args.out).resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("output must be under build/")
    revision = checkout_identity(root)
    register = make(root)
    anchor_summary = check_interface_anchors(register, json.loads((root / ANCHOR_PATH).read_text(encoding="utf-8")))
    reviews = json.loads((root / ASSESSMENT_PATH).read_text(encoding="utf-8"))
    trees = review_trees(root, reviews)
    report = assess(register, json.loads(args.execution.read_text(encoding="utf-8")),
                    reviews, tracked_blobs(root), trees, base_content_digests(root, reviews, trees),
                    rename_lineage_resolver(root))
    if report["source_commit"] != revision or checkout_identity(root) != revision:
        raise ValueError("checkout changed during assessment")
    report["interface_anchor_reconciliation"] = anchor_summary
    write_reports(report, out)
    print(json.dumps({"recorded_reviews": report["recorded_reviews"],
                      "pending_reviews": report["pending_reviews"],
                      "technical_reviews_recorded": report["technical_reviews_recorded"],
                      "semantic_reviews_pending": report["semantic_reviews_pending"],
                      "assessment_counts": report["assessment_counts"], "acceptance": "NOT RUN"}, sort_keys=True))
    return int(args.require_complete and (report["pending_reviews"] != 0
                                          or report["semantic_reviews_pending"] != 0))


if __name__ == "__main__":
    raise SystemExit(main())
