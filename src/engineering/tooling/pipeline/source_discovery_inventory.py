"""Inventory every tracked artifact against explicit implementation links."""
# SPDX-License-Identifier: Apache-2.0
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
import re
import subprocess

from engineering.output_policy import add_read_only_option, dry_run_notice, resolve_report_path
from engineering.pipeline.generate_implementation_register import make
from engineering.pipeline.record_unit_execution import checkout_identity
from engineering.services.configuration_applicability import CLAUSE_ROWS, REGISTER_ROWS

AREAS = frozenset(("src", "tests", "simulation", "interfaces", ".github", "website"))


def tracked_blobs(root, revision):
    """Use the pinned Git tree, not a filesystem glob or an inferred filename."""
    raw = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", "--full-tree", revision], cwd=root)
    entries = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, kind, digest = metadata.decode("ascii").split()
        path = name.decode("utf-8")
        if path in entries or kind not in ("blob", "commit"):
            raise ValueError("duplicate or unsupported tracked artifact")
        entries[path] = {"mode": mode, "kind": kind, "git_object": digest}
    return entries


def inventory(register, entries):
    """Report links and a complete review queue; never infer functional absence."""
    if (register["schema"] != "zarc.implementation-register/1"
            or register["acceptance"] != "NOT RUN"):
        raise ValueError("unsupported register identity")
    revision = register["source_commit"]
    manifest = register["requirements_manifest_sha256"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"[a-f0-9]{64}", manifest):
        raise ValueError("invalid source or manifest identity")
    ids = {row["id"] for row in register["rows"]}
    if len(ids) != len(register["rows"]):
        raise ValueError("duplicate obligation identity")
    reverse = defaultdict(lambda: defaultdict(set))

    def link(path, role, rid):
        if path not in entries:
            raise ValueError("link outside tracked inventory: " + path)
        reverse[path][role].add(rid)

    for row in register["rows"]:
        if row["acceptance"] != "NOT RUN":
            raise ValueError("acceptance is not discovery evidence")
        candidate = row["candidate"] or {}
        extra = candidate.get("additional_links", {})
        for path in candidate.get("paths", []):
            link(path, "candidate_source", row["id"])
        for path in extra.get("source_paths", []):
            link(path, "explicit_source", row["id"])
        for path in extra.get("test_paths", []):
            link(path, "explicit_test", row["id"])
        for path in {candidate.get("design"), extra.get("design")} - {None}:
            link(path, "design", row["id"])
        if extra.get("workflow"):
            link(extra["workflow"], "workflow", row["id"])
        for ref in extra.get("workflow_test_refs", []):
            link(ref.get("workflow", extra["workflow"]), "workflow", row["id"])
    discovered = set()
    for entry in register.get("discovery_only", []):
        rid = entry["id"]
        if rid not in ids or rid in discovered:
            raise ValueError("unknown or duplicate discovery-only identity: " + rid)
        discovered.add(rid)
        for path in entry["source_paths"]:
            link(path, "discovery_source", rid)
        for path in entry["test_paths"]:
            link(path, "discovery_test", rid)
        link(entry["design"], "discovery_design", rid)
        extra = entry["candidate_link"]
        if extra["workflow"]:
            link(extra["workflow"], "discovery_workflow", rid)
        for ref in extra.get("workflow_test_refs", []):
            link(ref.get("workflow", extra["workflow"]), "discovery_workflow", rid)
    files = []
    summary = defaultdict(Counter)
    for path, obj in sorted(entries.items()):
        if not re.fullmatch(r"[a-f0-9]{40}", obj["git_object"]):
            raise ValueError("invalid tracked object identity")
        top = path.split("/", 1)[0]
        area = top if top in AREAS or top == "docs" else "other"
        roles = {role: sorted(values) for role, values in sorted(reverse[path].items())}
        state = "LINK_PRESENT" if roles else "NO_DIRECT_LINK"
        files.append({"path": path, **obj, "area": area, "links": roles,
                      "link_state": state, "semantic_review": "NOT REVIEWED",
                      "implementation_disposition": "NOT ASSESSED"})
        summary[area][state] += 1
    return {"schema": "zarc.source-discovery-inventory/1", "source_commit": revision,
            "requirements_manifest_sha256": manifest, "tracked_files": len(files),
            "obligations": len(ids), "areas": {area: dict(sorted(counts.items()))
                                             for area, counts in sorted(summary.items())},
            "files": files, "semantic_review_complete": False, "acceptance": "NOT RUN",
            "limitations": ["A direct link is not complete semantic traceability.",
                            "No direct link does not prove missing functionality.",
                            "Every tracked object remains subject to review; generated reports do not certify review."]}



NATIVE_SUFFIXES = frozenset((".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"))
CANDIDATE_PATH = "docs/design/engineering-services/candidate-implementation-links.json"


def native_runtime_path(path):
    parts = Path(path).parts
    return (path.startswith("src/runtime/") and Path(path).suffix.lower() in NATIVE_SUFFIXES
            and not {"tests", "zephyr-tests"}.intersection(parts)
            and not Path(path).name.startswith("test_"))


def candidate_preflight(candidate, entries, revision):
    """Report raw link defects even when strict register generation cannot run.

    Missing references remain missing. This is discovery, not a replacement
    for the validated register, test execution or semantic assessment.
    """
    if candidate.get("schema") != 1 or not isinstance(candidate.get("links"), list):
        raise ValueError("unsupported candidate link format")
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("invalid source revision")
    tracked = {path for path, obj in entries.items() if obj["kind"] == "blob"}
    reverse = defaultdict(set)
    missing = defaultdict(lambda: defaultdict(set))
    rows = []
    seen = set()
    missing_test_refs = 0

    def inspect(path, role, rid):
        if not isinstance(path, str) or not path:
            raise ValueError("invalid candidate path")
        if path not in tracked:
            missing[path][role].add(rid)
            return False
        return True

    for item in candidate["links"]:
        rid = item["requirement_id"]
        if not isinstance(rid, str) or not rid or rid in seen:
            raise ValueError("duplicate or invalid candidate identity")
        seen.add(rid)
        for key in ("source_paths", "test_paths"):
            values = item[key]
            if (not isinstance(values, list) or
                    any(not isinstance(value, str) or not value for value in values)
                    or len(values) != len(set(values))):
                raise ValueError("invalid candidate path list: " + rid)
        design_ok = inspect(item["design"], "design", rid)
        unassigned_workflow = item["workflow"] is None and bool(item.get("retired_workflow"))
        workflow_ok = unassigned_workflow or inspect(item["workflow"], "primary_workflow", rid)
        absent_sources = []
        native_sources = []
        for path in item["source_paths"]:
            if not inspect(path, "source", rid):
                absent_sources.append(path)
            elif native_runtime_path(path):
                native_sources.append(path)
                reverse[path].add(rid)
        absent_tests = [path for path in item["test_paths"]
                        if not inspect(path, "test", rid)]
        absent_refs = []
        for test_ref in item.get("workflow_test_refs", []):
            path = test_ref.get("workflow", item["workflow"])
            if not inspect(path, "test_workflow", rid):
                absent_refs.append(path)
                missing_test_refs += 1
        rows.append({"id": rid, "native_source_paths": sorted(native_sources),
                     "missing_source_paths": sorted(absent_sources),
                     "missing_test_paths": sorted(absent_tests),
                     "missing_primary_workflow": not workflow_ok,
                     "unassigned_primary_workflow": unassigned_workflow,
                     "retired_workflow": item.get("retired_workflow"),
                     "retired_workflow_test_ref_count": len(item.get("retired_workflow_test_refs", [])),
                     "missing_design": not design_ok,
                     "missing_test_workflow_paths": sorted(set(absent_refs)),
                     "semantic_review": "NOT REVIEWED",
                     "implementation_disposition": "NOT ASSESSED"})
    native = [{"path": path, "git_object": entries[path]["git_object"],
               "explicit_source_ids": sorted(reverse[path])}
              for path in sorted(tracked) if native_runtime_path(path)]
    defects = [{"path": path, "roles": {role: sorted(ids)
                                        for role, ids in sorted(roles.items())}}
               for path, roles in sorted(missing.items())]
    affected = {rid for roles in missing.values() for ids in roles.values() for rid in ids}
    return {"schema": "zarc.candidate-link-preflight/1", "source_commit": revision,
            "candidate_records": len(rows), "affected_records": len(affected),
            "missing_primary_workflow_records": sum(row["missing_primary_workflow"] for row in rows),
            "missing_test_workflow_references": missing_test_refs,
            "unassigned_primary_workflow_records": sum(row["unassigned_primary_workflow"] for row in rows),
            "missing_paths": defects, "rows": sorted(rows, key=lambda row: row["id"]),
            "native_runtime_artifacts": native,
            "semantic_review_complete": False, "acceptance": "NOT RUN",
            "limitations": ["Only explicit candidate paths are screened, not functional completeness.",
                            "An unlinked native artifact is a review candidate, not an implementation defect by itself.",
                            "A tracked workflow path is not a validated job, selector or execution result."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    add_read_only_option(parser)
    parser.add_argument("--candidate-preflight", action="store_true",
                        help="report missing raw candidate references before strict register generation")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    out = resolve_report_path(args.out, Path(__file__).resolve().parents[4], usage=parser.error)
    revision = checkout_identity(root)
    if args.candidate_preflight:
        candidate = json.loads(subprocess.check_output(
            ["git", "show", f"{revision}:{CANDIDATE_PATH}"], cwd=root))
        report = candidate_preflight(candidate, tracked_blobs(root, revision), revision)
        if report["candidate_records"] != 426:
            raise ValueError("incomplete controlled candidate inventory")
    else:
        register = make(root)
        # The register projection covers every requirement and clause obligation. The
        # candidate figure above belongs to the assessment ledger and refreshes with it.
        if register["source_commit"] != revision or len(register["rows"]) != REGISTER_ROWS + CLAUSE_ROWS:
            raise ValueError("incomplete or changed controlled inventory")
        report = inventory(register, tracked_blobs(root, revision))
    if checkout_identity(root) != revision:
        raise ValueError("checkout changed during discovery")
    if not dry_run_notice(out, dry_run=args.dry_run):
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, sort_keys=True, indent=2)
            handle.write("\n")
    if args.candidate_preflight:
        print(f'{report["affected_records"]} candidate records have missing paths; semantic review remains open')
        return int(bool(report["missing_paths"] or report["unassigned_primary_workflow_records"]))
    print(f'{report["tracked_files"]} tracked artifacts inventoried; semantic review remains open')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
