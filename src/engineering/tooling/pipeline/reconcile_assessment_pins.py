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
mapping is genuinely missing or its artifact references no longer resolve.

Candidate mappings are never assembled from a table maintained in this file. The
template for a component is derived on every run from two controlled registers: the
current architecture allocation of each requirement (docs/architecture/5.0.0/
traceability/requirements-traceability.csv) and the reviewed candidate link register.
A component with nothing to draw on has no template, and a template whose own
artifacts do not resolve is refused rather than partially applied, so no path and no
verification workflow is ever invented here.
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
ASSESSMENTS_REL = "docs/design/engineering-services/implementation-assessments.json"
LINKS_REL = "docs/design/engineering-services/candidate-implementation-links.json"
ALLOCATION_REL = "docs/architecture/5.0.0/traceability/requirements-traceability.csv"
REGISTER = (("docs/requirements/5.0.0/requirements.csv", "ID"),
            ("docs/requirements/5.0.0/clauses.csv", "Clause_ID"))
DEFAULT_OUT = Path("build") / "reconcile-assessment-pins"
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
REVIEW_BASE_FIELDS = ("reviewed_base", "allocation_review_base")
ARTIFACT_FIELDS = ("design", "workflow", "source_paths", "test_paths")


def strict_object(pairs):
    """A repeated JSON field silently keeps whichever value came last."""
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate JSON field: " + key)
        seen[key] = value
    return seen


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=strict_object)


def write_json(path: Path, payload) -> None:
    path.write_bytes((json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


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
            raise ValueError("unmerged checkout index")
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
                # The consumer marks every non-SHA-1 pin permanently stale, so a
                # recorded SHA-256 content hash can never satisfy it.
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
    """The controlled register is the coverage denominator, not the assessment file.

    A requirement or clause identity recorded twice in one register is refused: the
    union into a set would silently shrink the denominator and hide a duplicate row.
    """
    ids = set()
    for relative, key in REGISTER:
        path = root / relative
        if not path.is_file():
            raise ValueError("missing controlled register: " + relative)
        seen = set()
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                value = (row.get(key) or "").strip()
                if not value:
                    continue
                if value in seen:
                    raise ValueError(f"duplicate identity {value} in {relative}")
                seen.add(value)
        ids |= seen
    return ids


def current_allocation(root: Path) -> dict[str, str]:
    """Requirement to component, from the controlled architecture allocation register.

    A requirement allocated to two different components is refused rather than
    resolved by whichever row happened to be read last.
    """
    path = root / ALLOCATION_REL
    if not path.is_file():
        raise ValueError("missing controlled allocation register: " + ALLOCATION_REL)
    allocation = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rid = (row.get("Requirement_ID") or "").strip()
            if not rid:
                continue
            component = (row.get("Component_ID") or "").strip()
            if rid in allocation and allocation[rid] != component:
                raise ValueError(f"conflicting current allocations for {rid}: "
                                 f"{allocation[rid]!r} and {component!r}")
            allocation[rid] = component
    return allocation


def withdrawn_workflows(document: dict) -> set[str]:
    """Workflows deliberately withdrawn; a reference to one is recorded, not resolved."""
    withdrawn = document.get("withdrawn_workflows", {})
    if not isinstance(withdrawn, dict):
        raise ValueError("withdrawn_workflows must be a mapping")
    return set(withdrawn)


def validate_link(link: dict, blobs: dict[str, str], withdrawn=()) -> list[str]:
    """Every referenced artifact must resolve in this revision or be a declared withdrawal."""
    problems = []
    for field in ("requirement_id", "design", "workflow", "scope"):
        value = link.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(field + " is missing")
    if problems:
        return problems
    if link["design"] not in blobs:
        problems.append("design not tracked: " + link["design"])
    for key in ("source_paths", "test_paths"):
        paths = link.get(key)
        if not isinstance(paths, list):
            problems.append(key + " is not a list")
            continue
        if len(set(paths)) != len(paths):
            problems.append(key + " repeats a path")
        problems.extend(f"{key} not tracked: {path}" for path in paths if path not in blobs)
    workflow = link["workflow"]
    if workflow not in withdrawn and workflow not in blobs:
        problems.append("workflow neither tracked nor withdrawn: " + workflow)
    return problems


def coverage(links: list, records: list, register: set[str], blobs: dict[str, str],
             withdrawn=()) -> dict:
    mapped = {link.get("requirement_id") for link in links}
    tracked = {link.get("requirement_id") for link in links
               if link.get("source_paths") and all(path in blobs for path in link["source_paths"])}
    valid = {link.get("requirement_id") for link in links
             if not validate_link(link, blobs, withdrawn)}
    assessed = {record["requirement_id"] for record in records}
    return {"register_total": len(register),
            "mapped": len(mapped & register),
            "mapped_with_tracked_source": len(tracked & register),
            "mapped_with_valid_references": len(valid & register),
            "invalid_reference_requirements": sorted(mapped - valid),
            "unmapped": len(register - mapped),
            "links_outside_register": len(mapped - register),
            "assessments_outside_register": len(assessed - register),
            "denominator": "controlled register rows in " + ", ".join(path for path, _ in REGISTER)}


def allocation_divergence(records: list, allocation: dict[str, str]) -> dict:
    """Where the review's recorded component and the current allocation disagree.

    The recorded component is evidence of what the reviewer inspected; it is not
    silently re-attributed, and a new candidate mapping follows the current register.
    """
    rows = []
    for record in records:
        rid = record.get("requirement_id")
        recorded = (record.get("reviewed_allocation") or {}).get("component", "")
        current = allocation.get(rid, "")
        if recorded and current and recorded != current:
            rows.append({"requirement_id": rid, "recorded": recorded, "current": current})
    return {"records": len(records), "diverging": len(rows), "details": rows,
            "action": "new candidate mappings follow the current allocation; recorded reviews are untouched"}


def mapping_note(rid: str, disposition: str, alloc: dict) -> str:
    """State what this tool did; never attribute an inspection or verification to it."""
    component = alloc.get("component") or "unallocated"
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


def artifact_templates(records: list, links: list, allocation: dict[str, str],
                       blobs: dict[str, str], withdrawn=()) -> dict:
    """Derive each component's candidate artifact set from the controlled registers.

    Sources: the current architecture allocation (which component owns a requirement
    now) and the reviewed candidate link register (which artifacts those mappings
    reference). Only mappings whose own references resolve contribute, so one broken
    mapping cannot poison the template for every requirement of its component, and a
    withdrawn workflow is never re-proposed by a stale table.
    """
    recorded = {record.get("requirement_id") for record in records}
    components = defaultdict(lambda: {"design": Counter(), "source_paths": set(),
                                      "test_paths": set(), "workflows": Counter()})
    for link in links:
        component = allocation.get(link.get("requirement_id"))
        if not component or link.get("requirement_id") not in recorded:
            continue
        if validate_link(link, blobs, withdrawn):
            continue
        entry = components[component]
        if isinstance(link.get("design"), str):
            entry["design"][link["design"]] += 1
        for key in ("source_paths", "test_paths"):
            for path in link.get(key) or ():
                entry[key].add(path)
        if isinstance(link.get("workflow"), str):
            entry["workflows"][link["workflow"]] += 1
    templates = {}
    for component, entry in components.items():
        if not entry["design"]:
            continue
        templates[component] = {"design": entry["design"].most_common(1)[0][0],
                                "source_paths": sorted(entry["source_paths"]),
                                "test_paths": sorted(entry["test_paths"]),
                                "workflows": sorted(entry["workflows"])}
    return templates


def build_candidate_links(records: list, links: list, blobs: dict[str, str],
                          allocation: dict[str, str], withdrawn=()) -> tuple[list, list, list]:
    """Propose mappings for unmapped records and repairs for unresolvable ones.

    A template whose own artifacts do not resolve is refused whole rather than
    partially applied, so a missing source or test path is reported instead of
    silently dropped. Returns (generated, repairs, skipped).
    """
    templates = artifact_templates(records, links, allocation, blobs, withdrawn)
    existing = {link.get("requirement_id"): link for link in links}
    generated, repairs, skipped = [], [], []
    for record in records:
        rid = record["requirement_id"]
        current = existing.get(rid)
        if current is not None and not validate_link(current, blobs, withdrawn):
            continue
        component = allocation.get(rid, "")
        if not component:
            skipped.append({"requirement_id": rid, "component": "",
                            "reason": "no current architecture allocation for this requirement"})
            continue
        template = templates.get(component)
        if template is None:
            skipped.append({"requirement_id": rid, "component": component,
                            "reason": "no candidate template derived from the controlled registers"})
            continue
        problems = []
        if template["design"] not in blobs:
            problems.append("design not tracked: " + template["design"])
        for key in ("source_paths", "test_paths"):
            missing = [path for path in template[key] if path not in blobs]
            if missing:
                problems.append(key + " not tracked: " + ", ".join(missing))
        if not template["source_paths"]:
            problems.append("derived template has no candidate source path")
        if len(template["workflows"]) != 1:
            problems.append("derived template does not name exactly one verification workflow: "
                            + (", ".join(template["workflows"]) or "none"))
        if problems:
            skipped.append({"requirement_id": rid, "component": component,
                            "reason": "; ".join(problems)})
            continue
        alloc = {"component": component}
        entry = {"requirement_id": rid, "design": template["design"],
                 "source_paths": list(template["source_paths"]),
                 "test_paths": list(template["test_paths"]),
                 "workflow": template["workflows"][0],
                 "scope": mapping_note(rid, record.get("disposition", ""), alloc),
                 "workflow_test_refs": []}
        (repairs if current is not None else generated).append(entry)
    return generated, repairs, skipped


def build_report(root: Path, head: str, blobs: dict[str, str], records: list, links: list,
                 register: set[str], allocation: dict[str, str], withdrawn=()) -> dict:
    generated, repairs, skipped = build_candidate_links(records, links, blobs, allocation, withdrawn)
    return {"schema": "zarc.assessment-pin-reconciliation-report/2", "source_commit": head,
            "assessment_records": len(records),
            "review_bases": compare_review_bases(records, head),
            "file_pins": compare_file_pins(records, blobs, root),
            "allocation_divergence": allocation_divergence(records, allocation),
            "coverage": coverage(links, records, register, blobs, withdrawn),
            "candidate_links_generated": generated,
            "candidate_links_repaired": repairs,
            "candidate_links_skipped": skipped,
            "template_source": ("derived per run from " + ALLOCATION_REL + " and " + LINKS_REL
                                + "; no artifact path or workflow is held in this tool"),
            "controlled_writes": [],
            "limitations": ["Recorded review bases and pins are left exactly as reviewed; this report is not a review.",
                            "A stale review requires a new reviewer record, not a rewritten base or digest.",
                            "Generated candidate mappings are register joins and record no inspection or acceptance.",
                            "A withdrawn verification workflow stays a recorded reference; it is not verified evidence."]}


def load_controlled(root: Path) -> tuple[list, list, set[str]]:
    assessments = read_json(root / ASSESSMENTS_REL)
    document = read_json(root / LINKS_REL)
    records = assessments["records"]
    links = document["links"]
    for rows, kind in ((records, "assessment record"), (links, "candidate link")):
        seen = set()
        for row in rows:
            rid = row.get("requirement_id")
            if not isinstance(rid, str) or not rid:
                raise ValueError("incomplete " + kind)
            if rid in seen:
                raise ValueError(f"duplicate {kind}: {rid}")
            seen.add(rid)
    return records, links, withdrawn_workflows(document)


def fresh_path(directory: Path, name: str) -> Path:
    """Never replace an earlier observation with a later run."""
    candidate = directory / name
    if not candidate.exists():
        return candidate
    stem, suffix = candidate.stem, candidate.suffix
    index = 2
    while True:
        candidate = directory / f"{stem}-{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def append_observation(directory: Path, report: dict, report_path: Path) -> None:
    """Append-only index of every run, so no earlier observation is lost."""
    cover = report["coverage"]
    entry = {"source_commit": report["source_commit"], "mode": report.get("mode"),
             "report": report_path.name,
             "records": report["assessment_records"],
             "mapped_with_valid_references": cover["mapped_with_valid_references"],
             "register_total": cover["register_total"],
             "generated": len(report["candidate_links_generated"]),
             "repaired": len(report["candidate_links_repaired"]),
             "controlled_writes": report["controlled_writes"]}
    with (directory / "observation-history.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")


def publish(root: Path, report_path: Path, report: dict) -> None:
    """Publish the controlled register and the report that records it as one outcome.

    The register is replaced first and the report second, so the report can never
    claim a write that did not happen; a failed second step leaves the register
    authoritative and the next run regenerates the report.
    """
    target = root / LINKS_REL
    document = read_json(target)
    replacements = {item["requirement_id"]: item
                    for item in report["candidate_links_repaired"]}
    updated = [replacements.get(link.get("requirement_id"), link) for link in document["links"]]
    occupied = {link.get("requirement_id") for link in updated}
    for item in report["candidate_links_generated"]:
        if item["requirement_id"] in occupied:
            raise ValueError("generated mapping collides with an existing link: " + item["requirement_id"])
        updated.append(item)
    document["links"] = updated
    staged = target.with_name(target.name + ".staged")
    staged.write_bytes((json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if read_json(staged)["links"] != document["links"]:
        staged.unlink()
        raise ValueError("staged candidate link register does not round-trip")
    staged_report = report_path.with_name(report_path.name + ".staged")
    write_json(staged_report, report)
    os.replace(staged, target)
    os.replace(staged_report, report_path)


def summarize(report: dict) -> None:
    bases = report["review_bases"]
    print("HEAD: " + report["source_commit"])
    print(f"Review bases unchanged: {bases['reviewed_base_diverging']} reviewed_base and "
          f"{bases['allocation_review_base_diverging']} allocation_review_base records differ from HEAD; "
          "moving a base requires a new reviewer record.")
    pins = report["file_pins"]
    print("Recorded pins by identity state: " + json.dumps(pins["pin_states"], sort_keys=True)
          + f"; {pins['pins_still_matching_working_tree']} historical pins still match the working tree")
    divergence = report["allocation_divergence"]
    print(f"Current allocation disagrees with the recorded review component for "
          f"{divergence['diverging']}/{divergence['records']} records; recorded reviews are untouched.")
    cover = report["coverage"]
    print(f"Candidate mappings with tracked source: {cover['mapped_with_tracked_source']}/"
          f"{cover['register_total']} "
          f"({100 * cover['mapped_with_tracked_source'] / cover['register_total']:.1f}%); the denominator is the "
          + cover["denominator"])
    print(f"Candidate mappings whose design, source, test and workflow references all resolve: "
          f"{cover['mapped_with_valid_references']}/{cover['register_total']}; "
          f"{len(cover['invalid_reference_requirements'])} mappings name at least one unresolved artifact")
    print(f"Candidate mappings without any tracked source path: "
          f"{cover['mapped'] - cover['mapped_with_tracked_source']}; register entries with no mapping: "
          f"{cover['unmapped']}; mappings outside the register: {cover['links_outside_register']}")
    print(f"Candidate links generated: {len(report['candidate_links_generated'])}; repairs proposed: "
          f"{len(report['candidate_links_repaired'])}; skipped for no template or unresolved paths: "
          f"{len(report['candidate_links_skipped'])}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true",
                        help="write the controlled candidate link register; requires a clean tracked checkout")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="dry-run report directory, under build/ (default: build/reconcile-assessment-pins)")
    args = parser.parse_args(argv)
    root = REPO_ROOT
    out = (root / args.out).resolve()
    if not out.is_relative_to((root / "build").resolve()):
        parser.error("output must be under build/")
    # Collect the revision and index only after the checkout state that produced them
    # is known, and recheck the revision once every input has been processed.
    head_before = current_head(root)
    blobs = committed_blob_identities(root)
    records, links, withdrawn = load_controlled(root)
    register = register_ids(root)
    allocation = current_allocation(root)
    head_after = current_head(root)
    clean = tracked_checkout_is_clean(root)
    report = build_report(root, head_after, blobs, records, links, register, allocation, withdrawn)
    report["mode"] = "apply" if args.apply else "dry-run"
    report["tracked_checkout_clean"] = clean
    report["input_revision"] = {"initial": head_before, "final": head_after,
                                "stable": head_before == head_after}
    summarize(report)
    out.mkdir(parents=True, exist_ok=True)
    report_path = fresh_path(out, "reconciliation-report.json")
    proposed_path = fresh_path(out, "candidate-links-proposed.json")
    if head_before != head_after:
        write_json(report_path, report)
        append_observation(out, report, report_path)
        print("REFUSED: the checkout revision changed while the inputs were processed; this report "
              "is advisory only and no controlled document was written.", file=sys.stderr)
        return 2
    if not args.apply:
        write_json(report_path, report)
        write_json(proposed_path, {"schema": 1,
                                   "generated": report["candidate_links_generated"],
                                   "repairs": report["candidate_links_repaired"]})
        append_observation(out, report, report_path)
        print("Dry run: controlled documents not modified; the report is under "
              + report_path.relative_to(root).as_posix() + ". Re-run with --apply from a clean checkout "
              "to append only the generated candidate links and replace only unresolvable ones.")
        return 0
    if not clean:
        write_json(report_path, report)
        append_observation(out, report, report_path)
        print("REFUSED: --apply writes controlled documents only from a clean tracked checkout; "
              "the dry-run report under build/ is unchanged.", file=sys.stderr)
        return 2
    pending = report["candidate_links_generated"] + report["candidate_links_repaired"]
    if not pending:
        write_json(report_path, report)
        write_json(proposed_path, {"schema": 1, "generated": [], "repairs": []})
        append_observation(out, report, report_path)
        print("Applied: no candidate mapping was missing or unresolved; no controlled document changed.")
    else:
        report["controlled_writes"] = [LINKS_REL]
        publish(root, report_path, report)
        append_observation(out, report, report_path)
        print(f"Applied: {len(report['candidate_links_generated'])} candidate links appended and "
              f"{len(report['candidate_links_repaired'])} unresolvable mappings replaced in {LINKS_REL}")
    print("Assessment records were not written: review bases and file pins may not be refreshed by this tool.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
