"""Report review-pin, review-base and candidate-mapping divergence in the assessments.

Compares the pins recorded in implementation-assessments.json and the candidate
links in candidate-implementation-links.json against the committed blob identities
of the current checkout. The identity is the Git index SHA-1 blob ID, the same one
src/engineering/tooling/pipeline/assess_implementation.py compares a record against, so the comparison means
the same thing in both tools.

The tool never rewrites review provenance. A recorded review base and its reviewed
file pins describe the revision and content a reviewer inspected; moving the base to
the current commit or re-hashing the pins without a new reviewer record would erase
the staleness that the assessment consumer exists to detect. The default run is a dry
run that writes only under build/. The controlled candidate link register is written
only with an explicit --apply from a clean tracked checkout, and only when a candidate
mapping is genuinely missing.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
from collections import Counter
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from engineering.output_policy import resolve_report_path
# [Z2-007] The duplicate-key rejection contract is shared, not re-written here: `strict_object` is
# built by engineering.local_exchange.serialization.duplicate_key_rejector and refuses
# ValueError("duplicate JSON field: " + key), the same text and type as the body it replaces.
from engineering.tooling.verification.source_quality import strict_object

REPO_ROOT = Path(__file__).resolve().parents[4]
ASSESSMENTS_REL = "docs/design/engineering-services/implementation-assessments.json"
LINKS_REL = "docs/design/engineering-services/candidate-implementation-links.json"
REGISTER = (("docs/requirements/requirements.csv", "ID"),
            ("docs/requirements/clauses.csv", "Clause_ID"))
DEFAULT_OUT = Path("build") / "reconcile-assessment-pins"
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
REVIEW_BASE_FIELDS = ("reviewed_base", "allocation_review_base")


def git_text(root, *args) -> str:
    """Run Git and let any failure raise; an unchecked status would hide it."""
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    if result.returncode != 0:
        raise RuntimeError("git " + " ".join(args) + f" exited {result.returncode}")
    return result.stdout


def current_head(root: Path) -> str:
    head = git_text(root, "rev-parse", "HEAD").strip()
    if not COMMIT_ID.fullmatch(head):
        raise ValueError("git rev-parse HEAD did not return a commit ID: " + repr(head))
    return head


def tracked_checkout_is_clean(root: Path) -> bool:
    return not git_text(root, "status", "--porcelain", "--untracked-files=no").strip()


def committed_blob_identities(root: Path) -> dict[str, str]:
    """Git index blob IDs, matching tracked_blobs() in src/engineering/tooling/pipeline/assess_implementation.py."""
    identities = {}
    for entry in git_text(root, "ls-files", "-s", "-z").split("\0"):
        if not entry:
            continue
        metadata, path = entry.split("\t", 1)
        mode, digest, stage = metadata.split()
        if stage != "0":
            raise ValueError("git ls-files -s stage: unmerged checkout index for " + path
                             + "; expected stage 0 for every index entry, resolve the conflict first")
        if path in identities:
            raise ValueError("duplicate checkout index entry: " + path)
        if mode in {"100644", "100755"}:
            identities[path] = digest
    return identities


def compare_review_bases(records: list, head: str) -> dict:
    """Count diverging review bases. A base is never moved by this tool."""
    diverging = {field: sum(record.get(field, "") != head for record in records)
                 for field in REVIEW_BASE_FIELDS}
    return {
        "head": head,
        "records": len(records),
        "reviewed_base_diverging": diverging["reviewed_base"],
        "allocation_review_base_diverging": diverging["allocation_review_base"],
        "recorded_reviewed_bases": dict(Counter(record.get("reviewed_base", "") for record in records)),
        "action": "review bases left unchanged; a base may only move when a new reviewer record exists",
    }


def compare_file_pins(records: list, blobs: dict[str, str], root: Path) -> dict:
    """Classify recorded pins against committed blob identities without editing them."""
    states = Counter()
    details = []
    for record in records:
        rid = record.get("requirement_id", "")
        for path, digest in sorted(record.get("reviewed_files", {}).items()):
            committed = blobs.get(path)
            if committed is None:
                state = "PATH_NOT_TRACKED"
            elif len(digest) != 40:
                # A 64-digit pin is a SHA-256 content identity, comparable to the
                # checkout only through the record's declared `pin_algorithm`. This
                # reconciler reports the blob-identity gap instead of assuming the two
                # digest functions are interchangeable; see verify_assessment_pins for
                # the gate that reproduces content identities at their reviewed base.
                state = "NON_BLOB_IDENTITY_FORMAT"
            elif digest == committed:
                state = "UNCHANGED"
            else:
                state = "CHANGED"
            matches_worktree = None
            if state == "NON_BLOB_IDENTITY_FORMAT":
                source = root / path
                matches_worktree = (source.is_file()
                                    and hashlib.sha256(source.read_bytes()).hexdigest() == digest)
            states[state] += 1
            if state != "UNCHANGED":
                details.append({"requirement_id": rid, "path": path, "state": state,
                                "recorded_identity": digest, "committed_blob": committed,
                                "still_matches_working_tree": matches_worktree})
    return {"pin_states": dict(states),
            "pins_still_matching_working_tree": sum(1 for row in details if row["still_matches_working_tree"]),
            "changed_or_untracked_pins": len([row for row in details if row["state"] != "NON_BLOB_IDENTITY_FORMAT"]),
            "details": details,
            "action": "pins left unchanged; refreshing a pin without a reviewer record would claim an unperformed review"}


def register_ids(root: Path) -> set[str]:
    """The controlled register is the coverage denominator, not the assessment file."""
    ids = set()
    for relative, key in REGISTER:
        path = root / relative
        if not path.is_file():
            raise ValueError("missing controlled register: " + relative)
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                value = (row.get(key) or "").strip()
                if not value or value in ids:
                    raise ValueError(f"missing or duplicate identity {value!r} in {relative}")
                ids.add(value)
    return ids


def coverage(links: list, records: list, register: set[str], blobs: dict[str, str]) -> dict:
    mapped = {link["requirement_id"] for link in links}
    tracked = {link["requirement_id"] for link in links
               if link.get("source_paths") and all(path in blobs for path in link["source_paths"])}
    assessed = {record["requirement_id"] for record in records}
    return {"register_total": len(register),
            "mapped": len(mapped & register),
            "mapped_with_tracked_source": len(tracked & register),
            "unmapped": len(register - mapped),
            "links_outside_register": len(mapped - register),
            "assessments_outside_register": len(assessed - register),
            "denominator": "controlled register rows in " + ", ".join(path for path, _ in REGISTER)}


def mapping_note(rid: str, disposition: str, alloc: dict) -> str:
    """State what this tool did; never attribute an inspection or verification to it."""
    component = alloc.get("component", "unallocated")
    parts = [f"Tool-generated candidate mapping for {rid} from the {component} component template"]
    if alloc.get("interfaces"):
        parts.append("interfaces " + ", ".join(alloc["interfaces"]))
    if alloc.get("gate"):
        parts.append("gate " + alloc["gate"])
    parts.append("scope " + str(alloc.get("scope", "P")))
    parts.append({
        "NOT_DEMONSTRATED": "assessment record states integrated execution not demonstrated",
        "NOT_VERIFIED": "assessment record states independent verification pending",
        "EXTERNAL_GATE": "assessment record requires an external gate or independent review",
        "PHYSICAL_GATE": "assessment record requires physical hardware verification",
        "PARTIAL": "assessment record states partial implementation; this tool inspected no source",
    }.get(disposition, "assessment record disposition " + str(disposition) + "; this tool inspected no source"))
    parts.append("no source inspection, test execution or review was performed by this tool")
    return "; ".join(parts) + "."


def current_allocation(root: Path) -> dict[str, str]:
    allocation = {}
    base = root / "docs/architecture/traceability"
    for filename, key in (("requirements-traceability.csv", "Requirement_ID"),
                          ("clause-traceability.csv", "Clause_ID")):
        with (base / filename).open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                rid = (row.get(key) or "").strip()
                if not rid or rid in allocation:
                    raise ValueError("missing or duplicate allocation identity: " + rid)
                allocation[rid] = (row.get("Component_ID") or "").strip()
    return allocation


def link_problems(link, blobs):
    problems = []
    for field in ("design", "scope"):
        value = link.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(field + " missing")
    if link.get("design") not in blobs:
        problems.append("design not tracked")
    for field in ("source_paths", "test_paths"):
        paths = link.get(field)
        if not isinstance(paths, list) or any(not isinstance(p, str) or p not in blobs for p in paths):
            problems.append(field + " not fully tracked")
        elif len(paths) != len(set(paths)):
            problems.append(field + " duplicate")
    workflow = link.get("workflow")
    if workflow is not None and (not isinstance(workflow, str) or workflow not in blobs):
        problems.append("current workflow not tracked")
    return problems


def build_candidate_links(records: list, links: list, blobs: dict[str, str], allocation=None) -> tuple[list, list]:
    """Propose only from unambiguous current-register templates; never copy retired anchors."""
    allocation = allocation or {}
    mapped = {link["requirement_id"] for link in links}
    templates = {}
    for link in links:
        component = allocation.get(link["requirement_id"])
        if not component or component == "-" or link_problems(link, blobs):
            continue
        if not link.get("source_paths") or not link.get("workflow"):
            continue
        template = {"design": link["design"], "source_paths": sorted(link["source_paths"]),
                    "test_paths": sorted(link["test_paths"]), "workflow": link["workflow"]}
        templates.setdefault(component, {})[json.dumps(template, sort_keys=True)] = template
    generated, skipped = [], []
    for record in records:
        rid = record["requirement_id"]
        if rid in mapped:
            continue
        component = allocation.get(rid, "")
        choices = templates.get(component, {})
        if len(choices) != 1:
            skipped.append({"requirement_id": rid, "component": component,
                            "reason": "no unambiguous current component mapping template"})
            continue
        template = next(iter(choices.values()))
        generated.append({"requirement_id": rid, **template,
                          "scope": mapping_note(rid, record.get("disposition", ""), {"component": component}),
                          "workflow_test_refs": []})
    return generated, skipped


def compare_candidate_mappings(records: list, links: list, blobs: dict[str, str]) -> dict:
    """List structural review work; never replace historical links or pins."""
    current = {link["requirement_id"]: link for link in links}
    if len(current) != len(links):
        raise ValueError("duplicate current candidate identity")
    seen = set()
    details, counts, changed_fields = [], Counter(), Counter()
    by_name = {}
    for path in blobs:
        by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)

    def paths(link):
        if link is None:
            return set()
        return {p for p in (link.get("design"), *link.get("source_paths", []),
                            *link.get("test_paths", [])) if p}

    def mapped_paths(link):
        return paths(link) | ({link["workflow"]} if link and link.get("workflow") else set())

    for record in sorted(records, key=lambda row: row["requirement_id"]):
        rid = record["requirement_id"]
        if rid in seen:
            raise ValueError("implementation-assessments.json records[]: duplicate assessment identity "
                             + repr(rid) + "; expected one record per requirement id")
        seen.add(rid)
        historical = record.get("candidate_link")
        candidate = current.get(rid)
        pins = set(record.get("reviewed_files", {}))
        missing_pins = sorted(pins - blobs.keys())
        missing_historical = sorted(mapped_paths(historical) - blobs.keys())
        missing_current = sorted(mapped_paths(candidate) - blobs.keys())
        unpinned = sorted(paths(candidate) - pins)
        fields = []
        if historical is not None and candidate is not None:
            for field in ("design", "source_paths", "test_paths", "workflow", "scope"):
                before, after = historical.get(field), candidate.get(field)
                if field in ("source_paths", "test_paths"):
                    before = sorted(before or [])
                    after = sorted(after or [])
                if before != after:
                    fields.append(field)
        changed_fields.update(fields)
        flags = []
        for condition, flag in ((historical is None, "HISTORICAL_LINK_ABSENT"),
                                (candidate is None, "CURRENT_LINK_ABSENT"),
                                (bool(fields), "MAPPING_CHANGED"),
                                (bool(missing_pins), "HISTORICAL_PIN_PATH_MISSING"),
                                (bool(missing_historical), "HISTORICAL_LINK_PATH_MISSING"),
                                (bool(missing_current), "CURRENT_LINK_PATH_MISSING"),
                                (bool(unpinned), "CURRENT_ARTIFACT_UNPINNED")):
            if condition:
                flags.append(flag)
        if flags:
            counts.update(flags)
            obsolete = sorted(set(missing_pins + missing_historical))
            details.append({"requirement_id": rid, "flags": flags, "changed_fields": fields,
                            "missing_reviewed_paths": missing_pins,
                            "missing_historical_link_paths": missing_historical,
                            "missing_current_link_paths": missing_current,
                            "current_artifacts_without_review_pins": unpinned,
                            "relocation_hints": {p: sorted(by_name.get(p.rsplit("/", 1)[-1], []))
                                                 for p in obsolete}})
    return {"records": len(records), "records_with_structural_gaps": len(details),
            "gap_counts": dict(sorted(counts.items())),
            "changed_field_counts": dict(sorted(changed_fields.items())),
            "details": details,
            "limitations": "Filename matches are discovery hints, not identity or semantic equivalence; "
                           "structural agreement is not review freshness or acceptance."}


def build_report(root: Path, head: str, blobs: dict[str, str], records: list, links: list,
                 register: set[str]) -> dict:
    allocation = current_allocation(root)
    generated, skipped = build_candidate_links(records, links, blobs, allocation)
    return {"schema": "zarc.assessment-pin-reconciliation-report/1", "source_commit": head,
            "assessment_records": len(records),
            "review_bases": compare_review_bases(records, head),
            "file_pins": compare_file_pins(records, blobs, root),
            "mapping_drift": compare_candidate_mappings(records, links, blobs),
            "coverage": coverage(links, records, register, blobs),
            "candidate_links_generated": generated, "candidate_links_skipped": skipped,
            "existing_link_problems": {link["requirement_id"]: problems for link in links
                                       if (problems := link_problems(link, blobs))},
            "controlled_writes": [],
            "limitations": ["Recorded review bases and pins are left exactly as reviewed; this report is not a review.",
                            "A stale review requires a new reviewer record, not a rewritten base or digest.",
                            "Generated candidate mappings are template joins and record no inspection or acceptance."]}


def write_json(path: Path, payload) -> None:
    path.write_bytes((json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)


def load_controlled(root: Path) -> tuple[list, list]:
    records = read_json(root / ASSESSMENTS_REL)["records"]
    links = read_json(root / LINKS_REL)["links"]
    for rows in (records, links):
        identities = [row.get("requirement_id") for row in rows]
        if any(not isinstance(identity, str) or not identity for identity in identities) or len(identities) != len(set(identities)):
            raise ValueError("missing or duplicate assessment or link identity")
    return records, links


def summarize(report: dict) -> None:
    bases = report["review_bases"]
    print("HEAD: " + report["source_commit"])
    print(f"Review bases unchanged: {bases['reviewed_base_diverging']} reviewed_base and "
          f"{bases['allocation_review_base_diverging']} allocation_review_base records differ from HEAD; "
          "moving a base requires a new reviewer record.")
    pins = report["file_pins"]
    print("Recorded pins by identity state: " + json.dumps(pins["pin_states"], sort_keys=True)
          + f"; {pins['pins_still_matching_working_tree']} historical pins still match the working tree")
    cover = report["coverage"]
    share = (f"{100 * cover['mapped_with_tracked_source'] / cover['register_total']:.1f}%"
             if cover["register_total"] else "n/a: the controlled register carries no rows")
    print(f"Candidate mappings with tracked source: {cover['mapped_with_tracked_source']}/"
          f"{cover['register_total']} "
          f"({share}); the denominator is the "
          + cover["denominator"])
    print(f"Candidate mappings without any tracked source path: "
          f"{cover['mapped'] - cover['mapped_with_tracked_source']}; register entries with no mapping: "
          f"{cover['unmapped']}; mappings outside the register: {cover['links_outside_register']}")
    print(f"Candidate links generated: {len(report['candidate_links_generated'])}; skipped for no template or "
          f"untracked paths: {len(report['candidate_links_skipped'])}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true",
                        help="write the controlled candidate link register; requires a clean tracked checkout")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="dry-run report directory, under build/ (default: build/reconcile-assessment-pins)")
    args = parser.parse_args(argv)
    root = REPO_ROOT
    out = resolve_report_path(args.out, root, usage=parser.error)
    head = current_head(root)
    blobs = committed_blob_identities(root)
    records, links = load_controlled(root)
    report = build_report(root, head, blobs, records, links, register_ids(root))
    report["mode"] = "apply" if args.apply else "dry-run"
    report["tracked_checkout_clean"] = tracked_checkout_is_clean(root)
    summarize(report)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "reconciliation-report.json", report)
    write_json(out / "candidate-links-proposed.json", {"schema": 1, "links": report["candidate_links_generated"]})
    if not args.apply:
        print("Dry run: controlled documents not modified; the report is under "
              + out.relative_to(root).as_posix() + ". Re-run with --apply from a clean checkout "
              "to append only the generated candidate links.")
        return 0
    if not report["tracked_checkout_clean"]:
        print("REFUSED: --apply writes controlled documents only from a clean tracked checkout; "
              "the dry-run report under build/ is unchanged.", file=sys.stderr)
        return 2
    if current_head(root) != head or not tracked_checkout_is_clean(root):
        print("REFUSED: checkout changed before apply.", file=sys.stderr)
        return 2
    if report["candidate_links_generated"]:
        links_data = read_json(root / LINKS_REL)
        links_data["links"].extend(report["candidate_links_generated"])
        write_json(root / LINKS_REL, links_data)
        report["controlled_writes"] = [LINKS_REL]
        write_json(out / "reconciliation-report.json", report)
        print(f"Applied: appended {len(report['candidate_links_generated'])} candidate links to {LINKS_REL}")
    else:
        print("Applied: no candidate link was missing; no controlled document changed.")
    print("Assessment records were not written: review bases and file pins may not be refreshed by this tool.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

