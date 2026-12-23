# SPDX-License-Identifier: Apache-2.0
"""Candidate-pin tests for the quarantined OAIF 2.0.0 consumer path.

These tests close the counterpart slot that ``tests/test_e02_oaif_contract_surface.py``
reserves for the retired DRAFT-era ``CandidateComparisonTests``: the retired test compared
an MIT-licensed ``0.1.0-candidate.1`` manifest against ``docs/oaif-review-pin.json`` and
asserted per-contract delivery digests. No such manifest and no such delivery digest exists
on the 2.0.0 path, so this module compares the two pin records that do exist and proves the
authority fields still refuse what upstream refuses.

The assertions are written against the fields ``docs/oaif-2.0.0-candidate-pin.json`` actually
carries. An earlier revision of this module asserted ``normative_admission`` and
``consumer_cutover_authorized`` as top-level booleans, ``claims.*``, ``measured_gates.*``,
``relationship_to_review_pin.*``, ``artifact_set_*`` and ``candidate_freeze_status``: the
published record carries none of those names, so the suite was testing a schema nobody
published, and reported six baseline breaches against an unmodified committed pin. The
dispositions those invented fields stood for are carried by ``status``, ``milestone``,
``formal_approval``, the absent ``reviewer``/``review_date``, ``authorization`` and
``authorization_completeness``, and that is what is asserted here - plus the identities the
record claims for named upstream files, which are recomputed from committed bytes rather than
restated.

Everything here reads committed data only. The 44-file artifact set and the candidate's own
``governance/release-gates.json`` are used from the vendored copies under
``src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/``, and the integrity
record, the binding catalog and the vendor identity record from ``docs/upstream/oaif-2.0.0``, so
a clean clone with no OAIF checkout anywhere on the machine produces the same verdict. The
live-checkout cross-check is deliberately not exercised as a requirement: :func:`verify_candidate_pin`
is asserted here only in its fail-closed forms, with checkout resolution mocked or removed.

Nothing in this module claims, implies or records review, approval, audit, certification,
qualification or consumer cutover. The candidate's gates at the pinned revision read
``normative_admission: NOT_APPROVED`` and ``consumer_cutover: NOT_AUTHORIZED``, and the
assertions below fail if the pin ever says otherwise.
"""
import ast
import copy
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from engineering.integration.oaif_candidate import checkout as checkout_module
from engineering.integration.oaif_candidate import pin as pin_module
from engineering.integration.oaif_candidate.checkout import ARTIFACT_SET_COUNT
from engineering.integration.oaif_candidate.checkout import CANDIDATE_COMMIT
from engineering.integration.oaif_candidate.checkout import VENDORED_ROOT
from engineering.integration.oaif_candidate.checkout import artifact_set_entries
from engineering.integration.oaif_candidate.checkout import vendor_manifest
from engineering.integration.oaif_candidate.checkout import vector_index
from engineering.integration.oaif_candidate.pin import (
    ARTIFACT_SET_AGGREGATE, ARTIFACT_SET_AGGREGATE_CONSTRUCTION, CANDIDATE_PIN_PATH,
    CANDIDATE_REPOSITORY, CATALOG_PATH, GATE_SNAPSHOT_PATH, INTERFACE_AUTHORITY, LICENSE_SPDX,
    MANIFEST_PATH, PIN_FORMAL_APPROVAL, PIN_MILESTONE, PIN_SCHEMA, PIN_STATUS,
    POSITIVE_UPSTREAM_GATE_STATES, RECORDED_AUTHORIZATION, REFUSAL_VALUES, RELEASE_GATES_FORMAT,
    REQUIRED_GATE_DISPOSITIONS, REVIEW_PIN_CANDIDATE_COMMIT, REVIEW_PIN_CANDIDATE_VERSION,
    REVIEW_PIN_PATH, REVIEW_PIN_SCHEMA, REVIEW_PIN_STATUS, TOP_LEVEL_GRANT_KEYS, UNVERIFIED_CLAIMS,
    VENDOR_EXCLUDES, VENDOR_PREFIXES, VENDOR_RELATIVE_ROOT, VENDORED_MANIFEST,
    VENDOR_SUBSET_FILE_COUNT, VENDOR_SUBSET_ROOT, compare_candidate_against_review_pin,
    load_candidate_pin, load_review_pin, pin_consistency, vendored_pin_verification,
    verify_candidate_pin)
from engineering.integration.oaif_candidate.representation import (
    git_blob_sha1_file, sha256_file)

# The cross-repository aggregate supplied with the vector fixtures. It could not be
# reproduced from the frozen revision, so it is retired: no field of the published pin carries
# it, nothing on the verification path depends on it, and the reproducible value is the one the
# vendored bytes hash to. Asserted below.
RETIRED_UNVERIFIED_AGGREGATE = (
    "7e08274531d226aecbaeed39d0271da93974c1a02280490b613f775a816e56e9")
H40 = "0" * 40
H64 = "0" * 64
# What each gate would have to say to read as a grant rather than a refusal. Flipping a gate to
# its counterpart must produce exactly one named breach, for all thirteen, not only the six whose
# refusal is most interesting.
GATE_GRANTS = {
    "owner_design_direction": "NOT_RECORDED",
    "normative_admission": "APPROVED",
    "rights_clearance": "RECORDED",
    "independent_review": "RUN",
    "independent_implementations": "RUN",
    "external_binding_qualification": "RUN",
    "hardware_and_runtime_qualification": "RUN",
    "production_qualification": "RUN",
    "release_authorization": "GRANTED",
    "consumer_cutover": "AUTHORIZED",
    "binding_reference_slice_campaign": "GLOBAL_PASS",
    "global_binding_completion": "COMPLETE",
    "design_baseline_freeze": "RATIFIED",
}


def _set(path, value):
    """A mutation that poisons one field of the record, addressed by its real name."""

    def mutate(pin):
        target = pin
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _drop(path):
    """A mutation that deletes one field, which must not read as agreement."""

    def mutate(pin):
        target = pin
        for key in path[:-1]:
            target = target[key]
        target.pop(path[-1], None)

    return mutate


# Every field whose value is an authority claim, with the breach text that must name it. Each
# mutation must produce exactly this one breach: a predicate that stays silent, or that answers
# with something else, is the failure this table exists to catch. The label is the field path as
# the record spells it.
FAIL_CLOSED_FIELDS = (
    ("schema", _set(("schema",), REVIEW_PIN_SCHEMA), "schema is"),
    ("status", _set(("status",), "APPROVED_FOR_CONSUMER_CUTOVER"), "status is"),
    ("candidate_commit", _set(("candidate_commit",), REVIEW_PIN_CANDIDATE_COMMIT),
     "candidate_commit does not equal"),
    ("candidate_version", _set(("candidate_version",), "1.9.9"), "candidate_version is not 2.0.0"),
    ("candidate_repository", _set(("candidate_repository",), "https://github.com/zarc-labs/Other"),
     "candidate_repository is"),
    ("milestone", _set(("milestone",), "B"), "milestone is"),
    ("formal_approval", _set(("formal_approval",), "RECORDED"), "formal_approval is"),
    ("reviewer", _set(("reviewer",), "A Person"), "no reviewer exists"),
    ("review_date", _set(("review_date",), "2026-12-20"), "no review date exists"),
    ("title", _set(("title",), "OAIF 2.0.0 pin"), "title no longer states"),
    ("meaning", _set(("meaning",), "Development only."), "meaning no longer states"),
    ("license.spdx", _set(("license", "spdx"), "MIT"), "license.spdx is"),
    ("license.source", _set(("license", "source"), "somewhere else"), "license.source is"),
    ("license.note", _set(("license", "note"), "Apache-2.0 applies."),
     "license.note no longer refuses"),
    ("gate_snapshot_sha256", _set(("gate_snapshot_sha256",), H64), "gate-snapshot sha256"),
    ("gate_snapshot_git_blob", _set(("gate_snapshot_git_blob",), H40), "gate-snapshot git_blob"),
    ("gate_snapshot_size", _set(("gate_snapshot_size",), 1), "gate-snapshot size"),
    ("gate_snapshot_path", _set(("gate_snapshot_path",), "governance/other.json"),
     "gate_snapshot_path"),
    ("manifest_path", _set(("manifest_path",), "governance/other.json"), "manifest_path is"),
    ("manifest_sha256", _set(("manifest_sha256",), "zzz"), "manifest_sha256 is not a valid"),
    ("manifest_git_blob", _set(("manifest_git_blob",), "zzz"), "manifest_git_blob is not a valid"),
    ("manifest_size", _set(("manifest_size",), 0), "manifest_size is not a valid"),
    ("upstream_declared_source_revision", _set(("upstream_declared_source_revision",), "zzz"),
     "upstream_declared_source_revision is not a valid"),
    ("vendor_root", _set(("vendor_root",), "docs/upstream/other"), "vendor_root is"),
    ("vendor_prefixes", _set(("vendor_prefixes",), ["schemas/"]), "vendor_prefixes is"),
    ("vendor_excludes", _set(("vendor_excludes",), ["oaif/", "tests/", "governance/"]),
     "vendor_excludes is"),
    ("authorization_completeness.carried_gate_count",
     _set(("authorization_completeness", "carried_gate_count"), 10), "carried_gate_count is"),
    ("authorization_completeness.declared_gate_count",
     _set(("authorization_completeness", "declared_gate_count"), 10), "declared_gate_count is"),
    ("authorization_completeness.omitted_gate_count",
     _set(("authorization_completeness", "omitted_gate_count"), 3), "omitted_gate_count is"),
    ("authorization_completeness.key_names_are_upstream",
     _set(("authorization_completeness", "key_names_are_upstream"), False),
     "key_names_are_upstream"),
    ("authorization_completeness.values_are_verbatim",
     _set(("authorization_completeness", "values_are_verbatim"), False), "values_are_verbatim"),
    ("authorization_completeness.positive_states_are_not_zarc_readiness",
     _set(("authorization_completeness", "positive_states_are_not_zarc_readiness"), "all fine"),
     "no longer disclaims the positive upstream states"),
    ("authorization_completeness.read_from",
     _set(("authorization_completeness", "read_from"), "x"), "read_from is"),
    ("authorization_completeness.read_via",
     _set(("authorization_completeness", "read_via"), "gh api main"), "read_via"),
    ("authorization_completeness.source.path",
     _set(("authorization_completeness", "source", "path"), "x"), "source.path is"),
    ("authorization_completeness.source.sha256",
     _set(("authorization_completeness", "source", "sha256"), H64), "source.sha256 is"),
    ("authorization_completeness.source.git_blob",
     _set(("authorization_completeness", "source", "git_blob"), H40), "source.git_blob is"),
    ("authorization_completeness.source.size",
     _set(("authorization_completeness", "source", "size"), 1), "source.size is"),
    ("authorization_completeness.source.candidate_commit",
     _set(("authorization_completeness", "source", "candidate_commit"), "deadbeef"),
     "source.candidate_commit is"),
    ("authorization_completeness.source", _drop(("authorization_completeness", "source")),
     "authorization_completeness.source is absent"),
    ("upstream_ci_evidence run ids collapse",
     _set(("upstream_ci_evidence", "at_source_revision", "run_id"), 50425732087), "same run id"),
    ("upstream_ci_evidence.at_candidate_commit.observed",
     _set(("upstream_ci_evidence", "at_candidate_commit", "observed"), "2027-01-01"),
     "at_candidate_commit.observed"),
    ("upstream_ci_evidence.at_candidate_commit.scope",
     _set(("upstream_ci_evidence", "at_candidate_commit", "scope"), "upstream passed"),
     "at_candidate_commit.scope"),
    ("upstream_ci_evidence.at_source_revision.scope",
     _set(("upstream_ci_evidence", "at_source_revision", "scope"), "at candidate commit"),
     "at_source_revision.scope"),
    ("upstream_ci_evidence", _drop(("upstream_ci_evidence",)), "upstream_ci_evidence block is absent"),
    ("staleness.upstream_pre_main_equals_main",
     _set(("staleness", "upstream_pre_main_equals_main"), False), "upstream_pre_main_equals_main"),
    ("staleness.upstream_pre_main_commit", _set(("staleness", "upstream_pre_main_commit"), H40),
     "upstream_pre_main_equals_main"),
    ("staleness.upstream_main_commit", _set(("staleness", "upstream_main_commit"), "deadbeef"),
     "upstream_main_commit is not a 40-hex"),
    ("staleness.gate_snapshot_unchanged_between_candidate_and_upstream_main",
     _set(("staleness", "gate_snapshot_unchanged_between_candidate_and_upstream_main"), False),
     "gate_snapshot_unchanged_between_candidate_and_upstream_main disagrees"),
    ("staleness.gate_snapshot_blob_at_upstream_main",
     _set(("staleness", "gate_snapshot_blob_at_upstream_main"), H40),
     "gate_snapshot_unchanged_between_candidate_and_upstream_main disagrees"),
    ("staleness.candidate_commits_behind_upstream_main",
     _set(("staleness", "candidate_commits_behind_upstream_main"), 999),
     "point_in_time_observation"),
    ("staleness.measured_utc", _set(("staleness", "measured_utc"), "2027-01-01T00:00:00Z"),
     "staleness.measured_utc"),
    ("staleness.method", _set(("staleness", "method"), "gh api"), "staleness.method"),
    ("staleness.reading_rule", _set(("staleness", "reading_rule"), "see above"),
     "staleness.reading_rule"),
    ("staleness", _drop(("staleness",)), "staleness block is absent"),
    ("authority.interface_semantics", _set(("authority", "interface_semantics"), "elsewhere"),
     "authority.interface_semantics is"),
    ("authority.duplicate_canonical_contract_model_in_ZARC",
     _set(("authority", "duplicate_canonical_contract_model_in_ZARC"), True),
     "must stay recorded false"),
    ("authority", _drop(("authority",)), "authority block is absent"),
    ("license", _drop(("license",)), "license block is absent"),
    ("authorization", _drop(("authorization",)), "authorization block is absent"),
    ("authorization.normative_admission deleted",
     _drop(("authorization", "normative_admission")), "authorization gate names differ"),
    ("authorization.consumer_cutover_authorized invented",
     _set(("authorization", "consumer_cutover_authorized"), True),
     "authorization gate names differ"),
    ("upstream_counts names", _drop(("upstream_counts", "wire_slices")),
     "upstream_counts names"),
    ("upstream_counts", _drop(("upstream_counts",)), "upstream_counts block is absent"),
    ("upstream_counts.model_slices", _set(("upstream_counts", "model_slices"), 9),
     "not arithmetically closed"),
    ("upstream_counts.native_slices", _set(("upstream_counts", "native_slices"), 24),
     "not arithmetically closed"),
    ("upstream_counts.wire_slices", _set(("upstream_counts", "wire_slices"), 14),
     "not arithmetically closed"),
    ("upstream_counts.executable_slices", _set(("upstream_counts", "executable_slices"), 47),
     "not arithmetically closed"),
    ("upstream_counts.catalog_entries", _set(("upstream_counts", "catalog_entries"), 104),
     "not arithmetically closed"),
    ("upstream_counts.planned_not_tested", _set(("upstream_counts", "planned_not_tested"), 56),
     "not arithmetically closed"),
    ("upstream_counts.fully_qualified type", _set(("upstream_counts", "fully_qualified"), "yes"),
     "upstream_counts.fully_qualified is not a non-negative count"),
    ("candidate_tree deleted", _drop(("candidate_tree",)), "candidate_tree is None"),
    ("gate_snapshot_sha256 deleted", _drop(("gate_snapshot_sha256",)),
     "gate_snapshot_sha256 is not a valid"),
    ("manifest_size deleted", _drop(("manifest_size",)), "manifest_size is not a valid"),
    ("provenance empty", _set(("provenance",), []), "provenance must be a non-empty list"),
    ("provenance deleted", _drop(("provenance",)), "provenance must be a non-empty list"),
    ("provenance undated", _set(("provenance",), ["DELEGATED_AGENT_AUTHORITY_PIN"]),
     "must carry the date"),
    ("provenance asserts authority",
     _set(("provenance",), ["DELEGATED_AGENT_AUTHORITY_APPROVED_2026-12-19"]),
     "asserts an authority no gate grants"),
    ("normative_admission written as a top-level grant",
     _set(("normative_admission",), True), "appears as a top-level claim"),
    ("consumer_cutover_authorized written as a top-level grant",
     _set(("consumer_cutover_authorized",), True), "appears as a top-level claim"),
    ("product_acceptance written as a top-level grant",
     _set(("product_acceptance",), "PASS"), "appears as a top-level claim"),
    ("candidate_freeze_status written as a top-level grant",
     _set(("candidate_freeze_status",), "UNFROZEN"), "appears as a top-level claim"),
    ("artifact_set_aggregate_sha256 invented at the top level",
     _set(("artifact_set_aggregate_sha256",), H64), "appears as a top-level claim"),
    ("candidate pin claims supersession of the review pin",
     _set(("relationship_to_review_pin",), {"supersedes_existing_review_pin": True,
                                            "existing_review_pin_status": REVIEW_PIN_STATUS}),
     "must not supersede the review pin"),
    ("candidate pin misstates the review pin status",
     _set(("relationship_to_review_pin",), {"supersedes_existing_review_pin": False,
                                            "existing_review_pin_status": "SUPERSEDED"}),
     "review pin status must stay recorded as REVIEW_ONLY"),
) + tuple(
    (f"authorization.{gate}", _set(("authorization", gate), GATE_GRANTS[gate]),
     f"authorization gate {gate}")
    for gate in sorted(RECORDED_AUTHORIZATION))

# Two claims the record makes that a record-internal reading cannot judge, because the value is a
# property of the bytes rather than of the prose. They must not pass silently: the vendored
# comparison is what refuses them.
BYTE_DERIVED_CLAIMS = (
    ("candidate_tree", _set(("candidate_tree",), H40), "the vendor subset names tree"),
    ("manifest_format", _set(("manifest_format",), "oaif.baseline/1.9.9"),
     "the integrity record reads format"),
    ("upstream_counts.fully_qualified", _set(("upstream_counts", "fully_qualified"), 1),
     "the vendored catalog measures"),
    ("upstream_declared_source_revision agrees with the record",
     _set(("upstream_declared_source_revision",), H40),
     "the integrity record declares source_revision"),
)

# The identity fields the pin claims for the two upstream documents it names. Desynchronising any
# of them must be refused against the bytes, by name, quoting what the bytes are.
RECORDED_IDENTITIES = (
    ("gate_snapshot_sha256", H64),
    ("gate_snapshot_git_blob", H40),
    ("gate_snapshot_size", 1),
    ("manifest_sha256", H64),
    ("manifest_git_blob", H40),
    ("manifest_size", 1),
)


def _edit_json(path, mutate):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    mutate(payload)
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _xor_first_byte(path):
    data = Path(path).read_bytes()
    Path(path).write_bytes(bytes([data[0] ^ 0x20]) + data[1:])


def _append_byte(path):
    """Change the bytes while leaving the document parseable, so a digest is what differs."""
    with open(path, "ab") as handle:
        handle.write(b"\n")


def _truncate(path):
    Path(path).write_bytes(Path(path).read_bytes()[:40])


def _drop_subset_entry(manifest, path):
    manifest["files"] = [e for e in manifest["files"] if e["path"] != path]
    manifest["file_count"] = len(manifest["files"])


def _code_literals(text):
    """String constants and identifiers from a module's code, excluding docstrings.

    Used by the schema census in PinSchemaAuthorityTests, which has to fail on a fourth *schema in
    use*, not on prose explaining why the retired one was dropped - prose about the retirement is
    exactly what the D1 reconciliation should leave behind. Textual comment-stripping cannot draw
    that line honestly (an assignment's right-hand side ends in "=" just as a docstring's line
    does), so this parses the module and takes every ``ast.Constant`` string plus every name,
    skipping each node's docstring. A schema id that reaches a comparison or an assignment survives;
    one that only appears in a comment or a triple-quoted explanation does not. pin.py carries the
    retired pair in a comment for exactly that reason, so the census must not read comments.
    """
    tree = ast.parse(text)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
        elif isinstance(node, ast.Name):
            out.append(node.id)
        elif isinstance(node, (ast.Attribute, ast.ClassDef, ast.FunctionDef)):
            out.append(node.attr if isinstance(node, ast.Attribute) else node.name)
    for node in tree.body + [n for n in ast.walk(tree)
                             if isinstance(n, (ast.ClassDef, ast.FunctionDef))]:
        body = getattr(node, "body", [])
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            # The docstring is reached as ``.value.value``: str() of an ast.Constant yields the node
            # repr, not its text, so comparing the repr against the collected strings removes
            # nothing and every docstring silently survives the census.
            doc = body[0].value.value
            while doc in out:
                out.remove(doc)
    return "\n".join(out)


def _consumer_pin_schema_census(root):
    """Every ``oaif.consumer-*-pin/N`` schema id that source code actually uses, with its sites."""
    pattern = re.compile(r"oaif\.consumer-[a-z-]+-pin/\d+")
    found = {}
    for path in sorted((root / "src").rglob("*.py")) + sorted((root / "tests").rglob("*.py")):
        for match in pattern.findall(_code_literals(path.read_text(encoding="utf-8"))):
            found.setdefault(match, set()).add(path.relative_to(root).as_posix())
    return found


def _retired_vocabulary():
    """The invented pair the loader used to assert, assembled at runtime rather than written out.

    Holding either name as a literal would make this file the one place in the tree still naming a
    schema and a status that no document carries - which is precisely what the census forbids. The
    separator matters: the retired status read CANDIDATE_NOT_AUTHORIZED_FOR_CONSUMER_CUTOVER, so the
    two halves are joined with an underscore. Dropping it would leave a token no file could ever
    match and a guard that passes because it searches for nothing.
    """
    return ("oaif." + "-".join(("consumer", "candidate", "pin")) + "/1",
            "_".join(("CANDIDATE_NOT_AUTHORIZED", "FOR_CONSUMER_CUTOVER")))


# Byte-level refusals: ``tree`` says which committed directory the file lives in, ``path`` is its
# location inside that tree, and ``token`` must appear in the blocking reason.
TAMPER_CASES = (
    ("gate snapshot bytes differ from the recorded identity", "root", GATE_SNAPSHOT_PATH,
     _append_byte, "pin claims gate_snapshot_sha256"),
    ("gate snapshot is not parseable JSON", "root", GATE_SNAPSHOT_PATH,
     _truncate, "vendored release gates are UNREADABLE"),
    ("gate snapshot declares a different format", "root", GATE_SNAPSHOT_PATH,
     lambda p: _edit_json(p, lambda d: d.__setitem__("format", "oaif.release-gates/1")),
     "the vendored gate file reads format"),
    ("gate snapshot unfreezes the candidate", "root", GATE_SNAPSHOT_PATH,
     lambda p: _edit_json(p, lambda d: d.__setitem__("status", "UNFROZEN")),
     "the vendored gate file reads status"),
    ("gate snapshot grants normative admission", "root", GATE_SNAPSHOT_PATH,
     lambda p: _edit_json(p, lambda d: d["gates"].__setitem__("normative_admission", "APPROVED")),
     "not the frozen gate set"),
    ("integrity record bytes differ from the recorded identity", "subset", MANIFEST_PATH,
     _append_byte, "the pin claims manifest_sha256"),
    ("integrity record is not parseable JSON", "subset", MANIFEST_PATH,
     _truncate, "the upstream integrity record"),
    ("integrity record counts differ from the pin", "subset", MANIFEST_PATH,
     lambda p: _edit_json(p, lambda d: d["counts"].__setitem__("catalog_entries", 104)),
     "the integrity record's counts block is not the pin's upstream_counts"),
    ("subset entry digest is stale", "subset", "VENDOR-MANIFEST.json",
     lambda p: _edit_json(p, lambda d: d["files"][0].__setitem__("sha256", H64)),
     "claims sha256 as"),
    ("subset file count is stale", "subset", "VENDOR-MANIFEST.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("file_count", VENDOR_SUBSET_FILE_COUNT - 1)),
     "the vendor subset file_count"),
    ("subset names a different upstream tree", "subset", "VENDOR-MANIFEST.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("candidate_tree", H40)),
     "the vendor subset names tree"),
    ("subset names a different integrity record", "subset", "VENDOR-MANIFEST.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("manifest_path", "governance/other.json")),
     "the vendor subset names integrity record"),
    ("subset manifest schema drifts", "subset", "VENDOR-MANIFEST.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("schema", "zarc.oaif-vendor-subset/1.9.9")),
     "vendor subset manifest schema"),
    ("catalog adds a qualified slice", "subset", CATALOG_PATH,
     lambda p: _edit_json(p, lambda d: d["entries"][0].__setitem__("state", "QUALIFIED")),
     "the vendored catalog measures"),
    ("artifact set manifest aggregate drifts", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("aggregate_sha256", H64)),
     "the vendored manifest records aggregate"),
    ("artifact set manifest names another origin commit", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("origin_commit", H40)),
     "vendor manifest origin differs from the pinned candidate commit"),
    ("artifact set manifest names another repository", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("origin_repository", "someone-else/OAIF")),
     "names origin_repository"),
    ("artifact set manifest records an acceptance claim", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d["claims"].__setitem__("product_acceptance", "PASS")),
     "claims.product_acceptance"),
    ("artifact set manifest records a rights clearance", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d["rights"].__setitem__("rights_clearance", "RECORDED")),
     "no longer records the Apache-2.0 grant"),
    ("artifact set manifest loses its authority input identity", "root", "vendor-manifest.json",
     lambda p: _edit_json(
         p, lambda d: d["authority_inputs"]["files"][0].__setitem__("sha256", H64)),
     "authority input sha256"),
    ("artifact set manifest stops naming a read-only extraction", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("extraction_method", "working tree copy")),
     "read-only"),
    ("artifact set manifest drifts its own schema", "root", "vendor-manifest.json",
     lambda p: _edit_json(p, lambda d: d.__setitem__("schema", "zarc.oaif200-candidate-vendor/0")),
     "is not a zarc.oaif200-candidate-vendor/1 record"),
)


class CandidateComparison200Tests(unittest.TestCase):
    """The 2.0.0 counterpart of the retired DRAFT candidate-comparison guarantee."""

    @classmethod
    def setUpClass(cls):
        cls.pin = load_candidate_pin()
        cls.review = load_review_pin()
        cls.comparison = compare_candidate_against_review_pin(cls.pin, cls.review)

    def test_candidate_pin_compares_read_only_against_the_review_pin(self):
        # Distinguishing assertions, not only substring presence: a comparison that silently
        # refused, or that reported the wrong pair of records, must fail here.
        self.assertEqual(self.comparison["status"], "COMPARED")
        self.assertEqual(self.comparison["breaches"], [])
        self.assertEqual(self.comparison["candidate_commit"], CANDIDATE_COMMIT)
        self.assertEqual(self.comparison["candidate_version"], "2.0.0")
        self.assertEqual(self.comparison["candidate_status"], PIN_STATUS)
        self.assertEqual(self.comparison["candidate_milestone"], PIN_MILESTONE)
        self.assertEqual(self.comparison["candidate_formal_approval"], PIN_FORMAL_APPROVAL)
        self.assertIsNone(self.comparison["candidate_reviewer"])
        self.assertEqual(self.comparison["candidate_normative_admission"], "NOT_APPROVED")
        self.assertEqual(self.comparison["candidate_consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(self.comparison["review_commit"], REVIEW_PIN_CANDIDATE_COMMIT)
        self.assertEqual(self.comparison["review_version"], REVIEW_PIN_CANDIDATE_VERSION)
        self.assertEqual(self.comparison["review_status"], REVIEW_PIN_STATUS)
        self.assertIs(self.comparison["review_normative_admission"], False)
        # The candidate record says nothing about the review pin, and the comparison reports that
        # as measured rather than inventing a relationship block to agree with.
        self.assertIs(self.comparison["candidate_records_supersession"], False)
        self.assertEqual(self.comparison["candidate_relationship_field"], "ABSENT_FROM_RECORD")
        self.assertEqual(self.comparison["supersession_scope"], "LIVE_CONSUMPTION_ONLY")
        self.assertEqual(self.comparison["authority_transfer"], "NONE_RECORDED")
        self.assertIn("NEITHER_CARRIES_NORMATIVE_ADMISSION", self.comparison["relationship"])
        self.assertIn("PENDING", self.comparison["normative_approval"])
        self.assertEqual(self.comparison["consumer_cutover"], "NOT_AUTHORIZED")

    def test_comparison_reports_measured_refusals_instead_of_a_licence_assumption(self):
        # The retired test asserted ``license == "MIT"`` for every drafted contract. The
        # candidate is Apache-2.0 with rights clearance NOT_RECORDED upstream, so the 2.0.0
        # counterpart asserts the measured gate and refuses a licence claim nobody recorded.
        self.assertEqual(self.comparison["candidate_rights_clearance"],
                         REQUIRED_GATE_DISPOSITIONS["rights_clearance"])
        self.assertNotIn("MIT", json.dumps(self.comparison))
        self.assertEqual(self.pin["candidate_repository"], CANDIDATE_REPOSITORY)
        self.assertEqual(self.pin["license"]["spdx"], LICENSE_SPDX)
        self.assertIn("does not extend", self.pin["license"]["note"])
        self.assertIn("MIT", self.pin["license"]["note"])

    def test_review_pin_record_stays_in_force_and_unchanged(self):
        self.assertEqual(self.review["schema"], REVIEW_PIN_SCHEMA)
        self.assertEqual(self.review["status"], REVIEW_PIN_STATUS)
        self.assertEqual(self.review["candidate_commit"], REVIEW_PIN_CANDIDATE_COMMIT)
        self.assertEqual(self.review["candidate_version"], REVIEW_PIN_CANDIDATE_VERSION)
        self.assertIs(self.review["normative_admission"], False)
        # The supersession account is the review record's own, and it is narrow: live consumption
        # only, named by path, with its own admission still false.
        self.assertEqual(self.review["superseded_by"],
                         CANDIDATE_PIN_PATH.relative_to(CANDIDATE_PIN_PATH.parents[1]).as_posix())
        self.assertEqual(self.comparison["review_superseded_by"], self.review["superseded_by"])
        self.assertEqual(self.comparison["review_superseded_on"], self.review["superseded_on"])
        paths = [entry["path"] for entry in self.review["superseding_records"]]
        self.assertIn(str(self.review["superseded_by"]), paths)
        self.assertIn("does not transfer authority", self.review["//"])
        self.assertIn("NOT an independent human review", self.review["//"])

    def test_comparison_does_not_mutate_either_committed_record(self):
        before = (CANDIDATE_PIN_PATH.read_bytes(), REVIEW_PIN_PATH.read_bytes())
        compare_candidate_against_review_pin()
        after = (CANDIDATE_PIN_PATH.read_bytes(), REVIEW_PIN_PATH.read_bytes())
        self.assertEqual(before, after)
        self.assertEqual(load_candidate_pin(), self.pin)
        self.assertEqual(load_review_pin(), self.review)

    def test_authority_dispositions_on_the_pin_stay_refused(self):
        # The record's dispositions are the point of it. Each lives where the published document
        # actually carries it, and each is the counterpart of an assertion the earlier module made
        # against a field name that does not exist.
        self.assertEqual(self.pin["status"], PIN_STATUS)
        self.assertEqual(self.pin["milestone"], PIN_MILESTONE)
        self.assertEqual(self.pin["formal_approval"], PIN_FORMAL_APPROVAL)
        # The record carries a null reviewer and a null review date, which is how "none exists" is
        # written; a name in either field is the move this module refuses.
        self.assertIsNone(self.pin["reviewer"])
        self.assertIsNone(self.pin["review_date"])
        self.assertNotIn("normative_admission", self.pin)
        self.assertNotIn("consumer_cutover_authorized", self.pin)
        authorization = self.pin["authorization"]
        self.assertEqual(authorization["normative_admission"],
                         REQUIRED_GATE_DISPOSITIONS["normative_admission"])
        self.assertEqual(authorization["consumer_cutover"],
                         REQUIRED_GATE_DISPOSITIONS["consumer_cutover"])
        self.assertIs(self.pin["authority"]["duplicate_canonical_contract_model_in_ZARC"], False)
        self.assertEqual(self.pin["authority"]["interface_semantics"], INTERFACE_AUTHORITY)
        self.assertIn("not authorized", self.pin["title"].lower())
        self.assertIn("ZARC contract authority is unchanged", self.pin["meaning"])

    def test_authorization_restates_every_upstream_refusal(self):
        authorization = self.pin["authorization"]
        for gate, expected in sorted(REQUIRED_GATE_DISPOSITIONS.items()):
            with self.subTest(gate=gate):
                self.assertEqual(authorization[gate], expected)
        # The gate set is not trimmed to the six that are interesting: every disposition the
        # candidate file carries must appear in the pin verbatim, so a silently dropped
        # "NOT_RUN" cannot narrow what the pin commits to.
        report = vendored_pin_verification()
        self.assertEqual(authorization, report["gates"]["gates"])
        for gate, value in sorted(report["gates"]["gates"].items()):
            with self.subTest(upstream_gate=gate):
                self.assertEqual(authorization[gate], value)
        # The two states that read as progress are carried, not hidden, and the record keeps
        # disclaiming them as ZARC readiness.
        for gate, value in sorted(POSITIVE_UPSTREAM_GATE_STATES.items()):
            self.assertEqual(authorization[gate], value)
        disclaim = self.pin["authorization_completeness"]["positive_states_are_not_zarc_readiness"]
        for gate in POSITIVE_UPSTREAM_GATE_STATES:
            self.assertIn(gate, disclaim)

    def test_pin_consistency_is_clean_against_committed_data(self):
        result = pin_consistency()
        self.assertEqual(self.pin["schema"], PIN_SCHEMA)
        self.assertEqual(result["verdict"], "CONSISTENT")
        self.assertEqual(result["breaches"], [])
        self.assertEqual(result["dispositions"]["status"], PIN_STATUS)
        self.assertEqual(result["dispositions"]["normative_admission"], "NOT_APPROVED")
        self.assertEqual(result["dispositions"]["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertIsNone(result["dispositions"]["reviewer"])
        self.assertIsNone(result["dispositions"]["review_date"])

    def test_an_approved_looking_pin_is_refused_however_it_is_written(self):
        # Refusing an approved-looking pin is the module's purpose, and a grant can be written
        # many ways. Every gate name, and every name an earlier reader assumed the record used, is
        # tried with every non-refusal value this module recognises.
        values = ("APPROVED", "AUTHORIZED", "GRANTED", "RATIFIED", "RECORDED", "RUN", "PASS",
                  "COMPLETE", True, 1)
        for key in TOP_LEVEL_GRANT_KEYS:
            for value in values:
                if value in REFUSAL_VALUES:
                    continue
                with self.subTest(key=key, value=value):
                    mutated = copy.deepcopy(self.pin)
                    mutated[key] = value
                    result = pin_consistency(mutated)
                    self.assertEqual(result["verdict"], "INCONSISTENT")
                    self.assertIn("appears as a top-level claim", "; ".join(result["breaches"]))

    def test_the_candidate_pin_may_describe_the_review_pin_only_as_a_refusal(self):
        # The published record says nothing about the review pin. If it ever grows a relationship
        # block, the honest form of it is accepted and the dishonest form is not, in both
        # predicates that read the record.
        honest = copy.deepcopy(self.pin)
        honest["relationship_to_review_pin"] = {"supersedes_existing_review_pin": False,
                                               "existing_review_pin_status": REVIEW_PIN_STATUS}
        self.assertEqual(pin_consistency(honest)["breaches"], [])
        self.assertEqual(pin_consistency(honest)["dispositions"]["review_pin_relationship"],
                         "PRESENT")
        self.assertEqual(compare_candidate_against_review_pin(honest)["status"], "COMPARED")
        self.assertEqual(self.comparison["candidate_relationship_field"], "ABSENT_FROM_RECORD")
        self.assertEqual(pin_consistency()["dispositions"]["review_pin_relationship"],
                         "ABSENT_FROM_RECORD")
        for field, poison in (("supersedes_existing_review_pin", True),
                              ("existing_review_pin_status", "APPROVED")):
            with self.subTest(field=field):
                mutated = copy.deepcopy(self.pin)
                mutated["relationship_to_review_pin"] = {field: poison}
                self.assertEqual(pin_consistency(mutated)["verdict"], "INCONSISTENT")
                self.assertEqual(compare_candidate_against_review_pin(mutated)["status"],
                                 "COMPARISON_REFUSED")

    def test_pin_fails_closed_when_any_authority_field_is_flipped(self):
        for label, mutate, expected in FAIL_CLOSED_FIELDS:
            with self.subTest(field=label):
                mutated = copy.deepcopy(self.pin)
                mutate(mutated)
                result = pin_consistency(mutated)
                self.assertEqual(result["verdict"], "INCONSISTENT")
                self.assertEqual(len(result["breaches"]), 1,
                                 f"flipping {label} must produce exactly one named breach, got "
                                 f"{result['breaches']}")
                self.assertIn(expected, result["breaches"][0])

    def test_record_only_reading_cannot_judge_the_byte_derived_claims(self):
        # Honest accounting rather than a silent pass: these claims are properties of the vendored
        # bytes, so the record-internal predicate stays quiet and the byte comparison refuses.
        for label, mutate, token in BYTE_DERIVED_CLAIMS:
            with self.subTest(claim=label):
                mutated = copy.deepcopy(self.pin)
                mutate(mutated)
                self.assertEqual(pin_consistency(mutated)["breaches"], [])
                result = vendored_pin_verification(mutated)
                self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
                self.assertTrue(any(token in breach for breach in result["breaches"]),
                                f"no breach named {token!r}: {result['breaches']}")

    def test_pinned_artifact_set_names_the_observation_bearing_contract(self):
        # Counterpart of the retired ``draft_surface_contracts`` assertion: the pinned set the
        # aggregate is built over must still contain the contract documents the consumer path
        # depends on, by path, at the pinned revision.
        entries = artifact_set_entries()["files"]
        paths = {entry["path"] for entry in entries}
        self.assertEqual(len(paths), ARTIFACT_SET_COUNT)
        for required in ("examples/bindings/observation.yaml", "examples/temperature.yaml",
                         "examples/temperature.json", "schemas/interface.schema.json"):
            with self.subTest(path=required):
                self.assertIn(required, paths)
        ids = {vector["id"] for vector in vector_index()["vectors"]}
        self.assertIn("org.example.wire_observation", ids)


class AuthorityClaimsOnTheVendoredManifest(unittest.TestCase):
    """Where the acceptance claims actually live, asserted against the committed bytes.

    The DRAFT-era reading put a ``claims`` block and a ``zarc_authority`` block on the pin record
    itself. The 2.0.0 candidate pin carries neither - it records upstream authority by quoting the
    gate snapshot, which is why ``test_authority_dispositions_on_the_pin_stay_refused`` asserts
    those names are absent from it. The ``claims`` block does exist, under almost exactly those
    names, on ``vendor-manifest.json`` beside the pinned 44-file artifact set. That is where the
    acceptance refusals live, so the coverage runs here against the document that carries them
    instead of being deleted with the field it was originally written against.

    Every assertion below is a refusal. Nothing here records, implies or requires product
    acceptance, normative admission, independent review or consumer cutover; the guard is that the
    committed bytes keep saying ``NOT RUN`` and ``False``, and that the verification path keeps
    blocking when they stop saying so.
    """

    @classmethod
    def setUpClass(cls):
        cls.manifest = vendor_manifest(VENDORED_ROOT / VENDORED_MANIFEST)

    def test_vendored_manifest_claims_stay_refusals(self):
        claims = self.manifest["claims"]
        self.assertEqual(claims["product_acceptance"], "NOT RUN")
        self.assertIs(claims["normative_admission"], False)
        self.assertIs(claims["consumer_cutover_authorized"], False)
        self.assertEqual(claims["independent_review"], "NOT_RUN")
        self.assertTrue(claims["verbatim_upstream_bytes"])
        self.assertEqual(self.manifest["aggregate_sha256"], ARTIFACT_SET_AGGREGATE)
        self.assertEqual(self.manifest["origin_commit"], CANDIDATE_COMMIT)

    def test_flipping_a_vendored_claim_blocks_verification(self):
        # The claims are not decoration: vendored_pin_verification reads each one, so every one has
        # to refuse when it drifts toward acceptance. Tampering happens on a copy of the committed
        # bytes; the repository files are never rewritten.
        work = Path(tempfile.mkdtemp(prefix="oaif200-claims-"))
        try:
            copy_root = work / VENDORED_ROOT.name
            shutil.copytree(VENDORED_ROOT, copy_root)
            manifest_path = copy_root / VENDORED_MANIFEST
            original = manifest_path.read_bytes()
            # Non-vacuity control, taken on the same copy the tampering is done to: if merely
            # relocating the vendored tree were enough to block, every case below would "pass"
            # without the loader reading a single claim.
            control = vendored_pin_verification(root=copy_root)
            self.assertEqual(control["breaches"], [],
                             f"the untampered copy already blocks, so the tampering proves "
                             f"nothing: {control['breaches']}")
            self.assertEqual(control["verdict"], "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
            for key, poisoned in (("product_acceptance", "PASS"),
                                  ("normative_admission", True),
                                  ("consumer_cutover_authorized", True),
                                  ("independent_review", "RUN")):
                with self.subTest(claim=key):
                    payload = json.loads(original)
                    payload["claims"][key] = poisoned
                    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
                    result = vendored_pin_verification(root=copy_root)
                    self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
                    self.assertTrue(any(key in breach for breach in result["breaches"]),
                                    f"no breach named {key!r}: {result['breaches']}")
        finally:
            shutil.rmtree(work, ignore_errors=True)


class PinSchemaAuthorityTests(unittest.TestCase):
    """One consumer pin schema per record, and no predicate written against an absent field.

    This is the regression the B9 / ZL-LEG-07 finding actually needs. The defect was not that the
    loader used the wrong string once; it was that the loader, the tests and the published record
    had drifted into three vocabularies for one document, and every reader kept asserting its own.
    Owner decision D1 settled it the other way round - the validator is corrected to the record, not
    the record to the validator - so what has to be held in place is the reconciliation itself:
    these tests fail if a fourth schema name appears in code, if the retired invented vocabulary
    comes back, if a predicate is written against a field the record does not carry, or if a second
    manually maintained authority is created for the same concern instead of being referenced.
    """

    # The two names that may be live: the review pin (/1, OAIF 0.1.0-candidate.1) and the candidate
    # pin (/2, OAIF 2.0.0, the schema docs/oaif-2.0.0-candidate-pin.json actually carries). A third
    # consumer-pin schema anywhere in src/ or tests/ means somebody invented another one rather than
    # reading the record.
    KNOWN_CONSUMER_PIN_SCHEMAS = ("oaif.consumer-review-pin/1", "oaif.consumer-review-pin/2")

    def test_no_fourth_consumer_pin_schema_is_introduced(self):
        root = Path(__file__).resolve().parents[1]
        found = _consumer_pin_schema_census(root)
        self.assertEqual(sorted(found), sorted(self.KNOWN_CONSUMER_PIN_SCHEMAS),
                         f"consumer-pin schema names in this repository: {found}")
        self.assertNotIn(_retired_vocabulary()[0], found)

    def test_the_invented_vocabulary_is_retired_from_source(self):
        root = Path(__file__).resolve().parents[1]
        retired = _retired_vocabulary()
        # Positive control, so the census cannot go vacuous by losing the tokens it looks for: this
        # very file explains the retirement in prose, so the status token IS present in the raw text
        # and must still name no code site. If the docstring stripping in _code_literals ever stops
        # working, the assertion below is what turns that into a red suite rather than a silent one.
        self.assertIn(retired[1], (root / "tests" / Path(__file__).name).read_text(encoding="utf-8"))
        for token in retired:
            # No self-exclusion: the retired pair is assembled at runtime by _retired_vocabulary, so
            # this file names neither token in code either. Excluding the guard from its own census
            # would be the same act of drift the B9 finding describes.
            hits = [path.relative_to(root).as_posix() for path in
                    list((root / "src").rglob("*.py")) + list((root / "tests").rglob("*.py"))
                    if token in _code_literals(path.read_text(encoding="utf-8"))]
            self.assertEqual(hits, [], f"{token} must name no module at all: {hits}")

    def test_every_predicate_reads_a_field_the_record_carries(self):
        # The root cause of the 17 errors and the six phantom baseline breaches: predicates written
        # against fields the published document never had. Rather than trust a hand-maintained list
        # of expected top-level keys (which would itself become a fourth vocabulary the day upstream
        # adds a field), this derives the requirement from the code: every literal field name the pin
        # module reads out of the record must exist in it. A future edit that guards on a new name
        # fails here until the record genuinely carries it.
        source = (Path(__file__).resolve().parents[1] / "src" / "engineering" /
                  "integration" / "oaif_candidate" / "pin.py").read_text(encoding="utf-8")
        read = set(re.findall(r"""pin\.get\(\s*["']([A-Za-z0-9_]+)["']""", source))
        read |= set(re.findall(r"""_field\(pin,\s*\(\s*["']([A-Za-z0-9_]+)["']""", source))
        # A read whose result is only used behind a presence/type check is defensive forward
        # compatibility, not a claim that today's record carries the field. Detect it structurally:
        # bind the name, then require its first use to sit inside an isinstance/in/`is not None`
        # test. Anything read and acted on unconditionally must resolve against the real record.
        guarded = set()
        quote = """["']"""
        binding = re.compile(r"^\s*(\w+) = pin\.get\(\s*" + quote + r"([A-Za-z0-9_]+)" +
                             quote + r"\s*\)$", re.M)
        for match in binding.finditer(source):
            var, field = match.group(1), match.group(2)
            uses = [line for line in source[match.end():].splitlines() if var in line]
            if not uses:
                continue
            first = uses[0].strip()
            if first.startswith("if") and ("isinstance(" + var in first or
                                           var + " is not None" in first or
                                           var + " in " in first):
                guarded.add(field)
        self.assertTrue(read, "no pin field reads were detected; the guard is not working")
        self.assertTrue(read - guarded,
                        "every detected field read is exempted as defensively guarded, so the "
                        "guard cannot fail")
        missing = sorted((read - guarded) - set(load_candidate_pin()))
        self.assertEqual(missing, [],
                         f"pin_consistency/vendored_pin_verification read fields the committed "
                         f"candidate pin does not carry: {missing}")

    def test_the_governance_pin_stays_a_distinct_referenced_concern(self):
        # docs/governance/oaif-2-0-0-candidate-pin.json pins the same upstream revision under
        # zarc.oaif-candidate-pin/1 for a different surface (the oaif2/authority and
        # oaif_consumer/pin_resolution readers), and it is not this module's record to retire. What
        # the estate rule forbids is a second *manually maintained authority for the same concern*:
        # so this asserts the two stay separated by schema and by reader, and that neither is
        # silently given the other's identity.
        governance = json.loads((Path(__file__).resolve().parents[1] / "docs" / "governance" /
                                 "oaif-2-0-0-candidate-pin.json").read_text(encoding="utf-8"))
        self.assertEqual(governance["schema"], "zarc.oaif-candidate-pin/1")
        self.assertEqual(governance["status"], "CANDIDATE_NOT_AUTHORIZED")
        self.assertEqual(governance["upstream"]["revision"], CANDIDATE_COMMIT)
        self.assertNotEqual(governance["schema"], load_candidate_pin()["schema"])
        # Its gates refuse what ours refuses; the two records may not disagree about authority.
        # Every gate the loader treats as a required refusal is declared here too, so the governance
        # record cannot quietly drop one and leave the two apart on the question of authorisation.
        gates = governance["authorization"]["gates"]
        for gate, expected in sorted(REQUIRED_GATE_DISPOSITIONS.items()):
            with self.subTest(gate=gate):
                self.assertIn(gate, gates)
                self.assertEqual(gates[gate], expected)


class RecordedIdentity200Tests(unittest.TestCase):
    """The digests the record claims, recomputed from the bytes it claims them over."""

    @classmethod
    def setUpClass(cls):
        cls.pin = load_candidate_pin()

    def test_recorded_gate_snapshot_identity_describes_the_committed_bytes(self):
        gate = VENDORED_ROOT / GATE_SNAPSHOT_PATH
        self.assertEqual(self.pin["gate_snapshot_path"], GATE_SNAPSHOT_PATH)
        self.assertEqual(self.pin["gate_snapshot_sha256"], sha256_file(gate))
        self.assertEqual(self.pin["gate_snapshot_git_blob"], git_blob_sha1_file(gate))
        self.assertEqual(self.pin["gate_snapshot_size"], gate.stat().st_size)
        # The same identity is recorded twice in the record, and both readings agree.
        source = self.pin["authorization_completeness"]["source"]
        self.assertEqual(source["path"], self.pin["gate_snapshot_path"])
        self.assertEqual(source["sha256"], self.pin["gate_snapshot_sha256"])
        self.assertEqual(source["git_blob"], self.pin["gate_snapshot_git_blob"])
        self.assertEqual(source["size"], self.pin["gate_snapshot_size"])

    def test_recorded_integrity_record_identity_describes_the_committed_bytes(self):
        record = VENDOR_SUBSET_ROOT / MANIFEST_PATH
        self.assertEqual(self.pin["manifest_path"], MANIFEST_PATH)
        self.assertEqual(self.pin["manifest_sha256"], sha256_file(record))
        self.assertEqual(self.pin["manifest_git_blob"], git_blob_sha1_file(record))
        self.assertEqual(self.pin["manifest_size"], record.stat().st_size)
        baseline = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(self.pin["manifest_format"], baseline["format"])
        self.assertEqual(self.pin["status"], baseline["status"])
        self.assertEqual(self.pin["upstream_declared_source_revision"], baseline["source_revision"])
        self.assertEqual(self.pin["upstream_counts"], baseline["counts"])
        completeness = self.pin["authorization_completeness"]
        self.assertEqual(completeness["read_from"], f"{VENDOR_RELATIVE_ROOT}/{GATE_SNAPSHOT_PATH}")
        self.assertIn(CANDIDATE_COMMIT, completeness["read_via"])

    def test_vendor_fields_describe_the_committed_subset(self):
        manifest = json.loads((VENDOR_SUBSET_ROOT / "VENDOR-MANIFEST.json")
                              .read_text(encoding="utf-8"))
        paths = [entry["path"] for entry in manifest["files"]]
        self.assertEqual(self.pin["vendor_root"], VENDOR_RELATIVE_ROOT)
        self.assertEqual(len(paths), VENDOR_SUBSET_FILE_COUNT)
        self.assertEqual(manifest["candidate_commit"], CANDIDATE_COMMIT)
        self.assertEqual(manifest["candidate_tree"], self.pin["candidate_tree"])
        # The prefixes the record vendored must cover every committed path, and the exclusions it
        # refused must match none of them: the code tree stays out.
        for prefix in self.pin["vendor_prefixes"]:
            self.assertIn(prefix, VENDOR_PREFIXES)
        self.assertEqual([p for p in paths if not p.startswith(tuple(self.pin["vendor_prefixes"]))],
                         [])
        self.assertEqual([p for p in paths if p.startswith(tuple(self.pin["vendor_excludes"]))], [])
        # The two excluded trees are the implementation and its tests: nothing executable, and
        # specifically nothing Python, is what the record says it vendored.
        self.assertEqual(sorted(self.pin["vendor_excludes"]), ["oaif/", "tests/"])
        self.assertEqual([p for p in paths if p.endswith(".py")], [])
        pinned = {entry["path"] for entry in artifact_set_entries()["files"]}
        self.assertTrue(pinned.issubset(set(paths)))

    def test_upstream_counts_are_measured_from_the_vendored_catalog(self):
        catalog = json.loads((VENDOR_SUBSET_ROOT / CATALOG_PATH).read_text(encoding="utf-8"))
        entries = catalog["entries"]
        counts = self.pin["upstream_counts"]
        self.assertEqual(counts["catalog_entries"], len(entries))
        self.assertEqual(counts["executable_slices"],
                         sum(1 for e in entries if e["state"] == "EXECUTABLE_SLICE"))
        self.assertEqual(counts["planned_not_tested"],
                         sum(1 for e in entries if e["state"] == "PLANNED_NOT_TESTED"))
        for kind in ("model", "native", "wire"):
            self.assertEqual(counts[f"{kind}_slices"],
                             sum(1 for e in entries if e["exercise_kind"] == kind.upper()))
        # Nothing upstream qualifies: the record claims zero, and the catalog supports it.
        self.assertEqual(counts["fully_qualified"], 0)
        self.assertEqual(counts["model_slices"] + counts["native_slices"] + counts["wire_slices"],
                         counts["executable_slices"])
        self.assertEqual(counts["executable_slices"] + counts["planned_not_tested"],
                         counts["catalog_entries"])

    def test_verification_refuses_claims_that_describe_other_bytes(self):
        for field, poisoned in RECORDED_IDENTITIES:
            with self.subTest(field=field):
                mutated = copy.deepcopy(self.pin)
                mutated[field] = poisoned
                result = vendored_pin_verification(mutated)
                self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
                named = [breach for breach in result["breaches"]
                         if field in breach and "the committed bytes are" in breach]
                self.assertTrue(named, f"no breach named {field} against the bytes: "
                                       f"{result['breaches']}")


class VendoredPinVerification200Tests(unittest.TestCase):
    """The verification a clean clone can run, and the ways it must refuse."""

    @classmethod
    def setUpClass(cls):
        cls.report = vendored_pin_verification()

    def test_vendored_bytes_verify_the_pin_with_no_checkout(self):
        self.assertEqual(self.report["verdict"], "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
        self.assertEqual(self.report["breaches"], [])
        self.assertIsNone(self.report["reason"])
        self.assertEqual(self.report["root"], str(VENDORED_ROOT))
        self.assertEqual(self.report["vendor_subset_root"], str(VENDOR_SUBSET_ROOT))
        self.assertEqual(self.report["vendor_subset_file_count"], VENDOR_SUBSET_FILE_COUNT)
        self.assertEqual(self.report["artifact_set"]["files_expected"], ARTIFACT_SET_COUNT)
        self.assertEqual(self.report["artifact_set"]["files_verified"], ARTIFACT_SET_COUNT)
        self.assertEqual(self.report["artifact_set"]["artifact_set_aggregate_sha256"],
                         ARTIFACT_SET_AGGREGATE)
        self.assertIn(str(ARTIFACT_SET_COUNT), ARTIFACT_SET_AGGREGATE_CONSTRUCTION)
        self.assertEqual(self.report["gates"]["format"], RELEASE_GATES_FORMAT)
        self.assertEqual(self.report["normative_admission"], "NOT_APPROVED")
        self.assertEqual(self.report["consumer_cutover"], "NOT_AUTHORIZED")

    def test_unreachable_upstream_claims_are_declared_not_assumed(self):
        # A claim no committed byte reproduces is reported with its measured reason. It is never
        # counted as a pass, and no verdict here depends on a repository ZARC does not vendor.
        self.assertEqual(sorted(self.report["unverified"]), sorted(UNVERIFIED_CLAIMS))
        for claim, why in self.report["unverified"].items():
            with self.subTest(claim=claim):
                self.assertTrue(why.strip())
        self.assertIn("candidate_tree", self.report["unverified"])
        self.assertIn("license.spdx", self.report["unverified"])
        self.assertNotIn("artifact_set_aggregate_sha256", self.report["unverified"])

    def test_verification_still_refuses_after_the_checkout_is_withdrawn(self):
        # Stronger than "this test happens not to call resolve_candidate_root": the resolver,
        # the environment variables and every default candidate path are removed, and the
        # committed verification must still reach its verdict. If any assertion here ever
        # needs a checkout, it fails rather than skipping.
        hold = {name: os.environ.pop(name, None) for name in
                (checkout_module.CANDIDATE_ROOT_ENVIRONMENT,
                 checkout_module.LEGACY_ROOT_ENVIRONMENT)}
        defaults = checkout_module.DEFAULT_CANDIDATE_CHECKOUTS
        resolver = checkout_module.resolve_candidate_root

        def forbidden(*args, **kwargs):
            raise AssertionError("vendored pin verification consulted a live checkout")

        try:
            checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = ()
            checkout_module.resolve_candidate_root = forbidden
            self.assertEqual(vendored_pin_verification()["verdict"],
                             "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
            self.assertEqual(compare_candidate_against_review_pin()["status"], "COMPARED")
            self.assertEqual(pin_consistency()["breaches"], [])
        finally:
            checkout_module.resolve_candidate_root = resolver
            checkout_module.DEFAULT_CANDIDATE_CHECKOUTS = defaults
            for name, value in hold.items():
                if value is not None:
                    os.environ[name] = value

    def test_the_optional_live_cross_check_fails_closed_without_a_checkout(self):
        # Not a substitute for the vendored verdict: proof that withdrawing the checkout turns
        # the live path red rather than quietly green.
        resolver = checkout_module.resolve_candidate_root
        try:
            checkout_module.resolve_candidate_root = lambda root=None: (
                None, "no candidate checkout is reachable in this workspace")
            result = verify_candidate_pin()
        finally:
            checkout_module.resolve_candidate_root = resolver
        self.assertEqual(result["verdict"], "PIN_BLOCKED")
        self.assertEqual(result["checkout"]["status"], "CANDIDATE_CHECKOUT_UNAVAILABLE")
        self.assertIn("no candidate checkout", result["reason"])

    def test_the_live_cross_check_cannot_pass_an_unresolved_revision(self):
        # The other half of the same rule: a checkout whose bytes match but whose revision cannot
        # be read is reported as unresolved with a stated reason, never as a quiet agreement.
        original = pin_module.checkout_report
        report = _candidate_checkout_report()
        report["revision"] = "UNAVAILABLE"
        try:
            pin_module.checkout_report = lambda root=None: report
            result = verify_candidate_pin()
        finally:
            pin_module.checkout_report = original
        self.assertEqual(result["verdict"], "PIN_CONTENT_VERIFIED_REVISION_UNRESOLVED")
        self.assertIn("not the pinned", result["reason"])
        self.assertIn("checkout_revision", result["unverified"])
        self.assertEqual(result["breaches"], [])
        # And a checkout at somebody else's commit, with a byte that differs, is blocked outright.
        report = _candidate_checkout_report()
        report["revision"] = REVIEW_PIN_CANDIDATE_COMMIT
        report["artifact_set"]["verdict"] = "ARTIFACT_SET_MISMATCH"
        report["artifact_set"]["mismatches"] = [{"path": "examples/temperature.yaml",
                                                 "issue": "digest"}]
        try:
            pin_module.checkout_report = lambda root=None: report
            result = verify_candidate_pin()
        finally:
            pin_module.checkout_report = original
        self.assertEqual(result["verdict"], "PIN_BLOCKED")
        self.assertIn("differs from the pinned commit", result["breaches"][0])
        self.assertIn("examples/temperature.yaml", result["reason"])
        self.assertIn("digest", result["reason"])

    def test_verification_refuses_bytes_that_differ_from_the_pin(self):
        tampered = Path(tempfile.mkdtemp(prefix="oaif200-pin-vendor-"))
        try:
            copy_root = tampered / "oaif200-candidate"
            shutil.copytree(VENDORED_ROOT, copy_root)
            target = copy_root / "examples" / "temperature.yaml"
            # XOR one byte: the file keeps its pinned length, so only a digest can catch it.
            _xor_first_byte(target)
            result = vendored_pin_verification(root=copy_root)
            self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
            self.assertIn("examples/temperature.yaml", result["reason"])
            self.assertEqual([entry["path"] for entry in result["artifact_set"]["mismatches"]],
                             ["examples/temperature.yaml"])
            # The pin itself is still consistent: the block comes from the bytes alone.
            self.assertEqual(pin_consistency()["breaches"], [])
            self.assertNotEqual(result["artifact_set"]["artifact_set_aggregate_sha256"],
                                ARTIFACT_SET_AGGREGATE)
        finally:
            shutil.rmtree(tampered, ignore_errors=True)

    def test_verification_refuses_a_missing_or_absent_vendor_subset(self):
        absent = Path(tempfile.mkdtemp(prefix="oaif200-pin-subset-")) / "no-such-subset"
        try:
            result = vendored_pin_verification(subset_root=absent)
            self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
            self.assertIn(VENDOR_RELATIVE_ROOT, result["reason"])
            self.assertIn("is not committed at", result["reason"])
            self.assertIsNone(result["vendor_subset_file_count"])
        finally:
            shutil.rmtree(absent, ignore_errors=True)

    def test_verification_refuses_tampered_committed_bytes(self):
        workspace = Path(tempfile.mkdtemp(prefix="oaif200-pin-bytes-"))
        try:
            root = workspace / "vectors" / "oaif200-candidate"
            subset = workspace / VENDOR_RELATIVE_ROOT
            root.parent.mkdir(parents=True)
            subset.parent.mkdir(parents=True)
            shutil.copytree(VENDORED_ROOT, root)
            shutil.copytree(VENDOR_SUBSET_ROOT, subset)
            self.assertEqual(vendored_pin_verification(root=root, subset_root=subset)["verdict"],
                             "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
            for name, tree, relative, mutate, token in TAMPER_CASES:
                with self.subTest(case=name):
                    target = (root if tree == "root" else subset) / relative
                    before = target.read_bytes()
                    try:
                        mutate(target)
                        result = vendored_pin_verification(root=root, subset_root=subset)
                        self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
                        self.assertIn(token, result["reason"])
                    finally:
                        target.write_bytes(before)
                    self.assertEqual(vendored_pin_verification(root=root, subset_root=subset)
                                     ["verdict"], "VENDORED_PIN_VERIFIED_NOT_AUTHORIZED")
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_verification_refuses_code_smuggled_into_the_declared_subset(self):
        # ``vendor_excludes`` is not decoration: an implementation file inside the declarative
        # subset is the drift the pin says it refused, and it must be named.
        workspace = Path(tempfile.mkdtemp(prefix="oaif200-pin-smuggle-"))
        try:
            subset = workspace / "oaif-2.0.0"
            shutil.copytree(VENDOR_SUBSET_ROOT, subset)
            (subset / "oaif").mkdir()
            (subset / "oaif" / "contract.py").write_text("def validate():\n    return True\n",
                                                          encoding="utf-8")
            result = vendored_pin_verification(subset_root=subset)
            self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
            self.assertIn("vendor_excludes names", result["reason"])
            self.assertIn("oaif/contract.py", result["reason"])
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_verification_refuses_a_pinned_path_dropped_from_the_subset(self):
        workspace = Path(tempfile.mkdtemp(prefix="oaif200-pin-drop-"))
        try:
            subset = workspace / "oaif-2.0.0"
            shutil.copytree(VENDOR_SUBSET_ROOT, subset)
            (subset / "schemas" / "README.md").unlink()
            _edit_json(subset / "VENDOR-MANIFEST.json",
                       lambda d: _drop_subset_entry(d, "schemas/README.md"))
            result = vendored_pin_verification(subset_root=subset)
            self.assertEqual(result["verdict"], "VENDORED_PIN_BLOCKED")
            self.assertIn("absent from the vendor subset", result["reason"])
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_compare_refuses_a_candidate_that_names_the_review_commit(self):
        mutated = copy.deepcopy(load_candidate_pin())
        mutated["candidate_commit"] = REVIEW_PIN_CANDIDATE_COMMIT
        result = compare_candidate_against_review_pin(mutated, load_review_pin())
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertTrue(any("replacement" in breach for breach in result["breaches"]),
                        result["breaches"])
        # And the same flip is caught by the pin predicate on its own.
        self.assertIn("candidate_commit does not equal", pin_consistency(mutated)["breaches"][0])

    def test_compare_refuses_a_promoted_review_pin(self):
        review = copy.deepcopy(load_review_pin())
        review["status"] = "APPROVED"
        result = compare_candidate_against_review_pin(load_candidate_pin(), review)
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertIn("review pin status is 'APPROVED'", "; ".join(result["breaches"]))
        review = copy.deepcopy(load_review_pin())
        review["normative_admission"] = True
        result = compare_candidate_against_review_pin(load_candidate_pin(), review)
        self.assertEqual(result["status"], "COMPARISON_REFUSED")
        self.assertIn("review pin no longer records normative_admission false", result["breaches"])
        self.assertEqual(result["relationship"], "ONE_SIDE_CARRIES_NORMATIVE_ADMISSION")

    def test_compare_refuses_any_move_toward_approval_in_either_record(self):
        candidates = (
            ("candidate records a reviewer", _set(("reviewer",), "A Person"), "reviewer"),
            ("candidate records a review date", _set(("review_date",), "2026-12-20"),
             "review date"),
            ("candidate promotes formal approval", _set(("formal_approval",), "RECORDED"),
             "formal_approval"),
            ("candidate grants consumer cutover",
             _set(("authorization", "consumer_cutover"), "AUTHORIZED"), "consumer_cutover"),
            ("candidate claims supersession",
             _set(("relationship_to_review_pin",), {"supersedes_existing_review_pin": True}),
             "supersede"),
            ("candidate retargets ZARC authority", _set(("meaning",), "Development only."),
             "disclaims retargeting"),
            ("candidate duplicates the canonical contract model",
             _set(("authority", "duplicate_canonical_contract_model_in_ZARC"), True),
             "duplicate canonical contract model"),
            ("candidate adopts the review pin status", _set(("status",), REVIEW_PIN_STATUS),
             "candidate pin status"),
        )
        for label, mutate, token in candidates:
            with self.subTest(case=label):
                mutated = copy.deepcopy(load_candidate_pin())
                mutate(mutated)
                result = compare_candidate_against_review_pin(mutated, load_review_pin())
                self.assertEqual(result["status"], "COMPARISON_REFUSED")
                self.assertIn(token, "; ".join(result["breaches"]))
        reviews = (
            ("review pin stops naming the candidate pin",
             lambda r: r.__setitem__("superseded_by", "docs/other.json"), "superseded_by"),
            ("review pin drops the superseding record",
             lambda r: r.__setitem__("superseding_records", []), "superseding_records"),
            ("review pin stops disclaiming authority transfer",
             lambda r: r.__setitem__("//", "Superseded."), "transfers no authority"),
            ("review pin widens its qualification scope",
             lambda r: r["qualification"].__setitem__("scope", "normative conformance"),
             "qualification scope"),
            ("review pin moves to another candidate",
             lambda r: r.__setitem__("candidate_commit", H40), "review pin candidate_commit"),
        )
        for label, mutate, token in reviews:
            with self.subTest(case=label):
                mutated = copy.deepcopy(load_review_pin())
                mutate(mutated)
                result = compare_candidate_against_review_pin(load_candidate_pin(), mutated)
                self.assertEqual(result["status"], "COMPARISON_REFUSED")
                self.assertIn(token, "; ".join(result["breaches"]))

    def test_the_unreproducible_cross_repo_aggregate_stays_quarantined(self):
        pin = load_candidate_pin()
        self.assertNotEqual(RETIRED_UNVERIFIED_AGGREGATE, ARTIFACT_SET_AGGREGATE)
        # The value is not carried by the published record at all, so nothing can depend on it:
        # neither the pin, nor the vendored manifest's reproducible aggregate, nor any verdict.
        self.assertNotIn("7e082745", json.dumps(pin))
        self.assertNotIn(RETIRED_UNVERIFIED_AGGREGATE,
                         json.dumps(vendored_pin_verification()))
        manifest = json.loads((VENDORED_ROOT / "vendor-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["aggregate_sha256"], ARTIFACT_SET_AGGREGATE)
        # And the reproducible value is referenced by nothing outside this surface's own modules.
        roots = [Path(__file__).resolve().parents[1] / "src" / "engineering",
                 Path(__file__).resolve().parent]
        hits = []
        for root in roots:
            for path in sorted(root.rglob("*.py")) + sorted(root.rglob("*.json")):
                if RETIRED_UNVERIFIED_AGGREGATE in path.read_text(encoding="utf-8"):
                    hits.append(str(path))
        self.assertEqual(hits, [str(Path(__file__).resolve())],
                         f"the retired aggregate must be referenced nowhere but this test: {hits}")

    def test_the_candidate_surface_has_no_injected_authority_input(self):
        candidate = Path(__file__).resolve().parents[1] / "src" / "engineering" / "integration" \
            / "oaif_candidate"
        self.assertFalse((candidate / "vectors" / "oaif200-authority").exists(),
                         "a committed directory of upstream authority documents is an authority "
                         "input and is forbidden")
        strays = [str(path.relative_to(candidate))
                  for path in candidate.rglob("release-gates.json") if "vectors" not in path.parts]
        self.assertEqual(strays, [],
                         f"authority JSON duplicated outside the vendored source: {strays}")
        self.assertTrue((VENDORED_ROOT / GATE_SNAPSHOT_PATH).is_file())
        self.assertEqual(len(list(candidate.rglob("release-gates.json"))), 1)


def _candidate_checkout_report():
    """A checkout report with the pinned commit's real digests, used by the mocked tests below."""
    entries = artifact_set_entries()["files"]
    return {
        "status": "CANDIDATE_PRESENT_NOT_AUTHORIZED",
        "root": "C:/OAIF",
        "revision": CANDIDATE_COMMIT,
        "reason": None,
        "artifact_set": {"verdict": "ARTIFACT_SET_MATCHES", "mismatches": [],
                         "files_expected": len(entries), "files_verified": len(entries),
                         "artifact_set_aggregate_sha256": ARTIFACT_SET_AGGREGATE,
                         "files": copy.deepcopy(entries)},
        "gates": {"status": "READ", "format": RELEASE_GATES_FORMAT, "path": GATE_SNAPSHOT_PATH,
                  "reason": None, "release_status": PIN_STATUS, "candidate_version": "2.0.0",
                  "gates": dict(RECORDED_AUTHORIZATION)},
        "vectors": {"verdict": "VECTORS_PRESENT", "vectors_expected": 16, "vectors_verified": 16,
                    "aggregate_sha256": "f" * 64,
                    "files": [{"path": "x", "sha256": "0" * 64, "present": True}]},
    }


class CheckoutMocking200Tests(unittest.TestCase):
    """The live path's own refusals, with the checkout replaced by a controlled report."""

    def test_verification_refuses_a_non_candidate_checkout(self):
        original = pin_module.checkout_report
        try:
            pin_module.checkout_report = lambda root=None: {
                "status": "NOT_CANDIDATE_LAYOUT", "root": "C:/OAIF", "revision": "UNAVAILABLE",
                "reason": "no governance/release-gates.json", "artifact_set": {}, "gates": {},
                "vectors": {}}
            result = verify_candidate_pin()
        finally:
            pin_module.checkout_report = original
        self.assertEqual(result["verdict"], "PIN_BLOCKED")
        self.assertEqual(result["checkout"]["status"], "NOT_CANDIDATE_LAYOUT")
        self.assertIn("no governance/release-gates.json", result["reason"])

    def test_verification_refuses_a_pin_that_drops_an_unfavourable_gate(self):
        report = _candidate_checkout_report()
        del report["gates"]["gates"]["independent_review"]
        original = pin_module.checkout_report
        try:
            pin_module.checkout_report = lambda root=None: report
            result = verify_candidate_pin()
        finally:
            pin_module.checkout_report = original
        self.assertEqual(result["verdict"], "PIN_BLOCKED")
        self.assertIn("gate independent_review reads None", result["reason"])
        self.assertIn("checkout gates are not the authorization block the pin records",
                      result["breaches"])

    def test_verification_refuses_a_checkout_at_the_wrong_revision(self):
        # Measured, not assumed: the candidate checkout that exists in this workspace is at another
        # revision, so the live cross-check must refuse it. Where no checkout exists at all the same
        # assertion holds through the blocked branch, which is why it is unconditional.
        result = verify_candidate_pin()
        self.assertNotEqual(result["verdict"], "PIN_CANDIDATE_VERIFIED_NOT_AUTHORIZED")
        if result["checkout"]["status"] == "CANDIDATE_PRESENT_NOT_AUTHORIZED":
            self.assertNotEqual(result["checkout"]["revision"], CANDIDATE_COMMIT)
            self.assertIn("differs from the pinned commit", "; ".join(result["breaches"]))
        else:
            self.assertEqual(result["verdict"], "PIN_BLOCKED")


class CandidateIdentitySingleSourceTests(unittest.TestCase):
    """CI must read the pinned revision from the authority record, not restate it.

    `verify-repository-inventory.yml` carried `OAIF_FROZEN_CANDIDATE=932cdee7…` twice, above a
    comment asserting "there is no OAIF pin file to detach against, so the candidate identity is
    stated here". That premise died when this record landed: a workflow-side literal is a second
    pin of the same revision, and a second pin with no checker is the drift this repository keeps
    having to repair -- `tests/test_studio_pin_shared_gate.py` exists for exactly the same reason on
    the Studio side ("no workflow reimplements the lag arithmetic"). Measured before the change: the
    literal appeared at `verify-repository-inventory.yml:89` and `:125`, in a file whose digest is
    pinned by `docs/governance/automation-surface-pin-register.json`, so nothing compared it to
    `upstream.revision` here.
    """

    WORKFLOW = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                "verify-repository-inventory.yml")
    ASSIGNMENT = re.compile(r"OAIF_FROZEN_CANDIDATE=[0-9a-f]{40}")
    SHAPE_GUARD = 'if [[ ! "$OAIF_FROZEN_CANDIDATE" =~ ^[0-9a-f]{40}$ ]]'

    def workflow_text(self) -> str:
        self.assertTrue(self.WORKFLOW.is_file(), f"{self.WORKFLOW} moved")
        return self.WORKFLOW.read_text(encoding="utf-8")

    def test_the_identity_is_read_from_the_authority_record(self):
        text = self.workflow_text()
        self.assertIn("oaif-2-0-0-candidate-pin.json", text,
                      "the inventory workflow no longer names the pin record it reads")
        self.assertIn('["upstream"]["revision"]', text,
                      "the workflow reads the candidate identity from somewhere other than "
                      "upstream.revision")
        self.assertEqual(self.ASSIGNMENT.findall(text), [],
                         "a 40-hex candidate identity is hardcoded in the inventory workflow, "
                         "which makes it a second pin with no checker")

    def test_both_legs_refuse_an_identity_the_record_did_not_yield(self):
        # An empty read under `set -u` is a red step, but a red step whose message is
        # `git cat-file -e ^{commit}` describes a missing commit rather than a missing pin. Both
        # consumers of the value guard its shape at the point of use.
        text = self.workflow_text()
        self.assertEqual(text.count(self.SHAPE_GUARD), 2,
                         "a leg consumes OAIF_FROZEN_CANDIDATE without refusing a non-40-hex read")
        self.assertEqual(text.count('printf \'OAIF_FROZEN_CANDIDATE=%s\\n\' "$OAIF_FROZEN_CANDIDATE" '
                                    '>> "$GITHUB_ENV"'), 1,
                         "the identity is exported more than once, so the two legs can disagree")
        self.assertIn('OAIF_FROZEN_CANDIDATE="${OAIF_FROZEN_CANDIDATE:-}"', text,
                      "the second leg reads an unset variable instead of the exported identity")

    def test_the_record_the_workflow_reads_still_names_the_pinned_revision(self):
        # The value half of the claim: the key path the workflow follows resolves, and to the
        # revision every other site binds to.
        record = json.loads((Path(__file__).resolve().parents[1] / "docs" / "governance" /
                            "oaif-2-0-0-candidate-pin.json").read_text(encoding="utf-8"))
        revision = record["upstream"]["revision"]
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        self.assertEqual(revision, CANDIDATE_COMMIT)

    def test_the_literal_this_change_removed_would_still_be_caught(self):
        # Known-answer control for the refusal above: without it, a pattern that stopped matching
        # anything would read as a pass on an empty result.
        self.assertEqual(self.ASSIGNMENT.findall(
            "run: |\n  OAIF_FROZEN_CANDIDATE=932cdee7d47ff94adbf844ca27daca90bb932a30\n"),
            ["OAIF_FROZEN_CANDIDATE=932cdee7d47ff94adbf844ca27daca90bb932a30"])
        self.assertIn(self.SHAPE_GUARD,
                      '          ' + self.SHAPE_GUARD + '; then\n            exit 1\n          fi')
        self.assertNotIn(self.SHAPE_GUARD, "run: |\n  git cat-file -e \"$X^{commit}\"\n")


if __name__ == "__main__":
    unittest.main()
