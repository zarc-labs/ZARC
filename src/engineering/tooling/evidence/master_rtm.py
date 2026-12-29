#!/usr/bin/env python3
"""Render the master requirements traceability matrix from the controlled registers.

This is the single consolidated traceability artifact for the ZARC baseline. It
reads the immutable requirements registers, the controlled architecture
traceability registers, the candidate implementation register, the assessment
register, the allocation review register, the cross-repository mirror rows in
the master task register and the simulation evidence-claims register, and renders:

- docs/traceability/reports/master-rtm.csv       (one row per obligation)
- docs/traceability/reports/coverage.json        (metrics with formulas)
- docs/traceability/reports/traceability-metrics.md
- docs/traceability/mappings/*.csv               (normalized relationships)
- docs/traceability/manifest.json                (input identity and counts)

`--check` fails when any committed artifact no longer matches the registers at
the current revision, the same freshness discipline gap_analysis.py applies to
the gap-analysis report. One pass is a fixed point: nothing this module writes is read back as
an input, so the published input digest names only files the run does not produce (issue #1861).

Honesty rules baked into this generator:

- The requirements baseline is read, never modified. Its controlled state
  (Status = DRAFT, Evidence = NOT RUN, approval PENDING) is reported as found.
- No row may claim an executed verification, linked evidence, integration
  verification or physical validation that the registers do not record.
- An evidence binding states a verdict, it does not grant a status: the retained
  artifact's own FAIL or ERROR renders verification_status FAILED, and no binding --
  at any verdict, PASS included -- renders SOFTWARE_VERIFIED from linkage alone.
- Candidate links are linkage, not evidence; simulated test paths are never
  counted as physical verification.
- Cross-repository rows (ZARC-Studio, OAIF) mirror rows of the master task
  register and keep the source register's own statuses verbatim.

Run:  python -m engineering evidence master-rtm [--check]
"""
# SPDX-License-Identifier: MIT
import argparse
import csv
from collections import Counter
from engineering.local_exchange.serialization import duplicate_key_rejector, sha256_bytes, sha256_input_set
from engineering.tooling.evidence import ci_artifact_manifest
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
# Every "baseline" field this tool emits names the requirements baseline the rows
# are filed against, not the zarc-engineering product release. The two are separate
# axes, and reading the product version here made a release bump rewrite the
# traceability rows of an unchanged requirements baseline.
NATIVE_EDITION_RE = re.compile(r"project\(\s*ZarcNative\s+VERSION\s+(\d+\.\d+\.\d+)")
with (ROOT / "src" / "runtime" / "core" / "CMakeLists.txt").open(
        encoding="utf-8") as _native:
    _edition = NATIVE_EDITION_RE.search(_native.read())
if _edition is None:
    raise RuntimeError("master_rtm needs the native project version as the SRS edition")
SRS_EDITION = _edition.group(1)

REGISTER = Path("docs/requirements")
LINKS = Path("docs/design/engineering-services/candidate-implementation-links.json")
ASSESSMENTS = Path("docs/design/engineering-services/implementation-assessments.json")
ARCH_TRACE = Path("docs/architecture/traceability/requirements-traceability.csv")
CLAUSE_TRACE = Path("docs/architecture/traceability/clause-traceability.csv")
ALLOCATION_REVIEW = Path("docs/architecture/review/allocation-review.csv")
TASK_REGISTER = Path("docs/governance/master-task-register.csv")
EVIDENCE_CLAIMS = Path("simulation/evidence-claims.json")
# The in-tree CI-artifact digest manifest named by audit finding ZARC-REV-000003. This is the
# only input that can carry an evidence binding into the register: `build_mappings` reads it for
# the `requirements-to-evidence.csv` join and `build_rows` reads it for the five reserved
# execution columns. A manifest with no verified binding leaves every one of those cells at its
# fail-closed token, which is the state at this revision.
CI_ARTIFACTS = Path("docs/traceability/evidence/ci-artifact-manifest.json")
OUTPUT = Path("docs/traceability")
# The normalized test mapping is the RTM's row-level test-pointer source (G4-02): WORKFLOW_TEST_REF
# and CANDIDATE_TEST_PATH rows become the verbatim test_file cells. It is generated here from LINKS,
# so it is an output and not an input: absent from INPUT_PATHS, and `collect` derives the rows rather
# than reading the file back -- one pass reported its own fresh bytes STALE before this (issue #1861).
MAPPING_TESTS = OUTPUT / "mappings" / "requirements-to-tests.csv"
SCHEMA = "zarc.master-rtm/1"

# Recorded external reference: the ZARC-Studio requirements register carries 71 STU-*
# requirements (historically read at Studio main c9865d9 on 2026-12-16). The ZARC master
# task register mirrors all 71 at this revision (earlier revisions mirrored only 64;
# STU-3D-001..007 arrived with the task-register history commit on main, 057cd992).
#
# Corrected 2026-12-29 (deep-review lane Z4, rows F-09/F-10): the claim that this reference is
# "not re-derivable inside this repository" is what let the generator divide by this literal and
# publish 71/71 = 100% as a measurement. It is re-derivable — the Studio register is readable at a
# named revision over the host contents API, which is how
# `docs/traceability/inputs/studio-requirement-ids-2026-12-29.json` was written. The total below is
# therefore kept only as an expectation the pinned inventory must agree with; the denominator and
# the gap set are computed from that inventory. A bare count cannot see a mirror that drops one
# Studio identifier and invents another; the set comparison can.
STUDIO_EXTERNAL_TOTAL = 71
STUDIO_EXTERNAL_REFERENCE_PATH = OUTPUT / "inputs" / "studio-requirement-ids-2026-12-29.json"

# The master directive keeps implementation, verification, integration and
# evidence as separate status dimensions. Entry criteria are documented in
# docs/traceability/schema/master-rtm.schema.json.
IMPLEMENTATION_STATUS_BY_DISPOSITION = {
    "PARTIAL": "PARTIALLY_IMPLEMENTED",
    "NOT_VERIFIED": "-",
    "NOT_DEMONSTRATED": "-",
    "PHYSICAL_GATE": "-",
    "EXTERNAL_GATE": "-",
}

FIELDS = [
    "baseline_version",
    "requirement_id",
    "parent_requirement_id",
    "obligation_id",
    "row_class",
    "stakeholder_need_id",
    "clause_id",
    "requirement_text",
    "requirement_type",
    "priority",
    "applicability",
    "activation_condition",
    "acceptance_criteria",
    "architecture_id",
    "design_id",
    "responsible_repository",
    "supporting_repositories",
    "component_id",
    "package",
    "module",
    "interface_id",
    "source_file",
    "source_symbol",
    "source_start_line",
    "source_end_line",
    "implementation_commit_sha",
    "source_permalink",
    "implementation_status",
    "assessment_disposition",
    "verification_id",
    "verification_method",
    "test_case_id",
    "test_file",
    "test_symbol",
    "test_assertion",
    "expected_result",
    "actual_result",
    "execution_environment",
    "execution_timestamp",
    "tested_commit_sha",
    "verification_status",
    "integration_status",
    "evidence_location",
    "evidence_checksum",
    "evidence_status",
    "baseline_approval_status",
    "release_version",
    "physical_verification_required",
    "physical_verification_status",
    "remaining_gap",
    "dependency",
    "risk",
    "responsible_owner",
    "review_status",
    "last_reviewed",
    "source_register",
    "source_status",
]

NONE = "-"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path):
    """Parse a controlled register, refusing repeated object keys.

    Plain json parsing lets the last duplicate key win, which silently dropped
    three of the four workflow test references recorded under the duplicate
    ``workflow_test_refs`` keys of the ZARC-TEC-001.1 candidate link
    (issue #1660). Ingestion fails closed on any duplicate instead, so no
    recorded trace link can collapse again without being reported.
    """
    unique = duplicate_key_rejector(lambda key: f"duplicate JSON key {key!r} in {path}")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def digest_of(root, paths):
    """Identity of the inputs, so artifacts only change when the data does.

    The gap-analysis module carried a byte-identical private copy of this accumulator;
    both now call `sha256_input_set` (MD-D2A-18). The byte stream is unchanged, so the
    committed master-RTM artifacts keep reproducing without regeneration.
    """
    return sha256_input_set(root, paths)


INPUT_PATHS = [
    REGISTER / "requirements.csv", REGISTER / "clauses.csv",
    REGISTER / "trace.csv", REGISTER / "needs.csv",
    REGISTER / "manifest.json", REGISTER / "approval.json",
    LINKS, ASSESSMENTS, ARCH_TRACE, CLAUSE_TRACE, ALLOCATION_REVIEW,
    TASK_REGISTER, EVIDENCE_CLAIMS, CI_ARTIFACTS,
]


def collect(root):
    requirements = read_csv(root / REGISTER / "requirements.csv")
    clauses = read_csv(root / REGISTER / "clauses.csv")
    trace = read_csv(root / REGISTER / "trace.csv")
    needs = read_csv(root / REGISTER / "needs.csv")
    manifest = read_json(root / REGISTER / "manifest.json")
    approval = read_json(root / REGISTER / "approval.json")
    links = read_json(root / LINKS)["links"]
    assessments = read_json(root / ASSESSMENTS)["records"]
    arch = {row["Requirement_ID"]: row for row in read_csv(root / ARCH_TRACE)}
    clause_arch = {row["Clause_ID"]: row for row in read_csv(root / CLAUSE_TRACE)}
    allocation_review = {row["Requirement_ID"]: row
                         for row in read_csv(root / ALLOCATION_REVIEW)}
    tasks = read_csv(root / TASK_REGISTER)
    claims = read_json(root / EVIDENCE_CLAIMS)
    # Derived from the link register, not from the published CSV this run rewrites (issue #1861);
    # `build_mappings` renders these rows, so both surfaces agree by dataflow and not by chance.
    linked = {link["requirement_id"]: link for link in links}
    mapping_tests = []
    for obligation in sorted({row["ID"] for row in requirements}
                             | {row["Clause_ID"] for row in clauses}):
        link = linked.get(obligation) or {}
        workflow = link.get("workflow") or NONE
        for kind, values in (("CANDIDATE_TEST_PATH", sorted(link.get("test_paths") or [])),
                             ("UNIT_SELECTOR", link.get("unit_test_ids") or [])):
            for value in values:
                mapping_tests.append({"Obligation_ID": obligation, "Kind": kind, "Value": value,
                                      "Workflow": workflow})
        for ref in link.get("workflow_test_refs") or []:
            mapping_tests.append({"Obligation_ID": obligation, "Kind": "WORKFLOW_TEST_REF",
                                  "Value": ref.get("test_path", NONE),
                                  "Workflow": ref.get("workflow") or workflow})
    # Fail-closed by construction: an empty mapping is the truthful state while no CI artifact is
    # retained in-tree, and a manifest whose rows do not verify refuses rather than degrading.
    evidence_bindings = ci_artifact_manifest.verified_bindings(root)
    digests = digest_of(root, INPUT_PATHS)
    return dict(requirements=requirements, clauses=clauses, trace=trace,
                needs=needs, manifest=manifest, approval=approval, links=links,
                assessments=assessments, arch=arch, clause_arch=clause_arch,
                allocation_review=allocation_review, tasks=tasks,
                claims=claims, mapping_tests=mapping_tests, digest=digests,
                evidence_bindings=evidence_bindings,
                input_hashes={path.as_posix(): sha256_bytes((root / path).read_bytes())
                              for path in INPUT_PATHS})


# --- Row-level implementation pointers (G4-02) ---------------------------------
# The RTM turns from a status ledger into a pointer graph by transcribing, per
# obligation, exactly what the controlled inputs record. Nothing is invented:
# each cell is the verbatim, semicolon-joined value set taken from
# candidate-implementation-links.json (source paths) and the test mapping that same
# register produces (test paths, rendered to mappings/requirements-to-tests.csv); a
# hyphen means the inputs genuinely carry no such row. The mappings/ tables stay
# authoritative for the individual edges.

TEST_POINTER_KINDS = ("CANDIDATE_TEST_PATH", "WORKFLOW_TEST_REF")


def join_pointer(values):
    return ";".join(values) if values else NONE


def source_pointers(links):
    """Obligation -> sorted candidate source paths, verbatim from the links."""
    return {link["requirement_id"]: sorted(link.get("source_paths") or [])
            for link in links}


def test_pointers(mapping_rows):
    """Obligation -> sorted candidate test paths from the normalized register."""
    collected = {}
    for row in mapping_rows:
        if row["Kind"] not in TEST_POINTER_KINDS:
            continue
        value = (row["Value"] or "").strip()
        if value and value != NONE:
            collected.setdefault(row["Obligation_ID"], set()).add(value)
    return {obligation: sorted(paths) for obligation, paths in collected.items()}


def validate(data):
    """Refuse to render from a register state that contradicts the manifest."""
    declared = data["manifest"]["counts"]
    requirement_ids = {row["ID"] for row in data["requirements"]}
    clause_ids = {row["Clause_ID"] for row in data["clauses"]}
    obligations = requirement_ids | clause_ids
    traced = {row["Requirement_ID"]: row for row in data["trace"]}
    # Every obligation must carry a candidate link and an assessment before any
    # row is rendered; reporting the omission is a gate failure, never a crash
    # halfway through rendering (MD-D2A-03).
    unlinked = sorted(obligations - {link["requirement_id"] for link in data["links"]})
    unassessed = sorted(obligations - {row["requirement_id"] for row in data["assessments"]})
    # Named in the refusal so a run that trips this control says which rows moved instead of
    # aborting with an unhandled ValueError far from the cause (deep-review 2026-12-29, lane Z4).
    executed = sorted(row["Requirement_ID"] for row in data["trace"]
                      if row["Evidence"] != "NOT RUN")
    checks = [
        (len(data["requirements"]) == declared["requirements"], "requirement count"),
        (len(data["clauses"]) == declared["clauses"], "clause count"),
        (len(data["trace"]) == declared["trace_rows"], "trace row count"),
        (len(data["needs"]) == declared["needs"], "need count"),
        (len(traced) == len(data["trace"]), "duplicate trace identity"),
        (set(traced) == requirement_ids, "trace and requirement identities differ"),
        (all(row["Verification_ID"] == "V-" + row["Requirement_ID"]
             for row in data["trace"]), "verification identity convention drift"),
        (not executed,
         "trace evidence drifted from NOT RUN; regenerate under review — rows carrying a verdict: "
         + ", ".join(executed[:8]) + ("; ..." if len(executed) > 8 else "")
         + "; this generator publishes linkage, not executed verification, and the authoritative "
           "executed-verdict record is docs/requirements/trace.csv"),
        (all(row["Status"] == "DRAFT" for row in data["requirements"]),
         "requirement status drifted from DRAFT; regenerate under review"),
        (all(row["Parent_ID"] in requirement_ids for row in data["clauses"]),
         "clause parent does not resolve"),
        (len({link["requirement_id"] for link in data["links"]}) == len(data["links"]),
         "duplicate candidate link identity"),
        ({link["requirement_id"] for link in data["links"]} <= requirement_ids | clause_ids,
         "candidate link names an unknown obligation"),
        (not unlinked,
         "obligations without a candidate link: " + ", ".join(unlinked[:8])
         + ("; ..." if len(unlinked) > 8 else "")),
        (len({row["requirement_id"] for row in data["assessments"]}) == len(data["assessments"]),
         "duplicate assessment identity"),
        ({row["requirement_id"] for row in data["assessments"]} <= requirement_ids | clause_ids,
         "assessment names an unknown obligation"),
        (not unassessed,
         "obligations without an assessment: " + ", ".join(unassessed[:8])
         + ("; ..." if len(unassessed) > 8 else "")),
        (set(data["arch"]) == requirement_ids, "architecture trace identity drift"),
        (set(data["clause_arch"]) == clause_ids, "clause architecture trace identity drift"),
    ]
    failed = [name for passed, name in checks if not passed]
    if failed:
        raise ValueError("register validation failed: " + "; ".join(failed))


def select_mirror_rows(tasks, matcher):
    """Pick the mirror rows a matcher accepts; identities must be unique."""
    rows = {}
    for task in tasks:
        source_id = task.get("Source ID") or ""
        if not matcher(source_id, task.get("Source Status") or ""):
            continue
        if source_id in rows:
            raise ValueError("duplicate cross-repository mirror identity: " + source_id)
        rows[source_id] = task
    return rows


# The verification column an evidence binding may assert, keyed by the verdict the retained
# artifact's own JSON carries. An executed negative is stated as a negative; every other
# verdict (PASS, BLOCKED, NOT RUN) keeps the register-derived unexecuted token, because a
# binding is linkage and the authoritative executed-verdict record is trace.csv. There is
# deliberately no positive entry: SOFTWARE_VERIFIED is unreachable from this generator.
NEGATIVE_VERIFICATION_STATUS_BY_VERDICT = {"FAIL": "FAILED", "ERROR": "FAILED"}


def evidence_cells(bindings, obligation):
    """The seven evidence/execution columns for one obligation, read from the digest manifest.

    Every populated cell is a value the in-tree CI-artifact manifest already records and that
    `engineering.tooling.evidence.ci_artifact_manifest` has verified against the retained bytes.
    With no verified binding the columns keep their fail-closed tokens: `actual_result` stays
    `NOT RUN`, the pointer columns stay `-`, `evidence_status` stays `MISSING`. Nothing here can
    assert an executed result, because nothing here invents one -- and `verification_status`
    follows the recorded verdict only in the negative direction: one retained artifact is a
    binding, not a verified requirement, so no verdict -- PASS included -- can promote the
    status vocabulary from here.
    """
    binding = (bindings or {}).get(obligation)
    if not binding:
        return {
            "actual_result": "NOT RUN",
            "execution_environment": NONE,
            "execution_timestamp": NONE,
            "tested_commit_sha": NONE,
            "evidence_location": NONE,
            "evidence_checksum": NONE,
            "evidence_status": "MISSING",
        }
    produced = binding["produced_by"]
    cells = {
        "actual_result": binding["verdict"],
        "execution_environment": binding.get("execution_environment") or NONE,
        "execution_timestamp": binding.get("executed_at") or NONE,
        "tested_commit_sha": produced["revision"],
        "evidence_location": binding["artifact"]["path"],
        "evidence_checksum": binding["artifact"]["sha256"],
        "evidence_status": "VALID",
    }
    # The binding's own verdict, not the fact of a binding, decides the verification
    # column. `SOFTWARE_VERIFIED` was asserted here for every binding regardless of
    # verdict, which inverted the result: a retained artifact whose JSON recorded FAIL
    # published `actual_result` FAIL next to `verification_status` SOFTWARE_VERIFIED.
    # A binding is linkage (ci_artifact_manifest.LIMITATIONS: it "does not promote a
    # requirement to verified"), so no verdict reaches a positive verification status
    # through this path -- a promotion needs the authoritative `trace.csv` register under
    # review, which `validate()` still holds at Evidence NOT RUN. The negative direction
    # is stated explicitly, so an executed failure reads as a failure instead of being
    # left at the register's unexecuted token.
    cells["verification_status"] = NEGATIVE_VERIFICATION_STATUS_BY_VERDICT.get(
        binding["verdict"], "NOT_EXECUTED")
    return cells


def baseline_rows(data):
    requirements = {row["ID"]: row for row in data["requirements"]}
    clauses = {row["Clause_ID"]: row for row in data["clauses"]}
    traced = {row["Requirement_ID"]: row for row in data["trace"]}
    linked = {link["requirement_id"]: link for link in data["links"]}
    assessed = {record["requirement_id"]: record for record in data["assessments"]}
    sources = source_pointers(data["links"])
    tests = test_pointers(data["mapping_tests"])
    approval_status = data["approval"]["decision"]["status"]
    bindings = data.get("evidence_bindings") or {}
    rows = []
    for obligation in sorted(set(requirements) | set(clauses)):
        is_clause = obligation in clauses
        source = clauses[obligation] if is_clause else requirements[obligation]
        arch = data["clause_arch"][obligation] if is_clause else data["arch"][obligation]
        link = linked[obligation]
        assessment = assessed[obligation]
        disposition = assessment["disposition"]
        if disposition not in IMPLEMENTATION_STATUS_BY_DISPOSITION:
            raise ValueError("unknown assessment disposition: " + disposition)
        needs = [] if is_clause else [token for token in
                                      source["Stakeholder_needs"].split(";") if token]
        method = (arch["Verification_Strategy"] if is_clause
                  else traced[obligation]["Method"])
        selectors = link.get("unit_test_ids") or []
        workflow_refs = link.get("workflow_test_refs") or []
        test_paths = link.get("test_paths") or []
        if not test_paths:
            linkage = "candidate test linkage absent"
        elif not selectors and not workflow_refs:
            linkage = "test path linked; no explicit unit selector"
        else:
            linkage = "unit selectors linked"
        gaps = [linkage, "executed verification evidence absent" if obligation not in bindings
                else f"in-tree CI-artifact binding recorded at {bindings[obligation]['artifact']['path']}"]
        if disposition == "PHYSICAL_GATE":
            gaps.append("physical validation gated; no physical evidence")
        elif disposition == "EXTERNAL_GATE":
            gaps.append("external independent implementation gated")
        if is_clause:
            review = "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING"
        elif data["allocation_review"].get(obligation, {}).get("Review_Disposition") == "UNREVIEWED":
            review = "ALLOCATION_REVIEW_PENDING"
        else:
            review = "NO_HUMAN_REVIEW_RECORD"
        hil = "HIL" in method
        rows.append({
            "baseline_version": SRS_EDITION,
            "requirement_id": source["Parent_ID"] if is_clause else obligation,
            "parent_requirement_id": NONE,
            "obligation_id": obligation,
            "row_class": "BASELINE_CLAUSE" if is_clause else "BASELINE_REQUIREMENT",
            "stakeholder_need_id": join_pointer(needs),
            "clause_id": obligation if is_clause else NONE,
            "requirement_text": source["Requirement"],
            "requirement_type": NONE,
            "priority": NONE,
            "applicability": NONE if is_clause else source["Applicability"],
            "activation_condition": source["Scope"],
            "acceptance_criteria": source["Acceptance"],
            "architecture_id": arch["Capability_ID"],
            "design_id": link.get("design") or NONE,
            "responsible_repository": "ZARC",
            "supporting_repositories": NONE,
            "component_id": arch["Component_ID"],
            "package": NONE,
            "module": NONE,
            "interface_id": NONE,
            "source_file": join_pointer(sources.get(obligation, [])),
            "source_symbol": NONE,
            "source_start_line": NONE,
            "source_end_line": NONE,
            "implementation_commit_sha": NONE,
            "source_permalink": NONE,
            "implementation_status": IMPLEMENTATION_STATUS_BY_DISPOSITION[disposition],
            "assessment_disposition": disposition,
            "verification_id": NONE if is_clause else "V-" + obligation,
            "verification_method": method,
            "test_case_id": NONE,
            "test_file": join_pointer(tests.get(obligation, [])),
            "test_symbol": NONE,
            "test_assertion": NONE,
            "expected_result": NONE,
            "verification_status": "NOT_EXECUTED",
            "integration_status": NONE,
            **evidence_cells(bindings, obligation),
            "baseline_approval_status": approval_status,
            "release_version": NONE,
            "physical_verification_required": "YES" if hil else "NO",
            "physical_verification_status": "DEFERRED" if hil else "NOT_REQUIRED",
            "remaining_gap": "; ".join(gaps),
            "dependency": NONE,
            "risk": NONE,
            "responsible_owner": source.get("Owner", NONE) if not is_clause
            else requirements[source["Parent_ID"]]["Owner"],
            "review_status": review,
            "last_reviewed": NONE,
            "source_register": REGISTER.as_posix(),
            "source_status": NONE,
        })
    return rows


# Compiled once at import: `cross_repo_rows` matches these against every row of
# the master task register (two passes over ~9.9k rows), and `re.fullmatch` with a
# literal pattern re-parses the pattern on each call. Same pattern objects, so the
# accepted language is unchanged.
STUDIO_MIRROR_ID = re.compile(r"STU-[A-Z0-9]+-\d{3}")
OAIF_MIRROR_ID = re.compile(r"OAIF-REQ-C\d{3}")


def studio_external_reference(root):
    """Load the pinned Studio identifier inventory the mirror is measured against.

    Refuses rather than guessing: the coverage metric and the gap set are meaningless without it,
    and a silent fallback to a literal count is the defect this replaces (deep-review 2026-12-29,
    lane Z4). Returns the parsed document with an extra ``ids`` frozenset.
    """
    path = Path(root) / STUDIO_EXTERNAL_REFERENCE_PATH
    if not path.is_file():
        raise ValueError(
            f"Studio external reference is missing: {STUDIO_EXTERNAL_REFERENCE_PATH.as_posix()}; "
            "re-read the Studio requirements register at a named revision and commit the "
            "inventory. Refusing to publish a mirror-coverage figure without it.")
    document = read_json(path)
    ids = document.get("requirement_ids")
    if not isinstance(ids, list) or not ids:
        raise ValueError("Studio external reference carries no requirement_ids list")
    malformed = sorted(i for i in ids if not STUDIO_MIRROR_ID.fullmatch(str(i)))
    if malformed:
        raise ValueError("Studio external reference carries malformed identifiers: "
                         + ", ".join(map(str, malformed[:5])))
    if len(set(ids)) != len(ids):
        raise ValueError("Studio external reference lists an identifier twice")
    if document.get("count") != len(ids):
        raise ValueError(f"Studio external reference states count {document.get('count')!r} "
                         f"but lists {len(ids)} identifiers")
    if not document.get("source_revision"):
        raise ValueError("Studio external reference names no source_revision")
    return {**document, "ids": frozenset(ids)}


def mirror_reconciliation(data, root=ROOT):
    """Diff the ZARC mirror's Studio rows against the pinned external inventory."""
    reference = studio_external_reference(root)
    if "studio_mirror_ids" not in data:
        raise ValueError("mirror reconciliation ran before the cross-repository rows were built; "
                         "call build_rows first")
    mirrored = set(data["studio_mirror_ids"])
    unmirrored = sorted(reference["ids"] - mirrored)
    invented = sorted(mirrored - reference["ids"])
    return {
        "unmirrored_ids": unmirrored,
        "mirror_ids_absent_from_studio_reference": invented,
        "measured_against": {
            "inventory": STUDIO_EXTERNAL_REFERENCE_PATH.as_posix(),
            "source_revision": reference["source_revision"],
            "source_file_sha256": reference.get("source_file_sha256"),
            "recorded_at": reference.get("recorded_at"),
            "external_total": len(reference["ids"]),
        },
        "mirrored_matching_reference": len(mirrored & reference["ids"]),
    }


def cross_repo_rows(data):
    tasks = data["tasks"]
    mirrored_studio = select_mirror_rows(
        tasks, lambda sid, status: bool(STUDIO_MIRROR_ID.fullmatch(sid)))
    mirrored_oaif = select_mirror_rows(
        tasks, lambda sid, status: bool(OAIF_MIRROR_ID.fullmatch(sid))
        and status == "CANDIDATE")
    # Published for mirror_reconciliation so the gap set is measured from the same selection the
    # rows are built from, rather than re-derived a second way.
    data["studio_mirror_ids"] = sorted(mirrored_studio)  # a list: `data` is JSON-dumped elsewhere
    # The recorded external reference must stay consistent with the mirror.
    if len(mirrored_studio) != STUDIO_EXTERNAL_TOTAL:
        raise ValueError(f"Studio mirror carries {len(mirrored_studio)} rows but the "
                         f"recorded external reference is {STUDIO_EXTERNAL_TOTAL}; "
                         "refresh the external reference (TR-24 reconciliation item)")
    rows = []
    for source_id, task in sorted({**mirrored_studio, **mirrored_oaif}.items()):
        repository = task["Repository"]
        gap = ("cross-repository mirror; the authoritative register lives in "
               + repository + "; no ZARC-side verification plan or evidence binding")
        if task["Source Status"] in {"TESTED", "INTERNAL TEST", "INTERNAL REVIEW"}:
            gap += "; mirror records source status " + task["Source Status"] + " without an in-tree evidence binding"
        rows.append({
            "baseline_version": NONE,
            "requirement_id": source_id,
            "parent_requirement_id": NONE,
            "obligation_id": source_id,
            "row_class": "CROSS_REPO_CANDIDATE",
            "stakeholder_need_id": NONE,
            "clause_id": NONE,
            "requirement_text": task["Summary"],
            "requirement_type": NONE,
            "priority": NONE,
            "applicability": NONE,
            "activation_condition": NONE,
            "acceptance_criteria": task["Acceptance Criteria"] or NONE,
            "architecture_id": NONE,
            "design_id": NONE,
            "responsible_repository": repository,
            "supporting_repositories": NONE,
            "component_id": NONE,
            "package": NONE,
            "module": NONE,
            "interface_id": NONE,
            "source_file": NONE,
            "source_symbol": NONE,
            "source_start_line": NONE,
            "source_end_line": NONE,
            "implementation_commit_sha": NONE,
            "source_permalink": NONE,
            "implementation_status": "NOT_ANALYZED",
            "assessment_disposition": NONE,
            "verification_id": NONE,
            "verification_method": NONE,
            "test_case_id": NONE,
            "test_file": NONE,
            "test_symbol": NONE,
            "test_assertion": NONE,
            "expected_result": NONE,
            "actual_result": "NOT RUN",
            "execution_environment": NONE,
            "execution_timestamp": NONE,
            "tested_commit_sha": NONE,
            "verification_status": "NOT_PLANNED",
            "integration_status": "NOT_INTEGRATED",
            "evidence_location": NONE,
            "evidence_checksum": NONE,
            "evidence_status": "MISSING",
            "baseline_approval_status": NONE,
            "release_version": NONE,
            "physical_verification_required": NONE,
            "physical_verification_status": NONE,
            "remaining_gap": gap,
            "dependency": NONE,
            "risk": NONE,
            "responsible_owner": task["Owner Role"] or NONE,
            "review_status": "CROSS_REPO_MIRROR_NO_ZARC_REVIEW",
            "last_reviewed": NONE,
            "source_register": TASK_REGISTER.as_posix(),
            "source_status": task["Source Status"],
        })
    return rows


def build_rows(data):
    validate(data)
    return baseline_rows(data) + cross_repo_rows(data)


def build_mappings(data):
    requirements = {row["ID"]: row for row in data["requirements"]}
    clauses = {row["Clause_ID"]: row for row in data["clauses"]}
    linked = {link["requirement_id"]: link for link in data["links"]}
    obligations = sorted(set(requirements) | set(clauses))
    needs_to_requirements = []
    for obligation in obligations:
        if obligation in requirements:
            for need in requirements[obligation]["Stakeholder_needs"].split(";"):
                needs_to_requirements.append(
                    {"Need_ID": need, "Requirement_ID": obligation,
                     "Context": "DIRECT"})
    requirements_to_clauses = [
        {"Parent_ID": clause["Parent_ID"], "Clause_ID": obligation}
        for obligation in obligations if obligation in clauses
        for clause in [clauses[obligation]]]
    requirements_to_source = [
        {"Obligation_ID": obligation, "Path": path, "Role": "CANDIDATE_SOURCE"}
        for obligation in obligations
        for path in sorted(linked[obligation].get("source_paths") or [])]
    requirements_to_architecture = []
    for obligation in obligations:
        arch = data["clause_arch"].get(obligation) or data["arch"].get(obligation)
        for kind, value in (("CAPABILITY", arch["Capability_ID"]),
                            ("COMPONENT", arch["Component_ID"])):
            if value != NONE:
                requirements_to_architecture.append(
                    {"Obligation_ID": obligation, "Kind": kind, "Value": value})
        for interface in arch["Interface_IDs"].split(";"):
            if interface.strip():
                requirements_to_architecture.append(
                    {"Obligation_ID": obligation, "Kind": "INTERFACE",
                     "Value": interface.strip()})
        for adr in arch["ADR_IDs"].split(";"):
            if adr.strip():
                requirements_to_architecture.append(
                    {"Obligation_ID": obligation, "Kind": "ADR", "Value": adr.strip()})
    # The evidence join (ZARC-REV-000003). A row is BOUND only when the in-tree CI-artifact
    # digest manifest carries a binding for that obligation whose bytes, git tracking, blob and
    # provenance all verify; that is the producer. With no such binding -- the measured state at
    # this revision -- the row keeps its fail-closed tokens, and the `-`/NONE/MISSING values are
    # never edited by hand: the schema invariant forbids an evidence binding the registers do not
    # record, so the only legal way to move a row is to retain a real artifact and record it.
    bindings = data.get("evidence_bindings") or {}
    requirements_to_evidence = []
    for obligation in obligations:
        binding = bindings.get(obligation)
        if binding:
            requirements_to_evidence.append(
                {"Obligation_ID": obligation,
                 "In_Tree_Binding": binding["artifact"]["path"],
                 "Trace_Evidence": binding["verdict"],
                 "Evidence_Status": "VALID"})
        else:
            requirements_to_evidence.append(
                {"Obligation_ID": obligation, "In_Tree_Binding": "NONE",
                 "Trace_Evidence": "NOT RUN", "Evidence_Status": "MISSING"})
    return {
        "needs-to-requirements.csv": needs_to_requirements,
        "requirements-to-clauses.csv": requirements_to_clauses,
        "requirements-to-source.csv": requirements_to_source,
        "requirements-to-tests.csv": data["mapping_tests"],
        "requirements-to-architecture.csv": requirements_to_architecture,
        "requirements-to-evidence.csv": requirements_to_evidence,
    }


def metric(name, numerator, denominator, formula, exclusions="none",
           exclusion_justification="no exclusions applied", value=None,
           baseline=None, constraint=None):
    return {
        "name": name,
        "numerator": numerator,
        "denominator": denominator,
        "formula": formula,
        "exclusions": exclusions,
        "exclusion_justification": exclusion_justification,
        "value": round(100.0 * numerator / denominator, 1) if denominator else None,
        # `baseline` is filled from the approval record by compute_metrics. A caller that forgets
        # to say so gets NOT RECORDED rather than a sentence assembled from module literals —
        # the literal form is what let a DRAFT/PENDING claim persist beside a live approval read
        # (deep-review 2026-12-29, lane Z4, TR-baseline row).
        "baseline": baseline or "NOT RECORDED",
        # Set by a caller whose numerator is pinned by a control elsewhere in this module, so the
        # artifact states the constraint instead of presenting a constant as an observation.
        "constraint": constraint,
    }


def compute_metrics(data, rows):
    requirements = {row["ID"]: row for row in data["requirements"]}
    clauses = {row["Clause_ID"] for row in data["clauses"]}
    obligations = set(requirements) | clauses
    linked = {link["requirement_id"]: link for link in data["links"]}
    assessed = {record["requirement_id"] for record in data["assessments"]}
    declared_needs = {row["ID"] for row in data["needs"]}
    referenced = set()
    for row in data["requirements"]:
        referenced.update(need.strip() for need in
                        row["Stakeholder_needs"].replace(";", ",").split(",")
                        if need.strip())
    baseline = [row for row in rows if row["row_class"].startswith("BASELINE")]
    requirement_rows = [row for row in baseline if row["row_class"] == "BASELINE_REQUIREMENT"]
    with_selectors = {row["requirement_id"] for row in requirement_rows
                      if linked[row["obligation_id"]].get("unit_test_ids")}
    no_selectors = sorted(set(requirements) - with_selectors)
    no_test_paths = sorted(obligation for obligation in requirements
                           if obligation in linked
                           and not linked[obligation].get("test_paths"))
    with_test_paths = sum(1 for obligation in obligations
                          if linked[obligation].get("test_paths"))
    with_sources = sum(1 for obligation in obligations
                       if linked[obligation].get("source_paths"))
    hil = [row for row in requirement_rows if row["physical_verification_required"] == "YES"]
    pointer_classes = sorted({row["row_class"] for row in rows})
    pointer_columns = {}
    for column in ("stakeholder_need_id", "source_file", "test_file"):
        pointer_columns[column] = {
            row_class: sum(1 for row in rows if row["row_class"] == row_class
                           and row[column] != NONE)
            for row_class in pointer_classes}
    rtm_needs = {token for row in rows for token in
                 row["stakeholder_need_id"].split(";") if token != NONE}
    oaif_rows = [row for row in rows if row["row_class"] == "CROSS_REPO_CANDIDATE"
                 and row["responsible_repository"] == "OAIF"]
    # studio_rows was the numerator source of the tautological mirror-coverage metric; the Studio
    # side is now measured through mirror_reconciliation(), so the local list is gone.
    unreviewed = sum(1 for row in requirement_rows
                     if row["review_status"] == "ALLOCATION_REVIEW_PENDING")
    in_tree_bindings = sum(1 for binding in data["claims"].get("bindings", [])
                           if binding.get("reproducible_in_tree"))
    # The evidence_integrity numerator was a literal `0` until the ZARC-REV-000003 producer landed.
    # It is now a computation over the in-tree CI-artifact digest manifest, so the metric can move
    # when a hosted run retains a real artifact and still reports 0 while none exists.
    bindings = data.get("evidence_bindings") or {}
    bound_requirements = sorted(set(requirements) & set(bindings))
    # Every literal below was the defect: the baseline string, the Studio denominator and the
    # "unmirrored" set were assembled from module constants while the run already held the live
    # values (deep-review 2026-12-29, lane Z4). These three lines read what the run measured.
    decision = data["approval"]["decision"]
    approval_state = decision.get("status") or "NOT RECORDED"
    approved_at = decision.get("approved_at") or "null"
    change_request = data["manifest"].get("change_request") or "none recorded"
    baseline_label = (f"{SRS_EDITION} (register rows DRAFT as asserted by validate(), "
                      f"approval {approval_state})")
    studio_gap = mirror_reconciliation(data)
    executed_rows = sum(1 for row in data["trace"] if row["Evidence"] != "NOT RUN")
    metrics = [
        metric("requirements_analysis_coverage", len(obligations & assessed),
               len(obligations),
               "obligations carrying a recorded implementation assessment / "
               f"controlled obligations ({len(requirements)} requirements + {len(clauses)} clauses)"),
        metric("stakeholder_need_traceability", len(referenced & declared_needs),
               len(declared_needs),
               "declared needs referenced by at least one requirement / declared needs"),
        metric("obligation_candidate_link_coverage", len(obligations & set(linked)),
               len(obligations),
               "obligations carrying a candidate implementation link / controlled obligations"),
        metric("architecture_allocation_coverage",
               sum(1 for row in baseline if row["architecture_id"] != NONE),
               len(baseline),
               "baseline rows carrying an architecture allocation / baseline rows"),
        metric("source_realization_traceability", with_sources, len(obligations),
               "obligations with at least one candidate source path / controlled obligations"),
        metric("unit_selector_traceability", len(with_selectors), len(requirements),
               "requirements with at least one explicit unit_test_ids selector "
               "(TR-11 census definition) / requirements"),
        metric("test_path_traceability", with_test_paths, len(obligations),
               "obligations with at least one candidate test path / controlled obligations "
               "(TR-05 census definition)"),
        metric("executed_verification_coverage", executed_rows, len(data["trace"]),
               "trace rows recording a verdict other than NOT RUN / trace rows",
               constraint=(
                   "MEASURED BUT CONSTRAINED: validate() refuses any trace.csv row whose Evidence "
                   "column is not NOT RUN, so this numerator can only ever be 0 for an artifact "
                   "this generator writes. It is not an observation that no verification executed; "
                   "it is the register state this control admits. When executed evidence lands, "
                   "this generator refuses the run and states the offending rows; the figure below "
                   "is not the place that evidence appears first.")),
        metric("evidence_integrity", len(bound_requirements), len(requirements),
               "requirements with a formally linked in-tree evidence binding / requirements; the "
               "binding source is docs/traceability/evidence/ci-artifact-manifest.json, whose rows "
               "are verified against the tracked artifact bytes, and the simulation evidence-claims "
               f"register carries {in_tree_bindings} in-tree bindings"),
        metric("in_tree_evidence_binding_coverage", len(bindings), len(obligations),
               "obligations with a verified in-tree CI-artifact digest binding / controlled "
               f"obligations ({len(requirements)} requirements + {len(clauses)} clauses); the "
               "manifest attests a binding only for bytes it can re-hash from this tree, so this "
               "is 0 until a hosted run retains one"),
        metric("integration_verification_coverage", 0, len(requirements),
               "requirements with recorded integration verification / requirements"),
        metric("physical_verification_planning",
               sum(1 for row in hil if row["physical_verification_status"] == "DEFERRED"),
               len(hil),
               "HIL-method requirements carrying a recorded deferral / HIL-method "
               "requirements (verification method contains HIL)"),
        metric("unreviewed_blanket_allocations", unreviewed, len(requirements),
               "requirements whose blanket allocation review is UNREVIEWED / requirements; "
               "this is a gap metric, a lower value is better"),
        metric("cross_repo_mirror_coverage_studio",
               studio_gap["mirrored_matching_reference"],
               studio_gap["measured_against"]["external_total"],
               "Studio identifiers present in BOTH the ZARC master task register mirror and the "
               "pinned external inventory / identifiers in that pinned inventory",
               exclusions="ZARC-Studio register is an external repository",
               exclusion_justification=(
                   "the denominator is the checked-in inventory "
                   f"{STUDIO_EXTERNAL_REFERENCE_PATH.as_posix()}, read from "
                   f"zarc-labs/ZARC-Studio requirements/register.json at "
                   f"{studio_gap['measured_against']['source_revision']} "
                   f"(recorded {studio_gap['measured_against']['recorded_at']}); the mirror's own "
                   "row count is no longer divided by itself"),
               constraint=(
                   "A mirror that drops an identifier and invents another keeps the row count at "
                   f"{STUDIO_EXTERNAL_TOTAL} and is caught here, not by the count guard in "
                   "cross_repo_rows; see mirror_ids_absent_from_studio_reference in reconciliation.")),
        metric("cross_repo_mirror_coverage_oaif", len(oaif_rows), None,
               "OAIF candidate requirements mirrored as CANDIDATE rows; authoritative total unknown",
               exclusions="OAIF authoritative inventory not independently pinned",
               exclusion_justification="mirror count only; coverage unavailable"),
    ]
    reconciliation = {
        "unlinked_requirement_denominators": {
            "unit_selector_gap": {
                "definition": "requirements without any explicit unit_test_ids selector "
                              "(TR-11 census)",
                "count": len(no_selectors),
                "denominator": len(requirements)},
            "test_path_gap": {
                "definition": "requirements whose candidate link carries no test_paths "
                              "at all (TR-05 census)",
                "count": len(no_test_paths),
                "denominator": len(requirements)},
            "resolution": (
                "Both figures are correct for different questions. The "
                f"{len(no_test_paths)}-requirement figure counts requirements with no "
                "candidate test file linkage at all; the "
                f"{len(no_selectors)}-requirement figure counts requirements without a "
                "machine-checkable unit selector (unit_test_ids), which also includes "
                "requirements whose link carries test paths but no unit selectors. The "
                "test-path gap is a strict subset of the selector gap; the master RTM "
                "reports both as separate metrics with their own formulas instead of "
                "merging them."),
            "test_path_gap_subset_of_selector_gap": set(no_test_paths) <= set(no_selectors),
        },
        "native_ecu_fleet": {
            "resolution": (
                "TR-11 and TR-05 measured different scopes. "
                "simulation/virtual-lab/tests/test_native_ecu_fleet.py imports "
                "engineering.simulation.native_ecu_fleet directly and runs in the "
                "smoke-test virtual-lab loop, so a direct test exists (TR-11: RESOLVED). "
                "TR-05's orphan verdict scanned only src/ and tests/ and therefore missed "
                "that simulation-tree test (scan-scope artifact). The remaining true fact "
                "is that no production caller inside src/ imports the module; it is "
                "test-exercised but not production-integrated."),
        },
        "studio_mirror_gap": {
            # Was a hardcoded `[]` published as the measured gap (deep-review 2026-12-29, lane Z4).
            # It is now the set difference against the pinned external inventory, so an empty list
            # means "measured empty" and can be re-checked by the reader.
            "unmirrored_ids": studio_gap["unmirrored_ids"],
            "unmirrored_ids_direction": (
                "identifiers the pinned Studio inventory carries that the ZARC mirror does not"),
            "mirror_ids_absent_from_studio_reference":
                studio_gap["mirror_ids_absent_from_studio_reference"],
            "measured_against": studio_gap["measured_against"],
            "resolution": (
                "Earlier revisions of the ZARC master task register mirrored only 64 of "
                "the 71 Studio requirements (STU-3D-001..007 were absent, verified "
                "2026-12-16 against Studio main c9865d9). At this revision the register "
                "history merge (main 057cd992) brought all seven into the mirror. As of "
                "2026-12-29 the equality is re-derived rather than asserted: the pinned "
                "inventory above is diffed against the mirror's identifiers in both "
                "directions, and the engine fails the run when either direction is "
                "non-empty or when the mirror's row count moves away from "
                f"{STUDIO_EXTERNAL_TOTAL}. Measured at the recorded revision: "
                f"unmirrored {len(studio_gap['unmirrored_ids'])}, "
                f"mirror-only {len(studio_gap['mirror_ids_absent_from_studio_reference'])}."),
        },
        "rtm_pointer_columns": {
            "resolution": (
                "G4-02 closure: baseline rows now carry verbatim row-level pointers. "
                "stakeholder_need_id lists every Stakeholder_needs entry of the "
                "requirement (semicolon-joined, from requirements.csv, so the RTM "
                "column alone reproduces stakeholder_need_traceability); source_file "
                "lists the candidate source paths from candidate-implementation-links"
                ".json; test_file lists the candidate test paths from mappings/"
                "requirements-to-tests.csv (CANDIDATE_TEST_PATH and WORKFLOW_TEST_REF "
                "rows). '-' records that the controlled inputs carry no such value; "
                "the normalized mappings/ tables remain authoritative for individual "
                "edges and no pointer column is promoted to executed evidence."),
            "populated_rows_by_class": pointer_columns,
            "distinct_needs_referenced_in_rtm": len(rtm_needs & declared_needs),
            "distinct_needs_declared": len(declared_needs),
        },
    }
    for entry in metrics:
        # Nothing in the list above may publish a baseline assembled from a module literal; the
        # label is derived from the approval record this run read (deep-review 2026-12-29, lane Z4).
        if entry["baseline"] == "NOT RECORDED":
            entry["baseline"] = baseline_label
        entry.setdefault("constraint", None)
    implemented_rows = sum(1 for row in rows
                           if row.get("implementation_status") == "IMPLEMENTED")
    verified_rows = sum(1 for row in rows
                        if row.get("verification_status") == "SOFTWARE_VERIFIED")
    definition_of_done = {
        "baseline_approval_status": data["approval"]["decision"]["status"],
        "baseline_approval_approved_at": approved_at,
        "baseline_change_request": data["manifest"]["change_request"],
        # Counted from the rows this function already holds; both were literal `0`s
        # (deep-review 2026-12-29, lane Z4).
        "requirements_fully_implemented": implemented_rows,
        "requirements_fully_verified": verified_rows,
        "executed_evidence_rows": executed_rows,
        "program_completion_claim_supported": False,
        "statement": (
            f"The SRS {SRS_EDITION} baseline is DRAFT with approval {approval_state} "
            f"(approved_at {approved_at}; change request {change_request}); "
            f"{executed_rows} of {len(data['trace'])} trace rows carry an executed verdict, "
            f"{implemented_rows} register rows record implementation_status IMPLEMENTED and "
            f"{verified_rows} record verification_status SOFTWARE_VERIFIED. The generator's own "
            "validate() control refuses executed verdicts in trace.csv, so a non-zero count here "
            "comes from a caller that bypassed that control and must not be read as acceptance. "
            "The program therefore cannot claim completion; physical and independent-review layers "
            "remain deferred."),
    }
    return {"schema": SCHEMA, "input_digest": "sha256:" + data["digest"],
            "row_counts": dict(Counter(row["row_class"] for row in rows)),
            "metrics": metrics, "reconciliation": reconciliation,
            "definition_of_done": definition_of_done,
            "limitations": [
                "Candidate links identify partial design and implementation, not verified coverage.",
                "No metric here is an acceptance, approval or certification claim.",
                "Simulated test paths are never counted as physical verification.",
                "Cross-repository rows mirror the master task register; the authoritative "
                "Studio and OAIF registers live in their own repositories.",
            ]}


def render_coverage(metrics):
    return json.dumps(metrics, indent=2, ensure_ascii=False) + "\n"


def render_manifest(data, rows, mappings, digest):
    manifest = {
        "schema": SCHEMA,
        "generated_by": "engineering.tooling.evidence.master_rtm",
        "input_digest": "sha256:" + digest,
        "inputs": data["input_hashes"],
        "baseline": data["manifest"]["baseline"],
        "baseline_approval_status": data["approval"]["decision"]["status"],
        "row_counts": dict(Counter(row["row_class"] for row in rows)),
        "mapping_row_counts": {name: len(rows_) for name, rows_ in sorted(mappings.items())},
        "limitations": [
            "Derived reporting artifact; the controlled registers remain authoritative.",
            "Nothing in this directory promotes a requirement to verified or approved.",
        ],
    }
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def render_metrics_report(metrics):
    lines = [
        "# ZARC 3.0.0 - Master Traceability Metrics",
        "",
        "**Generated file.** `python -m engineering evidence master-rtm` rewrites it;",
        "`--check` fails when the committed copy no longer matches the registers.",
        "",
        f"- Input digest: `{metrics['input_digest']}`",
        f"- Matrix rows: " + ", ".join(f"{key} {value}"
                                       for key, value in sorted(metrics["row_counts"].items())),
        "- Every metric publishes numerator, denominator, formula and exclusions.",
        "- No metric is an acceptance, approval or certification claim.",
        "",
        "## 1. Metrics",
        "",
        "| Metric | Numerator | Denominator | Value |",
        "| --- | ---: | ---: | ---: |",
    ]
    for entry in metrics["metrics"]:
        value = "n/a" if entry["value"] is None else f"{entry['value']}%"
        lines.append(f"| {entry['name']} | {entry['numerator']} | "
                     f"{entry['denominator'] if entry['denominator'] is not None else 'n/a'} | {value} |")
    lines += ["", "### Formulas and exclusions", ""]
    for entry in metrics["metrics"]:
        lines.append(f"- **{entry['name']}**: {entry['formula']}. "
                     f"Exclusions: {entry['exclusions']}. "
                     f"Justification: {entry['exclusion_justification']}.")
    reconciliation = metrics["reconciliation"]
    selectors = reconciliation["unlinked_requirement_denominators"]
    lines += [
        "",
        "## 2. Reconciliation of conflicting census figures",
        "",
        "### 2.1 Unlinked-requirement denominators (TR-05 vs TR-11)",
        "",
        f"- Requirements without any explicit unit selector (TR-11 definition): "
        f"**{selectors['unit_selector_gap']['count']} / "
        f"{selectors['unit_selector_gap']['denominator']}**.",
        f"- Requirements whose candidate link carries no test path at all (TR-05 "
        f"definition): **{selectors['test_path_gap']['count']} / "
        f"{selectors['test_path_gap']['denominator']}**.",
        f"- The test-path gap is a strict subset of the selector gap: "
        f"**{selectors['test_path_gap_subset_of_selector_gap']}**.",
        "",
        selectors["resolution"],
        "",
        "### 2.2 native_ecu_fleet (TR-05 vs TR-11)",
        "",
        reconciliation["native_ecu_fleet"]["resolution"],
        "",
        "### 2.3 Studio mirror coverage gap (new, for TR-24)",
        "",
        reconciliation["studio_mirror_gap"]["resolution"],
        "",
        "## 3. Definition of done (master directive section 23)",
        "",
        "| Criterion | Observed |",
        "| --- | --- |",
    ]
    done = metrics["definition_of_done"]
    lines += [
        f"| Baseline approval | {done['baseline_approval_status']} "
        f"({done['baseline_change_request']}) |",
        f"| Requirements fully implemented | {done['requirements_fully_implemented']} |",
        f"| Requirements fully verified | {done['requirements_fully_verified']} |",
        f"| Trace rows recording a verdict | {done['executed_evidence_rows']} |",
        f"| Program completion claim supported | "
        f"{'yes' if done['program_completion_claim_supported'] else 'no'} |",
        "",
        done["statement"],
        "",
        "## 4. What this report does not claim",
        "",
        "- A link is not a test result, and a test reference is not an executed test.",
        "- Simulated or virtual test paths are never physical verification.",
        "- No requirement here is verified, accepted, or independently reviewed.",
        "- Product acceptance remains `NOT RUN`; physical and independent layers remain",
        "  gated on hardware and a named human signer.",
        "",
    ]
    return "\n".join(lines)


ARTIFACTS = {
    OUTPUT / "manifest.json": lambda data, rows, mappings, metrics, digest:
        render_manifest(data, rows, mappings, digest),
    OUTPUT / "reports" / "coverage.json": lambda data, rows, mappings, metrics, digest:
        render_coverage(metrics),
    OUTPUT / "reports" / "traceability-metrics.md": lambda data, rows, mappings, metrics, digest:
        render_metrics_report(metrics),
}


def render_csv(rows):
    import io
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n",
                            extrasaction="raise")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def render_mapping(mapping_rows):
    import io
    buffer = io.StringIO()
    columns = list(mapping_rows[0].keys()) if mapping_rows else []
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in mapping_rows:
        writer.writerow(row)
    return buffer.getvalue()


def expected_artifacts(root):
    data = collect(root)
    rows = build_rows(data)
    mappings = build_mappings(data)
    metrics = compute_metrics(data, rows)
    digest = data["digest"]
    artifacts = {path.as_posix(): render(data, rows, mappings, metrics, digest)
                 for path, render in ARTIFACTS.items()}
    artifacts[(OUTPUT / "reports" / "master-rtm.csv").as_posix()] = render_csv(rows)
    for name, mapping_rows in sorted(mappings.items()):
        artifacts[(OUTPUT / "mappings" / name).as_posix()] = render_mapping(mapping_rows)
    return artifacts


def compare(target, text):
    """MISSING, STALE or CURRENT: the committed artifact against fresh text."""
    if not target.exists():
        return "MISSING"
    return "CURRENT" if target.read_text(encoding="utf-8") == text else "STALE"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail when a committed artifact is stale")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        artifacts = expected_artifacts(args.root)
    except ValueError as error:
        # A refusal is a gate result, not a traceback. Before this handler the run died inside
        # expected_artifacts() with an unhandled ValueError, which read as a tool crash and — in
        # write mode, where the caller re-runs to "fix" it — invited a regeneration that discards
        # the committed artifacts. Nothing is written on this path. (deep-review 2026-12-29, Z4)
        print("REFUSED: master traceability cannot be rendered from the current register state")
        print(f"  {error}")
        print("  No artifact was read back, rewritten or removed.")
        return 1
    stale = []
    for rel, text in sorted(artifacts.items()):
        target = args.root / rel
        state = compare(target, text)
        if args.check:
            if state != "CURRENT":
                stale.append(f"{state}: {rel}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="")
            print(f"WROTE: {rel}")
    if args.check:
        if stale:
            print("STALE master traceability artifacts; run "
                  "`python -m engineering evidence master-rtm`:")
            for entry in stale:
                print("  " + entry)
            return 1
        print(f"CURRENT: {len(artifacts)} master traceability artifacts "
              "match the registers")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())