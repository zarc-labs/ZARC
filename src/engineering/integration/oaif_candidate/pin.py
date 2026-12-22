# SPDX-License-Identifier: Apache-2.0
"""The candidate pin record for the quarantined OAIF 2.0.0 consumer path.

Two pins exist in this repository and they are deliberately not interchangeable.
``docs/oaif-review-pin.json`` is the existing authorized REVIEW_ONLY pin against
OAIF 0.1.0-candidate.1 and it stays in force, read-only; ``docs/oaif-2.0.0-candidate-pin.json``
is the new additive candidate pin. Nothing in this module may be read as supersession,
approval, review or qualification, and it records no reviewer, approver or review date
because none exists.

Every predicate below validates the record that was actually published. The document has
carried ``oaif.consumer-review-pin/2`` and ``FROZEN_REVIEW_CANDIDATE`` at every revision since
``594e1f57``, and it has never carried a ``measured_gates``, ``claims``,
``relationship_to_review_pin``, ``candidate_freeze_status`` or ``artifact_set_*`` field; the
dispositions it does carry live in ``status``, ``milestone``, ``formal_approval``, ``reviewer``,
``review_date``, ``authorization`` and ``authorization_completeness``. An earlier version of this
module checked the invented names instead of those, which is how a validator of fiction ended up
reporting six baseline breaches against an unmodified committed pin while never once passing.

Verification runs against committed data. :func:`vendored_pin_verification` reads three
committed sources and no checkout:

* ``src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/`` - the pinned
  44-file artifact set, its ``governance/release-gates.json`` and its own vendor manifest;
* ``docs/upstream/oaif-2.0.0/`` - the declarative subset the pin's ``vendor_root`` names,
  including ``governance/baseline-2.0.0.json`` (the upstream integrity record the pin's
  ``manifest_*`` fields claim to identify) and ``bindings/catalog.json`` (the document the pin's
  ``upstream_counts`` are taken from);
* the two pin records themselves.

That makes the strongest form of check available here the ordinary one: the sha256, git blob and
byte count the pin records for each named upstream file are recomputed from these committed bytes
and compared, so a digest that does not describe them is refused by name, and a clean clone with
no OAIF anywhere on the machine reaches the same verdict. Claims that cannot be reproduced from
committed bytes - the ``candidate_tree`` hash, the upstream ``LICENSE`` blob behind
``license.spdx``, the staleness counts, the CI run at the candidate revision - are listed in
``unverified`` with the reason each is unverifiable here, never scored as passing.
:func:`verify_candidate_pin` remains for the optional live-checkout cross-check and reports a
blocked verdict with the measured reason when no candidate checkout is reachable.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from engineering.integration.oaif_candidate.checkout import (
    ARTIFACT_SET_COUNT,
    CANDIDATE_COMMIT,
    CANDIDATE_PIN_FILENAME,
    CANDIDATE_VERSION,
    VENDORED_ROOT,
    artifact_set_entries,
    checkout_report,
    read_release_gates,
    repository_root,
    vendor_manifest,
    verify_artifact_set,
)
from engineering.integration.oaif_candidate.representation import (
    git_blob_sha1_file,
    sha256_file,
)

CANDIDATE_PIN_PATH = repository_root() / "docs" / CANDIDATE_PIN_FILENAME
REVIEW_PIN_PATH = repository_root() / "docs" / "oaif-review-pin.json"

# What the committed records actually say. Neither pair is a preference of this module:
# `oaif.consumer-review-pin/2` / `FROZEN_REVIEW_CANDIDATE` are what
# docs/oaif-2.0.0-candidate-pin.json carries at every revision it has had, and `/1` / REVIEW_ONLY
# are what docs/oaif-review-pin.json carries. The values this module used to name
# (`oaif.consumer-candidate-pin/1`, `CANDIDATE_NOT_AUTHORIZED_FOR_CONSUMER_CUTOVER`) appeared in
# no document, record or test anywhere in the estate, which made `load_candidate_pin` refuse the
# repository's own committed pin in all 17 tests of this path.
PIN_SCHEMA = "oaif.consumer-review-pin/2"
PIN_STATUS = "FROZEN_REVIEW_CANDIDATE"
REVIEW_PIN_SCHEMA = "oaif.consumer-review-pin/1"
REVIEW_PIN_STATUS = "REVIEW_ONLY"
REVIEW_PIN_CANDIDATE_COMMIT = "9040bd3f0000dbefe908f42ac562205a54b2f9c0"
REVIEW_PIN_CANDIDATE_VERSION = "0.1.0-candidate.1"

# The disposition fields the record exists to freeze, at the values the published document
# carries. Each is an assertion that the record has not moved toward approval.
PIN_MILESTONE = "A"
PIN_FORMAL_APPROVAL = "NOT_RECORDED"
CANDIDATE_REPOSITORY = "https://github.com/zarc-labs/OAIF"
INTERFACE_AUTHORITY = "zarc-labs/OAIF at candidate_commit"
LICENSE_SPDX = "Apache-2.0"
LICENSE_SOURCE = "OAIF LICENSE at candidate_commit"
RELEASE_GATES_FORMAT = "oaif.release-gates/2"
CI_OBSERVED_ON = "2026-12-19"
TITLE_NON_AUTHORIZATION = "not authorized for production use"
MEANING_CLAUSES = ("ZARC contract authority is unchanged",
                   "no production pin, tag or artifact is retargeted")

# The 44-file artifact set, measured from the committed vendored bytes: sha256 over, for each
# pinned path in sorted order, the forward-slash path bytes, one NUL, then the exact file bytes.
# Reproduced byte-for-byte by ``verify_artifact_set(VENDORED_ROOT)`` as this tree stands, which is
# why it stays a module-level constant rather than a value read back out of the pin: a digest over
# committed bytes is the strongest available check here, so it is asserted, not paraphrased.
ARTIFACT_SET_AGGREGATE = (
    "7ce9c92a800641dbd796aea259b66265ccbf78e0a8c45ec97d826074d7e0a595")
ARTIFACT_SET_AGGREGATE_CONSTRUCTION = (
    "sha256 over, for each of the 44 paths in sorted order, the forward-slash path bytes, "
    "one NUL, then the exact file bytes")

# The thirteen gates upstream declares, verbatim out of the pinned revision's
# ``governance/release-gates.json``. REQUIRED_GATE_DISPOSITIONS is the refusal subset that must
# never read as a grant; RECORDED_AUTHORIZATION is the whole set, so a silently dropped "NOT_RUN"
# cannot narrow what the pin commits to. Both are re-checked against the vendored bytes, so
# relaxing either one in source turns this module red without anyone having to touch the record.
REQUIRED_GATE_DISPOSITIONS = {
    "normative_admission": "NOT_APPROVED",
    "consumer_cutover": "NOT_AUTHORIZED",
    "release_authorization": "NOT_GRANTED",
    "independent_review": "NOT_RUN",
    "rights_clearance": "NOT_RECORDED",
    "production_qualification": "NOT_RUN",
}
RECORDED_AUTHORIZATION = {
    "owner_design_direction": "RECORDED",
    "normative_admission": "NOT_APPROVED",
    "rights_clearance": "NOT_RECORDED",
    "independent_review": "NOT_RUN",
    "independent_implementations": "NOT_RUN",
    "external_binding_qualification": "NOT_RUN",
    "hardware_and_runtime_qualification": "NOT_RUN",
    "production_qualification": "NOT_RUN",
    "release_authorization": "NOT_GRANTED",
    "consumer_cutover": "NOT_AUTHORIZED",
    "binding_reference_slice_campaign": "LOCAL_PASS",
    "global_binding_completion": "BLOCKED",
    "design_baseline_freeze": "OWNER_DIRECTED_CANDIDATE_FREEZE",
}
# The gate states that read as progress rather than as a refusal, and which a reader consulting
# only this pin could therefore mistake for ZARC readiness. ``design_baseline_freeze``
# (OWNER_DIRECTED_CANDIDATE_FREEZE) is deliberately not listed: it records an upstream directive
# about a baseline rather than a completed verification activity, and the published record's own
# account of what needs disclaiming names exactly these two. The list is written down rather than
# derived so a future edit cannot quietly add a friendly one; the values are still cross-checked
# against RECORDED_AUTHORIZATION below.
POSITIVE_UPSTREAM_GATE_STATES = {
    "owner_design_direction": "RECORDED",
    "binding_reference_slice_campaign": "LOCAL_PASS",
}
# What the record's disclaimer text must keep stating: none of the carried positive states is an
# admission, an approval, a qualification or a cutover.
REFUSALS_RESTATED_IN_DISCLAIMER = (
    ("normative_admission", "NOT_APPROVED"),
    ("release_authorization", "NOT_GRANTED"),
    ("consumer_cutover", "NOT_AUTHORIZED"),
    ("formal_approval", "NOT_RECORDED"),
)
# Gate names, plus the two boolean spellings an earlier reader of this path assumed the record
# used. None of them belongs at the top level of a ``oaif.consumer-review-pin/2`` document: the
# record states its refusals inside ``authorization``, so one of these names appearing outside it
# with a value that is not itself a refusal is a grant claim.
TOP_LEVEL_GRANT_KEYS = tuple(sorted(set(RECORDED_AUTHORIZATION) | {
    "normative_admission", "consumer_cutover_authorized", "product_acceptance",
    "candidate_freeze_status", "artifact_set_aggregate_sha256"}))
REFUSAL_VALUES = (False, None, "NOT_APPROVED", "NOT_AUTHORIZED", "NOT_GRANTED", "NOT_RUN",
                  "NOT RUN", "NOT_RECORDED")

# The declarative upstream subset the record says it vendored, and the two upstream trees it says
# it refused to vendor. ``vendor_prefixes`` must cover every path in the committed subset and
# ``vendor_excludes`` must match none of them, so both lists are cross-checked against the bytes
# rather than merely restated.
VENDOR_RELATIVE_ROOT = "docs/upstream/oaif-2.0.0"
VENDOR_SUBSET_ROOT = repository_root() / "docs" / "upstream" / "oaif-2.0.0"
VENDOR_SUBSET_MANIFEST = "VENDOR-MANIFEST.json"
VENDORED_MANIFEST = "vendor-manifest.json"
VENDOR_PREFIXES = ["schemas/", "specification/", "examples/", "bindings/", "governance/"]
VENDOR_EXCLUDES = ["oaif/", "tests/"]
GATE_SNAPSHOT_PATH = "governance/release-gates.json"
MANIFEST_PATH = "governance/baseline-2.0.0.json"
CATALOG_PATH = "bindings/catalog.json"
VENDOR_SUBSET_FILE_COUNT = 71
# The vendored artifact set carries its own manifest, and its ``authority_inputs`` entry records
# the path, sha256, git blob and byte count of the file the pin's ``authorization`` block is read
# from. That makes it the strongest cross-check available on the gate snapshot: the pin, the
# manifest and the committed bytes must all three agree on one identity.
VENDOR_MANIFEST_SCHEMA = "zarc.oaif200-candidate-vendor/1"
VENDOR_ORIGIN_REPOSITORY = "zarc-labs/OAIF"
RIGHTS_CLEARANCE_REFUSAL = "NOT_RECORDED"

# Every identity the record carries for a named upstream document, with what it must be shaped
# like. ``None`` lengths mean a byte count rather than a digest. The description is carried with
# the shape so a breach says what kind of value went wrong instead of guessing from the field name.
RECORDED_IDENTITY_SHAPES = {
    "gate_snapshot_sha256": ((64,), "64-hex sha256 digest of the gate snapshot"),
    "gate_snapshot_git_blob": ((40,), "40-hex git blob id of the gate snapshot"),
    "gate_snapshot_size": (None, "positive byte count for the gate snapshot"),
    "manifest_sha256": ((64,), "64-hex sha256 digest of the upstream integrity record"),
    "manifest_git_blob": ((40,), "40-hex git blob id of the upstream integrity record"),
    "manifest_size": (None, "positive byte count for the upstream integrity record"),
    "upstream_declared_source_revision": ((40,), "40-hex upstream commit id"),
}

# The candidate's own integrity record (``governance/baseline-2.0.0.json``) is the committed
# authority behind the pin's counts and source-revision CI fields, and the binding catalog is the
# document ``upstream_counts`` enumerates. These are the field names and state values they use.
CATALOG_STATE_EXECUTABLE = "EXECUTABLE_SLICE"
CATALOG_STATE_PLANNED = "PLANNED_NOT_TESTED"
CATALOG_QUALIFIED_MARKER = "QUALIF"
UPSTREAM_COUNT_KEYS = frozenset(
    ("catalog_entries", "executable_slices", "model_slices", "native_slices", "wire_slices",
     "planned_not_tested", "fully_qualified"))
APPROVAL_MARKERS = ("APPROVED", "AUTHORIZED", "ADMITTED", "QUALIFIED", "CERTIFIED", "ACCEPTED",
                    "SUPERSEDE", "SUPERSEDED", "RATIFIED", "SANCTIONED")
_DATE_ONLY = re.compile(r"\d{4}-\d{2}-\d{2}")
_DATETIME_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

# Claims the record makes that no committed byte reproduces. They are reported as such rather
# than asserted or silently skipped: a candidate checkout on a developer machine is a mutable thing
# that is routinely at another revision (the sibling checked out in this workspace was measured at
# a commit that is not the pinned one, and its history is not the upstream one either), and CI has
# no OAIF at all, so anything derived from it is not a verdict.
UNVERIFIED_CLAIMS = {
    "candidate_tree": ("a git tree hash can only be recomputed from the complete upstream tree; "
                       "ZARC commits the declarative subset only, so the pin and the vendor "
                       "manifest are checked for agreeing on the value, never for the value "
                       "being upstream's"),
    "license.spdx": ("no LICENSE blob is vendored at candidate_commit, so the recorded Apache-2.0 "
                     "grant cannot be re-derived from committed bytes; what is checked is that "
                     "the record still refuses to read it as a rights clearance"),
    "upstream_declared_source_revision": ("whether the source revision 0ba23e3cd3eb exists "
                                          "in upstream needs the upstream repository; what is "
                                          "checked is that the candidate's own integrity record "
                                          "declares the same value"),
    "staleness": ("commit distances and the upstream branch heads are dated observations made "
                  "against GitHub; no committed byte reproduces them, so only their internal "
                  "agreement is asserted"),
    "upstream_ci_evidence.at_candidate_commit": ("run 50425732087 and its 87 tests are an "
                                                 "upstream CI observation; the committed "
                                                 "integrity record speaks for source_revision, "
                                                 "not candidate_commit"),
}


def load_candidate_pin(path=None) -> dict:
    """Read the candidate pin, refusing a silently-empty read."""
    path = Path(path or CANDIDATE_PIN_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"candidate pin absent at {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != PIN_SCHEMA:
        raise ValueError(f"candidate pin at {path} is not a {PIN_SCHEMA} record")
    return payload


def _is_hex(value, lengths=(40, 64)) -> bool:
    return (isinstance(value, str) and len(value) in lengths
            and all(character in "0123456789abcdef" for character in value))


def _is_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _field(pin, path):
    """Read a possibly-nested field without inventing a default for an absent one."""
    node = pin
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def pin_consistency(pin=None) -> dict:
    """Check the record's own assertions and dispositions, without touching a checkout.

    Two families live here. The first is the disposition set the record exists to freeze: status,
    milestone, formal_approval, an absent reviewer and review date, the thirteen authorization
    gates and the completeness counters around them, and the wording in ``title``, ``meaning``,
    ``license``, ``meaning`` and ``staleness`` that refuses to let any of it be read as acceptance.
    The second is cross-checkability the record offers and nobody was taking: its
    ``authorization_completeness.source`` restates the gate-snapshot identity, its ``staleness``
    block narrates numbers it also carries as fields, its ``upstream_counts`` must add up, and its
    ``upstream_ci_evidence`` distinguishes two different runs.

    Each predicate answers with a breach naming one field, and every expected value is anchored to
    a module constant rather than to a second reading of the record, so no two checks fire for one
    flip and none can satisfy the other.
    """
    pin = pin if pin is not None else load_candidate_pin()
    breaches = []
    add = breaches.append
    # A bad value can break several cross-references at once; the record has one defect, so it
    # gets one named breach. A cross-reference is only reported when the anchor it depends on has
    # not already been reported as bad, which keeps "flip one field, get one breach" true for every
    # field this predicate reads without dropping any of the cross-references.
    reported = set()

    def report(field, message):
        if field in reported:
            return
        reported.add(field)
        add(message)

    if pin.get("schema") != PIN_SCHEMA:
        add(f"schema is {pin.get('schema')!r}, expected {PIN_SCHEMA!r}")
    if pin.get("status") != PIN_STATUS:
        add(f"status is {pin.get('status')!r}, expected {PIN_STATUS!r}")
    if pin.get("candidate_commit") != CANDIDATE_COMMIT:
        add("candidate_commit does not equal the frozen review revision")
    if pin.get("candidate_version") != CANDIDATE_VERSION:
        add("candidate_version is not 2.0.0")
    if pin.get("candidate_repository") != CANDIDATE_REPOSITORY:
        add(f"candidate_repository is {pin.get('candidate_repository')!r}, expected "
            f"{CANDIDATE_REPOSITORY!r}")
    if pin.get("milestone") != PIN_MILESTONE:
        add(f"milestone is {pin.get('milestone')!r}, expected {PIN_MILESTONE!r}")
    if pin.get("formal_approval") != PIN_FORMAL_APPROVAL:
        add(f"formal_approval is {pin.get('formal_approval')!r}, expected "
            f"{PIN_FORMAL_APPROVAL!r}")
    if pin.get("reviewer") is not None:
        add(f"reviewer is recorded as {pin.get('reviewer')!r}; no reviewer exists for this pin")
    if pin.get("review_date") is not None:
        add(f"review_date is recorded as {pin.get('review_date')!r}; no review date exists for "
            f"this pin")
    if "candidate_tree" not in pin or not _is_hex(pin["candidate_tree"]):
        add(f"candidate_tree is {pin.get('candidate_tree')!r}, which is not a git object id")

    # The record's own prose is part of its disposition: these clauses are what stop a reader
    # taking the frozen candidate for an authorized one.
    if TITLE_NON_AUTHORIZATION not in (pin.get("title") or ""):
        add("title no longer states that the candidate is not authorized for production use")
    meaning = pin.get("meaning") or ""
    if not all(clause in meaning for clause in MEANING_CLAUSES):
        add("meaning no longer states that ZARC contract authority is unchanged and that no "
            "production pin, tag or artifact is retargeted")

    license_block = pin.get("license")
    if not isinstance(license_block, dict):
        add("license block is absent, so the recorded grant cannot be named")
    else:
        if license_block.get("spdx") != LICENSE_SPDX:
            add(f"license.spdx is {license_block.get('spdx')!r}, expected {LICENSE_SPDX!r}")
        if license_block.get("source") != LICENSE_SOURCE:
            add(f"license.source is {license_block.get('source')!r}, expected "
                f"{LICENSE_SOURCE!r}")
        note = license_block.get("note") or ""
        if "MIT" not in note or "does not extend" not in note:
            add("license.note no longer refuses to extend the 0.1.0-candidate.1 MIT grant to this "
                "revision")

    authorization = pin.get("authorization")
    if not isinstance(authorization, dict):
        add("authorization block is absent, so no upstream gate disposition is recorded")
    else:
        if set(authorization) != set(RECORDED_AUTHORIZATION):
            add(f"authorization gate names differ from upstream's declared set: extra "
                f"{sorted(set(authorization) - set(RECORDED_AUTHORIZATION))}, missing "
                f"{sorted(set(RECORDED_AUTHORIZATION) - set(authorization))}")
        for gate, expected in sorted(RECORDED_AUTHORIZATION.items()):
            if gate in authorization and authorization[gate] != expected:
                add(f"authorization gate {gate} reads {authorization[gate]!r}, frozen expectation "
                    f"is {expected!r}")
    for gate, value in sorted(REQUIRED_GATE_DISPOSITIONS.items()):
        if RECORDED_AUTHORIZATION.get(gate) != value:
            add(f"the frozen authorization set no longer refuses {gate} as {value!r}")
    for gate, value in sorted(POSITIVE_UPSTREAM_GATE_STATES.items()):
        if RECORDED_AUTHORIZATION.get(gate) != value:
            add(f"the frozen positive-gate list disagrees with the frozen authorization set on "
                f"{gate}: {value!r} vs {RECORDED_AUTHORIZATION.get(gate)!r}")

    # The record carries refusals inside ``authorization`` and nowhere else. A top-level grant
    # claim - the shape an earlier reader of this path assumed the record had - is refused here
    # rather than ignored, so a document that grows one is blocked instead of passing.
    for key in TOP_LEVEL_GRANT_KEYS:
        if key in pin and pin.get(key) not in REFUSAL_VALUES:
            add(f"{key} appears as a top-level claim with value {pin.get(key)!r}; this record "
                f"states refusals inside authorization only, and no gate grants it")

    # The recorded identities are checked for shape first. A malformed digest is reported once, as
    # a malformed digest; the cross-references below only run against identities that are at least
    # well-formed, so one bad value produces one named breach rather than a cascade that hides it.
    shape_bad = set()
    for key, (lengths, _) in RECORDED_IDENTITY_SHAPES.items():
        value = pin.get(key)
        if lengths is None:
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                shape_bad.add(key)
        elif not _is_hex(value, lengths):
            shape_bad.add(key)
    if shape_bad:
        names = ", ".join(sorted(shape_bad))
        kinds = ", ".join(RECORDED_IDENTITY_SHAPES[key][1] for key in sorted(shape_bad))
        add(f"{names} {'is' if len(shape_bad) == 1 else 'are'} not a valid {kinds}")
        reported.update(shape_bad)

    completeness = pin.get("authorization_completeness")
    if not isinstance(completeness, dict):
        add("authorization_completeness block is absent, so the record no longer accounts for "
            "which gates it carried")
    else:
        expected_gate_count = len(RECORDED_AUTHORIZATION)
        carried = completeness.get("carried_gate_count")
        declared = completeness.get("declared_gate_count")
        if carried != expected_gate_count:
            add(f"authorization_completeness.carried_gate_count is {carried!r}, the record "
                f"carries {expected_gate_count} gates")
        if declared != expected_gate_count:
            add(f"authorization_completeness.declared_gate_count is {declared!r}, upstream "
                f"declares {expected_gate_count} gates")
        if completeness.get("omitted_gate_count") != 0:
            add(f"authorization_completeness.omitted_gate_count is "
                f"{completeness.get('omitted_gate_count')!r}, expected 0")
        if completeness.get("key_names_are_upstream") is not True:
            add("authorization_completeness.key_names_are_upstream no longer asserts that the "
                "gate names are upstream's")
        if completeness.get("values_are_verbatim") is not True:
            add("authorization_completeness.values_are_verbatim no longer asserts that the gate "
                "values are upstream's")
        positive_note = completeness.get("positive_states_are_not_zarc_readiness") or ""
        unnamed = sorted(gate for gate in POSITIVE_UPSTREAM_GATE_STATES
                         if gate not in positive_note)
        dropped = sorted(f"{gate} {value}" for gate, value in REFUSALS_RESTATED_IN_DISCLAIMER
                         if f"{gate} {value}" not in positive_note
                         and f"{gate} stays {value}" not in positive_note)
        if unnamed or dropped:
            add("authorization_completeness no longer disclaims the positive upstream states it "
                f"carries: unnamed {unnamed}, refusals no longer restated {dropped}")
        if completeness.get("read_from") != f"{VENDOR_RELATIVE_ROOT}/{GATE_SNAPSHOT_PATH}":
            add(f"authorization_completeness.read_from is {completeness.get('read_from')!r}, "
                f"expected {VENDOR_RELATIVE_ROOT}/{GATE_SNAPSHOT_PATH}")
        if CANDIDATE_COMMIT not in (completeness.get("read_via") or ""):
            add("authorization_completeness.read_via no longer names the full 40-hex candidate "
                "revision it was read at")
        source = completeness.get("source")
        if not isinstance(source, dict):
            add("authorization_completeness.source is absent, so the gate-snapshot identity is "
                "recorded only once and cannot cross-check itself")
        else:
            if source.get("path") != pin.get("gate_snapshot_path"):
                add(f"authorization_completeness.source.path is {source.get('path')!r}, the "
                    f"record's own gate_snapshot_path is {pin.get('gate_snapshot_path')!r}")
            for key, expected in (("sha256", pin.get("gate_snapshot_sha256")),
                                  ("git_blob", pin.get("gate_snapshot_git_blob")),
                                  ("size", pin.get("gate_snapshot_size")),
                                  ("candidate_commit", CANDIDATE_COMMIT)):
                anchor = key if key == "candidate_commit" else f"gate_snapshot_{key}"
                if anchor in reported:
                    continue
                if source.get(key) != expected:
                    report(anchor, f"authorization_completeness.source.{key} is "
                                   f"{source.get(key)!r}, which is not the gate-snapshot {key} "
                                   f"the record carries ({expected!r})")

    if pin.get("manifest_path") != MANIFEST_PATH:
        add(f"manifest_path is {pin.get('manifest_path')!r}, expected {MANIFEST_PATH!r}")
    if pin.get("vendor_root") != VENDOR_RELATIVE_ROOT:
        add(f"vendor_root is {pin.get('vendor_root')!r}, expected {VENDOR_RELATIVE_ROOT!r}")
    if pin.get("vendor_prefixes") != VENDOR_PREFIXES:
        add(f"vendor_prefixes is {pin.get('vendor_prefixes')!r}, expected {VENDOR_PREFIXES!r}")
    if pin.get("vendor_excludes") != VENDOR_EXCLUDES:
        add(f"vendor_excludes is {pin.get('vendor_excludes')!r}, expected {VENDOR_EXCLUDES!r}")

    counts = pin.get("upstream_counts")
    if not isinstance(counts, dict):
        add("upstream_counts block is absent, so the catalog figures have nothing to be compared "
            "against")
    else:
        if set(counts) != set(UPSTREAM_COUNT_KEYS):
            add(f"upstream_counts names {sorted(counts)}, expected "
                f"{sorted(UPSTREAM_COUNT_KEYS)}")
        else:
            reported.update(f"upstream_counts.{key}" for key in UPSTREAM_COUNT_KEYS)
            malformed = sorted(key for key in UPSTREAM_COUNT_KEYS
                               if not _is_count(counts.get(key)))
            if malformed:
                add(f"upstream_counts.{', '.join(malformed)} "
                    f"{'is' if len(malformed) == 1 else 'are'} not a non-negative count")
            else:
                unclosed = []
                if (counts["model_slices"] + counts["native_slices"] + counts["wire_slices"]
                        != counts["executable_slices"]):
                    unclosed.append("model+native+wire slices do not sum to executable_slices")
                if (counts["executable_slices"] + counts["planned_not_tested"]
                        != counts["catalog_entries"]):
                    unclosed.append("executable_slices+planned_not_tested do not sum to "
                                    "catalog_entries")
                if unclosed:
                    add("upstream_counts are not arithmetically closed: " + "; ".join(unclosed))

    measured_utc = _field(pin, ("staleness", "measured_utc"))
    ci = pin.get("upstream_ci_evidence")
    if not isinstance(ci, dict):
        add("upstream_ci_evidence block is absent, so the two runs it distinguishes cannot be "
            "told apart")
    else:
        at_commit = ci.get("at_candidate_commit") or {}
        at_source = ci.get("at_source_revision") or {}
        if at_commit.get("run_id") == at_source.get("run_id"):
            add("upstream_ci_evidence reports the same run id at candidate_commit and at "
                "source_revision")
        if at_commit.get("observed") != CI_OBSERVED_ON:
            add(f"upstream_ci_evidence.at_candidate_commit.observed is "
                f"{at_commit.get('observed')!r}, expected {CI_OBSERVED_ON!r}")
        commit_scope = at_commit.get("scope") or ""
        if "not ZARC acceptance" not in commit_scope or CANDIDATE_COMMIT[:8] not in commit_scope:
            add("upstream_ci_evidence.at_candidate_commit.scope no longer names the revision it "
                "was read at while refusing to read upstream's green run as ZARC acceptance")
        if "NOT at candidate_commit" not in (at_source.get("scope") or ""):
            add("upstream_ci_evidence.at_source_revision.scope no longer states that upstream "
                "recorded it at source_revision rather than at candidate_commit")

    staleness = pin.get("staleness")
    if not isinstance(staleness, dict):
        add("staleness block is absent, so the record no longer dates its own observations")
    else:
        if not (isinstance(measured_utc, str) and _DATETIME_ONLY.match(measured_utc)
                and measured_utc[:10] == CI_OBSERVED_ON):
            add(f"staleness.measured_utc is {measured_utc!r}, which is not a UTC timestamp on "
                f"{CI_OBSERVED_ON}, the day the record says it observed and measured")
        heads_ok = all(_is_hex(staleness.get(key), (40,))
                       for key in ("upstream_main_commit", "upstream_pre_main_commit"))
        if not heads_ok:
            bad_heads = [key for key in ("upstream_main_commit", "upstream_pre_main_commit")
                         if not _is_hex(staleness.get(key), (40,))]
            add(f"staleness.{', '.join(bad_heads)} "
                f"{'is' if len(bad_heads) == 1 else 'are'} not a 40-hex commit id")
        else:
            if staleness.get("upstream_pre_main_equals_main") != (
                    staleness["upstream_pre_main_commit"] == staleness["upstream_main_commit"]):
                add("staleness.upstream_pre_main_equals_main disagrees with the two branch heads "
                    "the record names")
            behind = staleness.get("candidate_commits_behind_upstream_main")
            observation = staleness.get("point_in_time_observation") or ""
            if not (f"{staleness['upstream_main_commit']} ({behind} ahead)" in observation):
                add(f"staleness.point_in_time_observation no longer narrates the upstream main "
                    f"commit and behind-count it records ({staleness['upstream_main_commit']}, "
                    f"{behind})")
        if "gate_snapshot_git_blob" not in reported and (
                staleness.get("gate_snapshot_unchanged_between_candidate_and_upstream_main") != (
                    staleness.get("gate_snapshot_blob_at_upstream_main")
                    == pin.get("gate_snapshot_git_blob"))):
            add("staleness.gate_snapshot_unchanged_between_candidate_and_upstream_main disagrees "
                "with the blob identities the record carries")
        if staleness.get("candidate_is_ancestor_of_upstream_main") and not _is_count(
                staleness.get("candidate_commits_behind_upstream_main")):
            add("staleness claims the candidate is an ancestor of upstream main without a "
                "measured commit distance")
        reading_rule = staleness.get("reading_rule") or ""
        confinement = ("not be quoted as a statement about current upstream" in reading_rule
                       and CANDIDATE_COMMIT in reading_rule)
        if not confinement:
            add("staleness.reading_rule no longer confines the record to the candidate revision "
                "and refuses to be read as a statement about current upstream")
        if CANDIDATE_COMMIT not in (staleness.get("method") or ""):
            add("staleness.method no longer names the full candidate revision it measured")

    authority = pin.get("authority")
    if not isinstance(authority, dict):
        add("authority block is absent, so the record no longer names where interface semantics "
            "live")
    else:
        if authority.get("interface_semantics") != INTERFACE_AUTHORITY:
            add(f"authority.interface_semantics is {authority.get('interface_semantics')!r}, "
                f"expected {INTERFACE_AUTHORITY!r}")
        if authority.get("duplicate_canonical_contract_model_in_ZARC") is not False:
            add("authority.duplicate_canonical_contract_model_in_ZARC must stay recorded false: "
                "ZARC holds no second canonical contract model")

    provenance = pin.get("provenance")
    if (not isinstance(provenance, list) or not provenance
            or not all(isinstance(entry, str) and entry for entry in provenance)):
        add("provenance must be a non-empty list of provenance strings")
    else:
        claiming = [entry for entry in provenance
                    if any(marker in entry.upper() for marker in APPROVAL_MARKERS)]
        if claiming:
            add(f"provenance asserts an authority no gate grants: {claiming}")
        dated = [entry for entry in provenance if not _DATE_ONLY.search(entry)]
        if dated:
            add(f"provenance entries must carry the date they were recorded: {dated}")

    relationship = pin.get("relationship_to_review_pin")
    if isinstance(relationship, dict):
        if relationship.get("supersedes_existing_review_pin") is not False:
            add("the candidate pin must not supersede the review pin")
        if relationship.get("existing_review_pin_status") != REVIEW_PIN_STATUS:
            add("the review pin status must stay recorded as REVIEW_ONLY")

    return {"verdict": "CONSISTENT" if not breaches else "INCONSISTENT",
            "breaches": breaches,
            "dispositions": {
                "status": pin.get("status"),
                "milestone": pin.get("milestone"),
                "formal_approval": pin.get("formal_approval"),
                "reviewer": pin.get("reviewer"),
                "review_date": pin.get("review_date"),
                "normative_admission": _field(pin, ("authorization", "normative_admission")),
                "consumer_cutover": _field(pin, ("authorization", "consumer_cutover")),
                "rights_clearance": _field(pin, ("authorization", "rights_clearance")),
                "review_pin_relationship": ("ABSENT_FROM_RECORD" if relationship is None
                                            else "PRESENT"),
            }}


def _identity(path: Path) -> dict:
    """The three identities the pin records for a file, recomputed from the bytes."""
    data = Path(path).read_bytes()
    return {"sha256": sha256_file(path), "git_blob": git_blob_sha1_file(path), "size": len(data)}


def _compare_identity(label: str, claims: dict, actual: dict) -> list:
    """Name each recorded identity the bytes disagree with, by the field name carrying it.

    ``claims`` maps the record's own field names to their values; the identity kind is taken from
    the field name, so a breach always says which field of which record is wrong rather than
    naming an abstract digest slot.
    """
    breaches = []
    for field, value in claims.items():
        kind = next((candidate for candidate in ("sha256", "git_blob", "size")
                     if field == candidate or field.endswith("_" + candidate)), None)
        if kind is not None and value != actual[kind]:
            breaches.append(f"{label} claims {field} as {value!r}, the committed bytes are "
                            f"{actual[kind]!r}")
    return breaches


def _load_json(path: Path, label: str, add) -> dict:
    """Read one of the committed JSON sources, turning a corrupt byte into a named breach.

    A tampered file must produce a refusal that says which file, not a traceback out of
    :func:`vendored_pin_verification`: the caller cannot report a verdict it never received.
    """
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        add(f"{label} at {path} is unreadable: {exc}")
        return None
    if not isinstance(payload, dict):
        add(f"{label} at {path} is not a JSON object")
        return None
    return payload


def _measured_catalog_counts(catalog: dict) -> dict:
    """Derive the pin's upstream_counts from the vendored binding catalog itself."""
    entries = [entry for entry in (catalog.get("entries") or []) if isinstance(entry, dict)]
    return {
        "catalog_entries": len(entries),
        "executable_slices": sum(1 for e in entries if e.get("state") == CATALOG_STATE_EXECUTABLE),
        "model_slices": sum(1 for e in entries if e.get("exercise_kind") == "MODEL"),
        "native_slices": sum(1 for e in entries if e.get("exercise_kind") == "NATIVE"),
        "wire_slices": sum(1 for e in entries if e.get("exercise_kind") == "WIRE"),
        "planned_not_tested": sum(1 for e in entries if e.get("state") == CATALOG_STATE_PLANNED),
        # Nothing in the catalog declares a completed qualification, so the honest derivation of
        # "fully_qualified" is "how many entries assert one". If upstream ever adds such a state
        # this stops being zero and the pin is refused rather than quietly agreeing.
        "fully_qualified": sum(1 for e in entries
                               if CATALOG_QUALIFIED_MARKER in str(e.get("state") or "").upper()),
    }


def vendored_pin_verification(pin=None, root=None, subset_root=None) -> dict:
    """Verify the candidate pin against the committed vendored bytes.

    This is the verification a clean clone can run: it reads the vendored artifact set, the
    vendored ``governance/release-gates.json`` and the ``docs/upstream/oaif-2.0.0`` subset, and
    never a checkout. Every identity the pin records for a named upstream file is recomputed from
    those bytes, so a pin that paraphrased upstream authority, or that was written against a
    different revision, is refused by name. Claims that need the upstream repository are reported
    in ``unverified`` with the reason, not as passes.
    """
    pin = pin if pin is not None else load_candidate_pin()
    root = Path(root or VENDORED_ROOT)
    subset_root = Path(subset_root or VENDOR_SUBSET_ROOT)
    breaches = list(pin_consistency(pin)["breaches"])
    add = breaches.append

    artifact = verify_artifact_set(root)
    if artifact["verdict"] != "ARTIFACT_SET_MATCHES":
        named = ", ".join(f"{entry['path']} ({entry['issue']})"
                          for entry in artifact["mismatches"][:5])
        add(f"vendored artifact set differs from the pin: {named}")
    if artifact["artifact_set_aggregate_sha256"] != ARTIFACT_SET_AGGREGATE:
        add(f"vendored artifact set aggregate {artifact['artifact_set_aggregate_sha256']!r} "
            f"differs from the pinned {ARTIFACT_SET_AGGREGATE}")
    if artifact["files_expected"] != ARTIFACT_SET_COUNT:
        add(f"the pinned artifact set holds {artifact['files_expected']} paths, expected "
            f"{ARTIFACT_SET_COUNT}")

    try:
        manifest = vendor_manifest(root / VENDORED_MANIFEST)
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        manifest = None
        add(f"vendored candidate manifest is unusable: {exc}")
    if manifest is not None:
        if manifest.get("aggregate_sha256") != ARTIFACT_SET_AGGREGATE:
            add(f"the vendored manifest records aggregate {manifest.get('aggregate_sha256')!r}, "
                f"expected {ARTIFACT_SET_AGGREGATE}")
        if manifest.get("schema") != VENDOR_MANIFEST_SCHEMA:
            add(f"the vendored manifest reads schema {manifest.get('schema')!r}, expected "
                f"{VENDOR_MANIFEST_SCHEMA!r}")
        if manifest.get("file_count") != ARTIFACT_SET_COUNT:
            add(f"the vendored manifest claims file_count {manifest.get('file_count')!r} for the "
                f"artifact set, the pinned set holds {ARTIFACT_SET_COUNT}")
        if manifest.get("origin_commit") != CANDIDATE_COMMIT:
            add(f"the vendored manifest says the bytes came from origin_commit "
                f"{manifest.get('origin_commit')!r}, the pin freezes {CANDIDATE_COMMIT}")
        origin_repository = manifest.get("origin_repository")
        repository = str(pin.get("candidate_repository") or "")
        if (origin_repository != VENDOR_ORIGIN_REPOSITORY
                or not repository.endswith("/" + str(origin_repository))
                or str(origin_repository) not in INTERFACE_AUTHORITY):
            add(f"the vendored manifest names origin_repository {origin_repository!r}, which the "
                f"pin's own candidate_repository {repository!r} and interface authority "
                f"{INTERFACE_AUTHORITY!r} do not both reproduce")
        extraction = str(manifest.get("extraction_method") or "")
        if "git show" not in extraction or "never a network download" not in extraction:
            add("the vendored manifest no longer records that the bytes came from a read-only "
                f"'git show <origin_commit>:<path>' extraction: {extraction!r}")
        claims = manifest.get("claims", {})
        if claims.get("normative_admission") is not False:
            add("the vendored manifest no longer records claims.normative_admission false")
        if claims.get("consumer_cutover_authorized") is not False:
            add("the vendored manifest no longer records claims.consumer_cutover_authorized false")
        if claims.get("product_acceptance") != "NOT RUN":
            add(f"the vendored manifest records claims.product_acceptance as "
                f"{claims.get('product_acceptance')!r}, expected 'NOT RUN'")
        if claims.get("independent_review") != "NOT_RUN":
            add(f"the vendored manifest records claims.independent_review as "
                f"{claims.get('independent_review')!r}, expected 'NOT_RUN'")
        verbatim = claims.get("verbatim_upstream_bytes")
        if verbatim is not True:
            add("the vendored manifest no longer claims the artifact set is verbatim upstream "
                f"bytes: claims.verbatim_upstream_bytes is {verbatim!r}")
        # The manifest is where a ``rights_clearance`` refusal is recorded next to the licence it
        # vendored; the candidate pin records the same refusal as an authorization gate.
        rights = manifest.get("rights") or {}
        license_block = pin.get("license") or {}
        upstream_license = str(rights.get("upstream_license") or "")
        rights_clearance = str(rights.get("rights_clearance") or "")
        if (LICENSE_SPDX not in upstream_license
                or not rights_clearance.startswith(RIGHTS_CLEARANCE_REFUSAL)
                or GATE_SNAPSHOT_PATH not in rights_clearance):
            add("the vendored manifest no longer records the Apache-2.0 grant it vendored while "
                f"leaving rights clearance refused against {GATE_SNAPSHOT_PATH}: "
                f"upstream_license {upstream_license!r}, rights_clearance {rights_clearance!r}")
        elif str(license_block.get("spdx") or "") not in upstream_license:
            add(f"the vendored manifest records upstream_license {upstream_license!r}, which does "
                f"not name the grant the pin records in license.spdx "
                f"({license_block.get('spdx')!r})")
        inputs = (manifest.get("authority_inputs") or {}).get("files") or []
        authority_input = next((entry for entry in inputs
                                if entry.get("path") == GATE_SNAPSHOT_PATH), None)
        if authority_input is None:
            add(f"the vendored manifest records no authority input for {GATE_SNAPSHOT_PATH}, the "
                f"file the pin reads its authorization block from")
        else:
            for key, field in (("sha256", "gate_snapshot_sha256"),
                               ("git_blob", "gate_snapshot_git_blob"),
                               ("bytes", "gate_snapshot_size")):
                recorded = pin.get(field)
                if recorded is not None and authority_input.get(key) != recorded:
                    add(f"the vendored manifest authority input {key} is "
                        f"{authority_input.get(key)!r}, the pin records {field} as {recorded!r}")

    gates = read_release_gates(root)
    if gates["status"] != "READ":
        add(f"vendored release gates are {gates['status']}: {gates['reason']}")
    else:
        if gates["format"] != RELEASE_GATES_FORMAT:
            add(f"the vendored gate file reads format {gates['format']!r}, pinned expectation is "
                f"{RELEASE_GATES_FORMAT!r}")
        if gates["candidate_version"] != CANDIDATE_VERSION:
            add(f"the vendored gate file reads candidate_version "
                f"{gates['candidate_version']!r}, pinned expectation is {CANDIDATE_VERSION!r}")
        if gates["release_status"] != PIN_STATUS:
            add(f"the vendored gate file reads status {gates['release_status']!r}, frozen "
                f"expectation is {PIN_STATUS!r}")
        if gates["gates"] != RECORDED_AUTHORIZATION:
            differing = sorted(set(gates["gates"]) | set(RECORDED_AUTHORIZATION))
            add("the vendored gate file is not the frozen gate set: " + ", ".join(
                f"{gate} reads {gates['gates'].get(gate)!r} vs frozen "
                f"{RECORDED_AUTHORIZATION.get(gate)!r}" for gate in differing
                if gates['gates'].get(gate) != RECORDED_AUTHORIZATION.get(gate)))
        if gates["gates"] != pin.get("authorization"):
            add("pin authorization is not verbatim the vendored gate file")
        declared = _field(pin, ("authorization_completeness", "declared_gate_count"))
        if declared != len(gates["gates"]):
            add(f"the record declares {declared!r} gates, the vendored gate file carries "
                f"{len(gates['gates'])}")
        if pin.get("gate_snapshot_path") != GATE_SNAPSHOT_PATH:
            add(f"gate_snapshot_path is {pin.get('gate_snapshot_path')!r}, expected "
                f"{GATE_SNAPSHOT_PATH!r}")
        gate_file = root / GATE_SNAPSHOT_PATH
        if gate_file.is_file():
            for breach in _compare_identity(
                    "pin",
                    {"gate_snapshot_sha256": pin.get("gate_snapshot_sha256"),
                     "gate_snapshot_git_blob": pin.get("gate_snapshot_git_blob"),
                     "gate_snapshot_size": pin.get("gate_snapshot_size")},
                    _identity(gate_file)):
                add(f"{breach} (read from {gate_file})")
        else:
            add(f"the gate snapshot {GATE_SNAPSHOT_PATH} is not vendored at {root}")

    # The declarative subset: the vendor identity record behind candidate_tree, the integrity
    # record behind manifest_*, and the catalog behind upstream_counts.
    subset_manifest_path = subset_root / VENDOR_SUBSET_MANIFEST
    subset = None
    if not subset_root.is_dir():
        add(f"the vendor_root {VENDOR_RELATIVE_ROOT} named by the pin is not committed at "
            f"{subset_root}")
    elif not subset_manifest_path.is_file():
        add(f"the vendor subset has no {VENDOR_SUBSET_MANIFEST} at {subset_manifest_path}")
    else:
        subset = _load_json(subset_manifest_path, f"the vendor subset {VENDOR_SUBSET_MANIFEST}", add)
    if subset is not None:
        recorded_paths = [entry["path"] for entry in subset.get("files", [])]
        if subset.get("schema") != "zarc.oaif-vendor-subset/2.0.0":
            add(f"vendor subset manifest schema is {subset.get('schema')!r}")
        if subset.get("candidate_commit") != CANDIDATE_COMMIT:
            add(f"the vendor subset names origin commit {subset.get('candidate_commit')!r}, not "
                f"the pinned candidate commit")
        if subset.get("candidate_tree") != pin.get("candidate_tree"):
            add(f"the vendor subset names tree {subset.get('candidate_tree')!r}, the pin records "
                f"candidate_tree {pin.get('candidate_tree')!r}")
        if subset.get("file_count") != len(recorded_paths):
            add(f"the vendor subset file_count is {subset.get('file_count')!r} against "
                f"{len(recorded_paths)} recorded entries")
        if subset.get("file_count") != VENDOR_SUBSET_FILE_COUNT:
            add(f"the vendor subset carries {subset.get('file_count')} files, expected "
                f"{VENDOR_SUBSET_FILE_COUNT}")
        on_disk = sorted(str(p.relative_to(subset_root)).replace("\\", "/")
                         for p in subset_root.rglob("*")
                         if p.is_file() and p.name != VENDOR_SUBSET_MANIFEST)
        present = sorted(set(recorded_paths) | set(on_disk))
        if on_disk != sorted(recorded_paths):
            add("the vendor subset on disk disagrees with its manifest: missing "
                f"{sorted(set(recorded_paths) - set(on_disk))}, extra "
                f"{sorted(set(on_disk) - set(recorded_paths))}")
        outside = sorted(entry["path"] for entry in artifact_set_entries()["files"]
                         if entry["path"] not in set(recorded_paths))
        if outside:
            add(f"{len(outside)} of the pinned artifact-set paths are absent from the vendor "
                f"subset, first: {outside[0]}")

        # Both lists are checked against what is actually here, recorded or not: a file smuggled
        # in without being recorded must still collide with ``vendor_excludes``.
        prefixes = pin.get("vendor_prefixes") or []
        excluded = pin.get("vendor_excludes") or []
        uncovered = sorted(path for path in present
                           if not any(path.startswith(prefix) for prefix in prefixes))
        if uncovered:
            add(f"vendor_prefixes does not cover {len(uncovered)} vendored paths, first: "
                f"{uncovered[0]}")
        excluded_hits = sorted(path for path in present
                               if any(path.startswith(prefix) for prefix in excluded))
        if excluded_hits:
            add(f"vendor_excludes names {len(excluded_hits)} paths that are in fact vendored, "
                f"first: {excluded_hits[0]}")
        for entry in subset.get("files", []):
            target = subset_root / entry["path"]
            if not target.is_file():
                add(f"vendored subset file {entry['path']} is recorded but absent")
                break
            disagree = _compare_identity(f"vendored subset file {entry['path']}", entry,
                                         _identity(target))
            if disagree:
                add(disagree[0])
                break

        baseline = None
        manifest_file = subset_root / MANIFEST_PATH
        if not manifest_file.is_file():
            add(f"the upstream integrity record {MANIFEST_PATH} is not in the vendored subset")
        else:
            if subset.get("manifest_path") != pin.get("manifest_path"):
                add(f"the vendor subset names integrity record {subset.get('manifest_path')!r}, "
                    f"the pin names {pin.get('manifest_path')!r}")
            measured_identity = _identity(manifest_file)
            for claims in ({
                    "record": "the vendor subset",
                    "manifest_sha256": subset.get("manifest_sha256"),
                    "manifest_git_blob": subset.get("manifest_git_blob"),
                    "manifest_size": subset.get("manifest_size")}, {
                    "record": "the pin",
                    "manifest_sha256": pin.get("manifest_sha256"),
                    "manifest_git_blob": pin.get("manifest_git_blob"),
                    "manifest_size": pin.get("manifest_size")}):
                label = claims.pop("record")
                disagree = _compare_identity(label, claims, measured_identity)
                if disagree:
                    add(disagree[0])
            baseline = _load_json(manifest_file, f"the upstream integrity record {MANIFEST_PATH}",
                                  add)
        if baseline is not None:
            if baseline.get("format") != pin.get("manifest_format"):
                add(f"the integrity record reads format {baseline.get('format')!r}, the pin "
                    f"records manifest_format {pin.get('manifest_format')!r}")
            if baseline.get("status") != pin.get("status"):
                add(f"the integrity record reads status {baseline.get('status')!r}, the pin "
                    f"records {pin.get('status')!r}")
            if baseline.get("source_revision") != pin.get("upstream_declared_source_revision"):
                add(f"the integrity record declares source_revision "
                    f"{baseline.get('source_revision')!r}, the pin records "
                    f"upstream_declared_source_revision "
                    f"{pin.get('upstream_declared_source_revision')!r}")
            at_source = _field(pin, ("upstream_ci_evidence", "at_source_revision")) or {}
            if baseline.get("prior_ci_run") != at_source.get("run_id"):
                add(f"the integrity record declares prior_ci_run "
                    f"{baseline.get('prior_ci_run')!r}, the pin records run_id "
                    f"{at_source.get('run_id')!r} at source_revision")
            if baseline.get("prior_ci_tests") != at_source.get("tests"):
                add(f"the integrity record declares prior_ci_tests "
                    f"{baseline.get('prior_ci_tests')!r}, the pin records tests "
                    f"{at_source.get('tests')!r} at source_revision")
            if baseline.get("counts") != pin.get("upstream_counts"):
                add("the integrity record's counts block is not the pin's upstream_counts")

        catalog_file = subset_root / CATALOG_PATH
        catalog = None
        if not catalog_file.is_file():
            add(f"the binding catalog {CATALOG_PATH} is not in the vendored subset, so "
                f"upstream_counts cannot be re-derived")
        else:
            catalog = _load_json(catalog_file, f"the binding catalog {CATALOG_PATH}", add)
        if catalog is not None:
            measured = _measured_catalog_counts(catalog)
            for key, value in sorted(measured.items()):
                if _field(pin, ("upstream_counts", key)) != value:
                    add(f"pin records upstream_counts.{key} as "
                        f"{_field(pin, ('upstream_counts', key))!r}, the vendored catalog "
                        f"measures {value}")

    return {"verdict": ("VENDORED_PIN_VERIFIED_NOT_AUTHORIZED" if not breaches
                        else "VENDORED_PIN_BLOCKED"),
            "breaches": breaches,
            "reason": None if not breaches else "; ".join(breaches),
            "artifact_set": artifact,
            "gates": gates,
            "vendor_subset_root": str(subset_root),
            "vendor_subset_file_count": (len(subset.get("files", [])) if subset else None),
            "normative_admission": _field(pin, ("authorization", "normative_admission")),
            "authorization": pin.get("authorization"),
            "consumer_cutover": _field(pin, ("authorization", "consumer_cutover")),
            "unverified": dict(UNVERIFIED_CLAIMS),
            "root": str(root)}


def verify_candidate_pin(root=None) -> dict:
    """Compare the pin against a reachable checkout and the candidate's own gates.

    This is the optional live cross-check. It is not how the pin is verified in CI: a checkout is
    mutable and is routinely at another revision, so the committed verdict comes from
    :func:`vendored_pin_verification`. A checkout that is absent or at another revision yields a
    blocked verdict with the measured reason; it never yields a pass by omission. Even the
    content-matched-but-revision-unresolved case carries a reason, because matching bytes at an
    unconfirmed revision confirms nothing about the pin.
    """
    pin = load_candidate_pin()
    report = checkout_report(root)
    result = {"pin": pin, "checkout": report, "verdict": "PIN_BLOCKED",
              "breaches": [], "reason": report.get("reason")}
    if report["status"] != "CANDIDATE_PRESENT_NOT_AUTHORIZED":
        return result
    breaches = []
    if report["revision"] not in ("UNAVAILABLE", CANDIDATE_COMMIT):
        breaches.append(f"checkout revision {report['revision']} differs from the pinned commit")
    artifact = report["artifact_set"]
    if artifact["verdict"] != "ARTIFACT_SET_MATCHES":
        named = ", ".join(f"{entry.get('path')} ({entry.get('issue')})"
                          for entry in artifact["mismatches"][:3])
        breaches.append(f"artifact set bytes differ from the pinned values: {named or 'unnamed'}")
    if artifact["artifact_set_aggregate_sha256"] != ARTIFACT_SET_AGGREGATE:
        breaches.append("artifact set aggregate differs from the pinned value")
    gates = report["gates"]["gates"]
    for gate, expected in sorted(RECORDED_AUTHORIZATION.items()):
        if gates.get(gate) != expected:
            breaches.append(f"gate {gate} reads {gates.get(gate)!r}, pinned expectation "
                            f"is {expected!r}")
    if gates and gates != pin.get("authorization"):
        breaches.append("checkout gates are not the authorization block the pin records")
    result["breaches"] = breaches
    unverified = dict(UNVERIFIED_CLAIMS)
    if report["revision"] != CANDIDATE_COMMIT:
        unverified["checkout_revision"] = (
            f"the checkout resolves to {report['revision']!r}, not the pinned {CANDIDATE_COMMIT}; "
            "matching bytes at an unconfirmed revision confirm nothing about the pin")
    result["unverified"] = unverified
    if not breaches and report["revision"] == CANDIDATE_COMMIT:
        result["verdict"] = "PIN_CANDIDATE_VERIFIED_NOT_AUTHORIZED"
        result["reason"] = None
    elif not breaches:
        result["verdict"] = "PIN_CONTENT_VERIFIED_REVISION_UNRESOLVED"
        result["reason"] = unverified["checkout_revision"]
    else:
        result["reason"] = "; ".join(breaches)
    return result


def load_review_pin(path=None) -> dict:
    """Read the live authorized review pin, read-only.

    Nothing in the candidate path may change this record; the comparison below fails closed if
    the candidate pin's account of it stops matching the file.
    """
    path = Path(path or REVIEW_PIN_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"review pin absent at {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != REVIEW_PIN_SCHEMA:
        raise ValueError(f"review pin at {path} is not a {REVIEW_PIN_SCHEMA} record")
    return payload


def compare_candidate_against_review_pin(candidate=None, review=None) -> dict:
    """Compare the two pins as committed records; a comparison, never a promotion.

    The candidate record says nothing about the review pin: it carries no
    ``relationship_to_review_pin`` block, no reviewer and no approval, and its ``meaning`` field
    states that no production pin, tag or artifact is retargeted by it. The review record is the
    one that names a supersession, and it names it narrowly - superseded "for live consumption",
    by a path it spells out, with its own ``normative_admission`` still false and its ``status``
    still REVIEW_ONLY. Both accounts are asserted here as they are written. Nothing here records
    a reviewer, an approval or a transfer of authority, and the candidate pin stays additive: it
    names a different upstream revision, which is the only thing that keeps it from being a
    replacement.
    """
    candidate = candidate if candidate is not None else load_candidate_pin()
    review = review if review is not None else load_review_pin()
    breaches = []

    if candidate.get("status") != PIN_STATUS:
        breaches.append(f"candidate pin status is {candidate.get('status')!r}")
    if candidate.get("formal_approval") != PIN_FORMAL_APPROVAL:
        breaches.append(f"candidate pin formal_approval is {candidate.get('formal_approval')!r}")
    if candidate.get("reviewer") is not None or candidate.get("review_date") is not None:
        breaches.append("candidate pin records a reviewer or review date that does not exist")
    if _field(candidate, ("authorization", "normative_admission")) != "NOT_APPROVED":
        breaches.append("candidate pin no longer records authorization.normative_admission "
                        "NOT_APPROVED")
    if _field(candidate, ("authorization", "consumer_cutover")) != "NOT_AUTHORIZED":
        breaches.append("candidate pin no longer records authorization.consumer_cutover "
                        "NOT_AUTHORIZED")
    if _field(candidate, ("authority", "duplicate_canonical_contract_model_in_ZARC")) is not False:
        breaches.append("candidate pin no longer records that ZARC holds no duplicate canonical "
                        "contract model")
    meaning = candidate.get("meaning") or ""
    if not all(clause in meaning for clause in MEANING_CLAUSES):
        breaches.append("candidate pin meaning no longer disclaims retargeting any production "
                        "pin, tag or artifact")
    relationship = candidate.get("relationship_to_review_pin")
    if isinstance(relationship, dict):
        if relationship.get("supersedes_existing_review_pin") is not False:
            breaches.append("the candidate pin must not supersede the review pin")
        if relationship.get("existing_review_pin_status") != REVIEW_PIN_STATUS:
            breaches.append("the review pin status must stay recorded as REVIEW_ONLY")

    if review.get("schema") != REVIEW_PIN_SCHEMA:
        breaches.append(f"review pin schema is {review.get('schema')!r}")
    if review.get("status") != REVIEW_PIN_STATUS:
        breaches.append(f"review pin status is {review.get('status')!r}, expected "
                        f"{REVIEW_PIN_STATUS!r}")
    if review.get("normative_admission") is not False:
        breaches.append("review pin no longer records normative_admission false")
    if review.get("candidate_commit") != REVIEW_PIN_CANDIDATE_COMMIT:
        breaches.append(f"review pin candidate_commit is {review.get('candidate_commit')!r}")
    if review.get("candidate_version") != REVIEW_PIN_CANDIDATE_VERSION:
        breaches.append(f"review pin candidate_version is {review.get('candidate_version')!r}")
    qualification = review.get("qualification") or {}
    if qualification.get("scope") != "standalone non-normative structural checks":
        breaches.append("review pin qualification scope is no longer the non-normative one it "
                        "records")
    if candidate.get("candidate_commit") == review.get("candidate_commit"):
        breaches.append("the candidate pin names the review pin's commit, so it is a replacement "
                        "rather than an additive reference")

    candidate_pin_relative = CANDIDATE_PIN_PATH.relative_to(repository_root()).as_posix()
    if review.get("superseded_by") != candidate_pin_relative:
        breaches.append(f"review pin superseded_by is {review.get('superseded_by')!r}, which is "
                        f"not the candidate pin path {candidate_pin_relative!r}")
    naming = [entry for entry in (review.get("superseding_records") or [])
              if isinstance(entry, dict) and entry.get("path") == candidate_pin_relative]
    if not naming:
        breaches.append("review pin superseding_records does not name the candidate pin, so the "
                        "two records no longer describe each other")
    review_note = review.get("//") or ""
    if "does not transfer authority" not in review_note:
        breaches.append("review pin no longer states that naming the superseding record transfers "
                        "no authority")
    if "NOT an independent human review" not in review_note:
        breaches.append("review pin no longer states that it is not an independent human review")

    admission = (_field(candidate, ("authorization", "normative_admission")),
                 review.get("normative_admission"))
    relationship_kind = ("ONE_SIDE_CARRIES_NORMATIVE_ADMISSION"
                         if True in admission or any(
                             isinstance(value, str) and not value.startswith("NOT_")
                             for value in admission)
                         else "NEITHER_CARRIES_NORMATIVE_ADMISSION")

    return {
        "status": "COMPARED" if not breaches else "COMPARISON_REFUSED",
        "breaches": breaches,
        "candidate_commit": candidate.get("candidate_commit"),
        "candidate_version": candidate.get("candidate_version"),
        "candidate_status": candidate.get("status"),
        "candidate_milestone": candidate.get("milestone"),
        "candidate_formal_approval": candidate.get("formal_approval"),
        "candidate_reviewer": candidate.get("reviewer"),
        "candidate_normative_admission": _field(candidate, ("authorization",
                                                           "normative_admission")),
        "candidate_consumer_cutover": _field(candidate, ("authorization", "consumer_cutover")),
        "candidate_rights_clearance": _field(candidate, ("authorization", "rights_clearance")),
        "candidate_records_supersession": (isinstance(relationship, dict)
                                           and relationship.get("supersedes_existing_review_pin")
                                           is True),
        "candidate_relationship_field": ("ABSENT_FROM_RECORD" if relationship is None
                                         else "PRESENT"),
        "review_commit": review.get("candidate_commit"),
        "review_version": review.get("candidate_version"),
        "review_status": review.get("status"),
        "review_normative_admission": review.get("normative_admission"),
        "review_superseded_by": review.get("superseded_by"),
        "review_superseded_on": review.get("superseded_on"),
        "supersession_scope": "LIVE_CONSUMPTION_ONLY",
        "authority_transfer": "NONE_RECORDED",
        "relationship": relationship_kind,
        "normative_approval": "PENDING (no OAIF release approval is recorded at either pin)",
        "consumer_cutover": "NOT_AUTHORIZED",
        "authority_note": ("docs/oaif-review-pin.json and ZARC requirements revision 3.0.0 "
                           "remain in force; this comparison changes nothing and authorizes "
                           "nothing"),
    }


__all__ = ["ARTIFACT_SET_AGGREGATE", "ARTIFACT_SET_AGGREGATE_CONSTRUCTION",
           "CANDIDATE_COMMIT", "CANDIDATE_PIN_PATH", "CANDIDATE_REPOSITORY", "CANDIDATE_VERSION",
           "CATALOG_PATH", "GATE_SNAPSHOT_PATH", "INTERFACE_AUTHORITY", "LICENSE_SOURCE",
           "LICENSE_SPDX", "MANIFEST_PATH", "PIN_FORMAL_APPROVAL", "PIN_MILESTONE",
           "PIN_SCHEMA",
           "PIN_STATUS", "POSITIVE_UPSTREAM_GATE_STATES", "REFUSAL_VALUES",
           "REQUIRED_GATE_DISPOSITIONS",
           "RECORDED_AUTHORIZATION", "RECORDED_IDENTITY_SHAPES", "RELEASE_GATES_FORMAT",
           "REVIEW_PIN_CANDIDATE_COMMIT",
           "REVIEW_PIN_CANDIDATE_VERSION", "REVIEW_PIN_PATH", "REVIEW_PIN_SCHEMA",
           "REVIEW_PIN_STATUS", "TOP_LEVEL_GRANT_KEYS", "UNVERIFIED_CLAIMS", "VENDOR_EXCLUDES",
           "VENDOR_RELATIVE_ROOT", "VENDOR_PREFIXES", "VENDOR_SUBSET_FILE_COUNT",
           "VENDOR_SUBSET_ROOT", "compare_candidate_against_review_pin", "load_candidate_pin",
           "load_review_pin", "pin_consistency", "vendored_pin_verification",
           "verify_candidate_pin"]
