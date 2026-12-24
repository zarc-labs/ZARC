# SPDX-License-Identifier: Apache-2.0
"""Format-token coverage for the OAIF 2.0.0 candidate: census, exercises, record.

D-15 of the compatibility matrix asks how much of the candidate format vocabulary a
consumer actually exercises with its own code. Prose answers that question badly, so
this module answers it with a machine-readable record derived from live runs:

- ``census()`` enumerates every distinct ``format`` value carried by a document in the
  vendored authority ``docs/upstream/oaif-2.0.0/`` (bindings catalog, governance and
  example instances, plus YAML interface examples) and every ``format`` const declared
  by a vendored schema. The token set is derived from the authority, never hand-listed;
  the expected sets below are guard rails that turn a vocabulary change into a finding.
- ``build_fixture()`` publishes, per instance token, one synthetic instance document in
  non-canonical authored order plus four refusal inputs, with expectations derived from
  the vendored schemas' top-level projections and the canonicalisation rule of
  ``specification/core.md:26``. The fixture is copied byte-for-byte to ZARC-Studio,
  exactly like ``tests/fixtures/oaif-200/vectors.json``; it carries no upstream bytes.
- ``run_zarc_exercises()`` executes every row through ZARC's own code paths
  (``oaif_candidate_authority.loads``/``canonical_bytes`` and
  ``oaif_candidate.source.load_source`` against the vendored bytes) and returns verdicts.
- ``build_record()`` turns those live verdicts into the coverage record committed at
  ``docs/governance/oaif-200-format-token-coverage-2026-12-19.json``. Every row states
  its own evidence class from the matrix vocabulary, and a row that was not actually run
  is recorded NOT_RUN with a reason. The committed record must equal a fresh derivation,
  so coverage cannot be inflated by editing prose.
- ``upstream_dialect_observation()`` publishes, in that same record's
  ``upstream_dialect_observation`` block, the format/dialect tokens measured at the *observed*
  upstream ``main`` revision — the generation ZARC does not pin — each classified
  SINGLE_SIDE_MEASURED and each marked ``accepted_by_zarc: false``. It is a saved measurement of
  a mutable ref, not a pin and not an authority: the literals are derived from the object store by
  ``measure_upstream_dialects()``, which the record build never calls, so a clean clone with no
  sibling OAIF anywhere reproduces this block byte-for-byte. Its purpose is to let a refusal name a
  foreign generation instead of calling it a malformed token. Scope, added 2026-12-24 and measured in
  ``docs/governance/oaif-upstream-dialect-claim-2026-12-23.json``: the observed revision predates the
  upstream owner decisions that moved that layout, so this block enumerates a frozen generation and is
  not a description of OAIF ``main``.

Honesty limits, stated in the record itself: this is representative coverage of the
format vocabulary, not certification, qualification, target interoperability or
independent review. No row upgrades a reference exercise or schema pass into real
target behaviour; nothing here touches hardware or the network.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

# The census reuses the candidate loader; the tooling->integration edge is declared
# in docs/architecture/package-layering.json rather than duplicated here.
from engineering.integration.oaif_candidate import source as S
from engineering.tooling.verification import oaif_candidate_authority as A
from engineering.tooling.verification import oaif_candidate_vectors as V

ROOT = A.authority_root()
def require(condition, message):
    """Non-removable invariant guard: `assert` vanishes under `python -O`, which would
    leave this module reporting a census it never checked. The exception type matches
    what the statement already raised, so only removability changes (PRD-326)."""
    if not condition:
        raise AssertionError(message)
REPO = pathlib.Path(__file__).resolve().parents[4]
FIXTURE_OUT = REPO / "tests" / "fixtures" / "oaif-200" / "format-tokens.json"
FIXTURE_REL = FIXTURE_OUT.relative_to(REPO).as_posix()
RECORD_OUT = REPO / "docs" / "governance" / "oaif-200-format-token-coverage-2026-12-19.json"
RECORD_REL = RECORD_OUT.relative_to(REPO).as_posix()
VECTORS_OUT = REPO / "tests" / "fixtures" / "oaif-200" / "vectors.json"
ANCHOR_SET = (REPO / "src" / "engineering" / "integration" / "oaif_candidate"
              / "vectors" / "oaif200-anchor-set.json")

FIXTURE_SCHEMA = "oaif.candidate-format-tokens/1"
RECORD_SCHEMA = "zarc.oaif200-format-token-coverage/1"
GENERATED = "2026-12-19"
CONSUMER = "zarc-labs/ZARC"
COUNTERPART = "zarc-labs/ZARC-Studio"

EVIDENCE_VOCABULARY = ("AGREE_MEASURED", "DISAGREE_MEASURED", "SINGLE_SIDE_MEASURED",
                       "NOT_RUN", "CARRIED_VERBATIM", "AGREEMENT_NOT_INDEPENDENT")
EVIDENCE_LEGEND = {
    "AGREE_MEASURED": "Both consumers were run against the same published expectation and "
                      "produced the same result.",
    "DISAGREE_MEASURED": "A divergence was produced and measured, not inferred.",
    "SINGLE_SIDE_MEASURED": "Established on one consumer; the other was not run for this row.",
    "NOT_RUN": "No attempt. Never read as a pass. The reason is stated in the row.",
    "CARRIED_VERBATIM": "An upstream state copied through unchanged; it reports upstream's "
                        "position, not this repository's.",
    "AGREEMENT_NOT_INDEPENDENT": "Both sides transcribe the same upstream record, so their "
                                 "agreement is not independent evidence.",
}
EXERCISE_KINDS = ("parse", "validate", "canonicalize", "refuse", "schema-pass", "reference-slice")

# Guard rails, not definitions: census() derives the real sets from the vendored tree and
# these literals only assert that the vocabulary did not move without anyone noticing.
EXPECTED_INSTANCE_TOKENS = frozenset({
    "oaif/2.0.0", "oaif.value/2.0.0", "oaif.model-plan/2.0.0", "oaif.wire-plan/2.0.0",
    "oaif.composition/2.0.0", "oaif.binding/2.0.0", "oaif.binding-catalog/2.0.0",
    "oaif.baseline/2.0.0", "oaif.profiles/2", "oaif.release-gates/2",
})
EXPECTED_SCHEMA_ONLY_TOKENS = frozenset({
    "oaif.native-plan/2.0.0", "oaif.qualification-report/2.0.0", "oaif.review-payload/2.0.0",
})
RETIRED_TOKEN = "oaif/1.0.0"
BIG_INT = "9007199254740992"
YAML_FORMAT_RX = re.compile(r"(?m)^format:[ \t]*([A-Za-z0-9._/-]+)[ \t]*$")

# The vendored file each token's real-bytes exercise reads. The six anchor-backed tokens
# reuse the paths already registered in the anchor set; the last four are exercised for
# the first time by this module.
VENDORED_EXERCISE_PATHS = {
    "oaif/2.0.0": "examples/temperature.json",
    "oaif.value/2.0.0": "examples/values/structured.json",
    "oaif.model-plan/2.0.0": "examples/bindings/models/asyncapi_event_u32.plan.json",
    "oaif.wire-plan/2.0.0": "examples/bindings/observation.protobuf.plan.json",
    "oaif.composition/2.0.0": "examples/compositions/mixed_system.json",
    "oaif.binding/2.0.0": "examples/temperature.binding.json",
    "oaif.binding-catalog/2.0.0": "bindings/catalog.json",
    "oaif.baseline/2.0.0": "governance/baseline-2.0.0.json",
    "oaif.profiles/2": "schemas/profiles.json",
    "oaif.release-gates/2": "governance/release-gates.json",
}
ANCHORED_TOKENS = frozenset({
    "oaif/2.0.0", "oaif.value/2.0.0", "oaif.model-plan/2.0.0", "oaif.wire-plan/2.0.0",
    "oaif.composition/2.0.0", "oaif.binding/2.0.0"})


# ---------------------------------------------------------------------------
# the unpinned upstream dialects: observed, recorded, and deliberately not accepted
# ---------------------------------------------------------------------------
# Everything in this block is a *measurement of a mutable upstream ref*, saved here as data so
# that a green ZARC suite never needs a sibling checkout (ZARC defect #1662: an import-time read
# of a sibling tree aborted collection for thousands of tests). Nothing below is read at import;
# the literals are the saved output of the commands named beside them, and
# :func:`measure_upstream_dialects` re-runs the observation on demand for whoever wants it
# re-derived. ``UPSTREAM_OBSERVATION_REVISION`` is not a pin and does not compete with
# ``docs/governance/oaif-2-0-0-candidate-pin.json``: the record's own authority block stays the
# only authority, and it is unchanged by this observation. Accepting any token below would advance
# that pin, which upstream's ``consumer_cutover`` gate has not authorized and which is an owner
# decision, not a consumer act.
#
# Scope of the literals below, written 2026-12-24 after two audit rows read this table as a statement about
# the live branch. The revision bound here is an ANCESTOR of the commits that executed OAIF's 2026-12-23
# owner decisions: d3a2be1 (G-1, which retokened ``schemas/interface.schema.json`` from ``oaif/4.0.0`` to
# the compatibility identity ``oaif/3.0.0`` and added the ``x-oaif-normative-status``,
# ``x-oaif-grammar-identity`` and ``x-oaif-successor`` keys that the observation records as absent) and
# 5982410 (G-2 part 1, which renamed the version-bearing lane root ``collection-4.0.0/`` to ``collection/``,
# so the dialect lane is ``collection/dialect4/`` on the later tree and ``collection-4.0.0/dialect4/`` in
# the declaration sites enumerated here). Every ``UPSTREAM_OBSERVED_*`` value is therefore a FROZEN LAYOUT
# BY DESIGN: "what that revision published", never "what OAIF main publishes". Measured at the live tip, the
# ``oaif/4.0.0`` const is no longer under ``schemas/`` and ``collection-4.0.0`` holds zero tracked files
# where the observed revision held 102. That is this record being dated, not this record being wrong, and
# the full measurements with their commands are in ``UPSTREAM_DIALECT_CLAIM_RECORD``. Nothing here changes
# a predicate: the re-measure leg in ``tests/test_oaif200_dialect_refusal.py`` still targets the bound
# revision, still refuses a difference, and still raises SkipTest when no sibling object store is present,
# because re-measuring a mutable branch cannot refute a saved measurement of a fixed commit.

UPSTREAM_OBSERVATION_REPOSITORY = "zarc-labs/OAIF"
UPSTREAM_OBSERVATION_REF = "refs/heads/main"
#: Measured with ``git -C "$OAIF_REPO" rev-parse refs/heads/main`` on 2026-12-23.
UPSTREAM_OBSERVATION_REVISION = "06a2948302943e924b780a64076124cd7983a967"
#: The sibling clone whose *object store* is read by :func:`measure_upstream_dialects`. Override
#: with ``OAIF_REPO``. The working tree is never consulted, so a dirty or stale checkout cannot
#: change what the observation reports.
UPSTREAM_OBSERVATION_REPO_ENVIRONMENT = "OAIF_REPO"
#: Where the observed release identity is carried. Not here: these are *upstream's* numbers, and
#: after main declared the ZARC product 4.0.0 they are byte-identical to a product-version literal,
#: which ``tests/test_version_authority.py`` refuses in live source on purpose. That guard's own
#: docstring carves out external provenance and dated governance records, so the measured values are
#: data under ``docs/governance/`` and this module keeps the logic. Relocating them changes no
#: predicate and adds no exemption: a product-version literal in live source still offends.
UPSTREAM_DIALECT_CLAIM_RECORD = "docs/governance/oaif-upstream-dialect-claim-2026-12-23.json"


def upstream_dialect_claim() -> dict:
    """Read the carried claim about the observed upstream revision from its own dated record.

    Fails closed rather than substituting a literal: a claim this module cannot read is a claim no
    re-measurement can refute.
    """
    path = REPO / UPSTREAM_DIALECT_CLAIM_RECORD
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"{UPSTREAM_DIALECT_CLAIM_RECORD} is unreadable ({exc}); the upstream "
                           "dialect observation cannot conclude and must not fall back to a literal"
                           ) from exc
    if not isinstance(document, dict):
        raise RuntimeError(f"{UPSTREAM_DIALECT_CLAIM_RECORD} is not a JSON object")
    for key in ("observed_at", "release", "upstream_gates"):
        if not isinstance(document.get(key), dict):
            raise RuntimeError(f"{UPSTREAM_DIALECT_CLAIM_RECORD} has no {key!r} block; the "
                               "observation's carried claim cannot be read")
    bound = document["observed_at"].get("revision")
    if bound != UPSTREAM_OBSERVATION_REVISION:
        raise RuntimeError(f"{UPSTREAM_DIALECT_CLAIM_RECORD} describes revision {bound!r} while this "
                           f"module names {UPSTREAM_OBSERVATION_REVISION!r}; a claim measured at one "
                           "revision cannot be carried under another")
    return document


_CLAIM = upstream_dialect_claim()
#: Upstream's own release identity at the observed revision, from the claim record above:
#: ``git show <rev>:VERSION`` and the two grammar constants of ``git show <rev>:oaif/__init__.py``.
UPSTREAM_OBSERVATION_RELEASE = dict(_CLAIM["release"],
                                    read_from=tuple(_CLAIM["release"]["read_from"]))
#: Upstream's own gate record at that revision, read with
#: ``git show <rev>:governance/release-gates.json``. This is why the tokens below stay observations.
UPSTREAM_OBSERVATION_GATES = dict(_CLAIM["upstream_gates"])
#: The bare ``oaif/<MAJOR.MINOR.PATCH>`` contract dialects that revision publishes, each with the
#: declaration sites the enumeration measured. ZARC's own ``FORMAT_DIALECT`` is *not* among them:
#: at this revision ``oaif/2.0.0`` is reached only in notes about the consumers' pins
#: (``grammar/identity-token-model.md``, ``grammar/DECISION.md``,
#: ``governance/ownership/register.json``) and in two upstream test files, and ``oaif/1.0.0`` only
#: in ``tests/test_contract.py`` and ``tests/test_version_authority.py``. Upstream states the same
#: three-generation split itself at ``grammar/contract-manifest.schema.json``.
UPSTREAM_OBSERVED_CONTRACT_DIALECTS = {
    "oaif/4.0.0": {
        "declared_at": [
            "schemas/interface.schema.json (properties.format.const)",
            "collection-4.0.0/dialect4/schema.json (properties.format.const)",
            "sdk/PYTHON/oaif_contract.py CONTRACT_FORMAT",
            "sdk/C_PLUS/oaif_contract.hpp, sdk/C_SHARP/OaifContract.cs, "
            "sdk/JAVA/OaifContract.java",
            "collection-4.0.0/dialect4/model.py FORMAT",
            "governance/adr/derive-normative-status.py IDENTITY_TOKEN",
        ],
        "document_format_value_files_outside_tests": 79,
    },
    "oaif/3.0.0": {
        "declared_at": [
            "collection-4.0.0/contracts/*.json (25 files carry it as the document format value)",
            "collection-4.0.0/validate.py and collection-4.0.0/dialect4/project.py read it as the "
            "legacy declaration they project from",
            "governance/relocation/owner-decision-request-F-4-implementation.md",
        ],
        "document_format_value_files_outside_tests": 25,
    },
}
#: Every ``format`` const in ``schemas/*.schema.json`` at that revision -- the same projection
#: ``scan_census()`` performs on the vendored 2.0.0 tree, run against the observed revision.
#: Scope note kept honest: two further consts live outside ``schemas/``
#: (``grammar/contract-manifest.schema.json`` -> ``oaif.contract-manifest/4.0.0`` and the
#: ``oaif/4.0.0`` const of ``collection-4.0.0/dialect4/schema.json``).
UPSTREAM_OBSERVED_SCHEMA_CONSTS = {
    "oaif/4.0.0": "schemas/interface.schema.json",
    "oaif.architecture-deployment/4.0.0": "schemas/architecture-deployment.schema.json",
    "oaif.baseline/4.0.0": "schemas/baseline.schema.json",
    "oaif.binding-catalog/4.0.0": "schemas/binding-catalog.schema.json",
    "oaif.binding/4.0.0": "schemas/binding.schema.json",
    "oaif.composition/4.0.0": "schemas/composition.schema.json",
    "oaif.consumer-requirement/4.0.0": "schemas/consumer-requirement.schema.json",
    "oaif.model-plan/4.0.0": "schemas/model-plan.schema.json",
    "oaif.native-plan/4.0.0": "schemas/native-plan.schema.json",
    "oaif.profiles/4.0.0": "schemas/profiles.schema.json",
    "oaif.provider-offer/4.0.0": "schemas/provider-offer.schema.json",
    "oaif.qualification-report/4.0.0": "schemas/qualification.schema.json",
    "oaif.review-payload/4.0.0": "schemas/review-payload.schema.json",
    "oaif.value/4.0.0": "schemas/value.schema.json",
    "oaif.wire-plan/4.0.0": "schemas/wire-plan.schema.json",
}
#: Every distinct ``format`` value carried by a JSON document outside ``tests/`` at that revision.
#: Enumerated with ``git -C "$OAIF_REPO" grep -h -o -E '"format"[[:space:]]*:'`` over ``*.json``
#: with ``-- ':(exclude)tests``, the matches reduced to their token and then sorted -- not
#: hand-listed.
UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS = (
    "oaif.architecture-coverage/4.0.0", "oaif.baseline/4.0.0", "oaif.binding-catalog/4.0.0",
    "oaif.binding/4.0.0", "oaif.capability-matrix/4.0.0", "oaif.collection-index/4.0.0",
    "oaif.collection.engineering-document-mapping/4.0.0",
    "oaif.collection.standards-crosswalk/4.0.0",
    "oaif.collection.trace/4.0.0", "oaif.collection/4.0.0", "oaif.compatibility/4",
    "oaif.completion-register/4.0.0", "oaif.composition/4.0.0", "oaif.extension-record/4.0.0",
    "oaif.extension-register/4.0.0", "oaif.extension-vectors/4.0.0", "oaif.model-plan/4.0.0",
    "oaif.normative-status/4.0.0", "oaif.oem-interface-evaluation/2026-12-20",
    "oaif.ownership.register/1", "oaif.profiles/4.0.0", "oaif.register-overlay/4.0.0",
    "oaif.release-gates/4", "oaif.review-payload/4.0.0", "oaif.sdk/4.0.0",
    "oaif.syntax-classes/4.0.0", "oaif.tck.case/4.0.0", "oaif.tck.kit/4.0.0",
    "oaif.value/4.0.0", "oaif.wire-plan/4.0.0", "oaif/3.0.0", "oaif/4.0.0",
)
#: Measured at the same revision and deliberately kept out of the list above: a document
#: ``format`` value that carries a prose clause. No whitespace can appear in a format token, so
#: this is a malformed declaration upstream rather than a dialect ZARC might route. It is recorded
#: instead of dropped so the boundary of the enumeration is visible to a reader.
UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES = (
    {"value": "oaif.collection.trace/4.0.0 on all 13 files",
     "read_from": "governance/ownership/register.json",
     "excluded_because": "a format token carries no whitespace"},
)


#: The bare dialects the candidate contract validator now refuses *by name*, and the measured basis
#: for routing each one. Two of these are publications of the observed revision; the retired token
#: is ZARC's own record of a generation it no longer reads. ``oaif/2.0.0`` is absent on purpose: it
#: is the pinned dialect and the only accepted value. Kept beside the observation so the routing in
#: ``engineering.integration.oaif_candidate.contract.KNOWN_UNPINNED_DIALECTS`` is traceable to a
#: measurement rather than to a hand-list, and so a reader sees that naming a dialect changes a
#: refusal's wording only.
UPSTREAM_ROUTED_UNPINNED_DIALECTS = {
    "oaif/4.0.0": {"basis": "observed publication at the measured revision",
                   "accepted_by_zarc": False},
    "oaif/3.0.0": {"basis": "observed publication at the measured revision",
                   "accepted_by_zarc": False},
    "oaif/1.0.0": {"basis": "the format-token coverage record's own RETIRED_TOKEN, not a "
                             "publication of the measured revision",
                   "accepted_by_zarc": False},
}


def upstream_dialect_observation() -> dict:
    """The saved 4.0.0 observation, in the shape the record publishes.

    Built from the literals above and no other source: deterministic, no filesystem and no
    subprocess, so ``build_record()`` stays reproducible on a machine that has never held a clone.
    """
    rows = []
    for token in sorted(set(UPSTREAM_OBSERVED_CONTRACT_DIALECTS)
                        | set(UPSTREAM_OBSERVED_SCHEMA_CONSTS)
                        | set(UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS)):
        bare = token in UPSTREAM_OBSERVED_CONTRACT_DIALECTS
        in_schema = token in UPSTREAM_OBSERVED_SCHEMA_CONSTS
        in_document = token in UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS
        if bare:
            observed_as = "published contract dialect"
            declared_at = UPSTREAM_OBSERVED_CONTRACT_DIALECTS[token]["declared_at"]
        elif in_schema and in_document:
            observed_as = "published document format token with a schema const"
            declared_at = [UPSTREAM_OBSERVED_SCHEMA_CONSTS[token],
                           "document format values outside tests/"]
        elif in_schema:
            observed_as = "published schema const with no document instance measured"
            declared_at = [UPSTREAM_OBSERVED_SCHEMA_CONSTS[token]]
        else:
            observed_as = "published document format token, no schema const in schemas/"
            declared_at = ["document format values outside tests/"]
        rows.append({
            "token": token,
            "contract_dialect": bare,
            "observed_as": observed_as,
            "declared_at": declared_at,
            "declared_by_schema_const": UPSTREAM_OBSERVED_SCHEMA_CONSTS.get(token),
            "accepted_by_zarc": False,
            "accepted_by_zarc_because": "consumer_cutover is NOT_AUTHORIZED at the observed "
                                        "revision and the candidate pin is unchanged by this "
                                        "observation, so no token here enters an accepted set",
            "evidence_class": "SINGLE_SIDE_MEASURED",
        })
    return {
        "recorded_by": "python -m engineering.tooling.verification.oaif_format_tokens --write",
        "repository": UPSTREAM_OBSERVATION_REPOSITORY,
        "ref": UPSTREAM_OBSERVATION_REF,
        "revision": UPSTREAM_OBSERVATION_REVISION,
        "revision_is_a_pin": False,
        "zarc_authority_is_moved_by_this": False,
        "zarc_pinned_dialect": "oaif/2.0.0",
        "zarc_pin_record": "docs/governance/oaif-2-0-0-candidate-pin.json",
        "release": UPSTREAM_OBSERVATION_RELEASE,
        "upstream_gates": UPSTREAM_OBSERVATION_GATES,
        "read_method": "git object store of a sibling clone only (`git show <rev>:<path>`, "
                       "`git grep <rev>`); the sibling working tree is never consulted",
        "token_rule": "an enumerated token is a whitespace-free ``oaif[.<namespace>]/<version>`` "
                      "string read from a document ``format`` value or a schema ``format`` const; "
                      "matches carrying whitespace are recorded below as near misses instead of "
                      "being counted as dialects",
        "excluded_near_misses": list(UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES),
        "routed_unpinned_dialects": dict(UPSTREAM_ROUTED_UNPINNED_DIALECTS),
        "re_measure": "python -c \"from engineering.tooling.verification.oaif_format_tokens "
                      "as T; print(T.measure_upstream_dialects())\"",
        "evidence_class": "SINGLE_SIDE_MEASURED",
        "evidence_class_reason": "The legend's honest class for a one-sided measurement: this was "
                                 "established on one consumer. ZARC's side ran -- the enumeration "
                                 "was measured from upstream's bytes and ZARC's own validator "
                                 "refuses every token here through "
                                 "engineering.integration.oaif_candidate.contract "
                                 "(KNOWN_UNPINNED_DIALECTS, rule OAIF2-005). Upstream's reference "
                                 "validator was never run against ZARC documents and ZARC-Studio "
                                 "holds no leg for these tokens, so there is no agreement to "
                                 "claim and AGREE_MEASURED is unavailable. CARRIED_VERBATIM would "
                                 "understate it in the other direction: this is not an upstream "
                                 "disposition copied through, it is ZARC's own measurement of "
                                 "bytes ZARC refuses.",
        "measurement_sides": {"zarc_ran": ["enumeration of the observed revision",
                                           "candidate contract validator refusal"],
                              "not_run": ["OAIF reference validator against ZARC documents",
                                          "ZARC-Studio leg for any token in this block"]},
        "counts": {"tokens_observed": len(rows),
                   "contract_dialects_observed": len(UPSTREAM_OBSERVED_CONTRACT_DIALECTS),
                   "schema_consts_observed": len(UPSTREAM_OBSERVED_SCHEMA_CONSTS),
                   "document_format_tokens_observed":
                       len(UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS),
                   "near_misses_excluded": len(UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES),
                   "dialects_routed_by_name": len(UPSTREAM_ROUTED_UNPINNED_DIALECTS),
                   "tokens_accepted_by_zarc": 0,
                   "by_evidence_class": {"SINGLE_SIDE_MEASURED": len(rows)}},
        "claim_limit": "Observation of what one mutable upstream ref publishes, recorded so a "
                       "refusal can name a generation instead of calling it garbage. It accepts "
                       "nothing, pins nothing, advances nothing and demonstrates no "
                       "interoperability, conformance, qualification or admission; product "
                       "acceptance of this dialect is NOT_RUN.",
        "tokens": rows,
    }


def _sibling_repo_path(repo=None) -> pathlib.Path:
    import os
    return pathlib.Path(repo or os.environ.get(UPSTREAM_OBSERVATION_REPO_ENVIRONMENT)
                        or (REPO.parent / "OAIF"))


def measure_upstream_dialects(repo=None, revision=None) -> dict:
    """Re-run the observation above against the sibling object store. Read-only.

    The default target is ``UPSTREAM_OBSERVATION_REVISION``, the exact commit the literals below
    were taken from, which is what the claim record's own ``re_check.precondition`` asks for
    ("OAIF_REPO resolves to a clone holding the revision"). It is deliberately *not*
    ``UPSTREAM_OBSERVATION_REF``: a re-measure of a mutable branch cannot refute a saved
    measurement of a fixed one, and ``refs/heads/main`` of a repository this one does not own moves
    between runs. Pass ``revision=UPSTREAM_OBSERVATION_REF`` to ask the separate question of
    whether the observation is still current, which is a drift report, not a reproduction test.


    Callers that must survive a missing clone guard this with ``unittest.SkipTest``; the committed
    observation is the saved result and :func:`build_record` never calls this. Only ``git
    rev-parse``, ``git ls-tree``, ``git show`` and ``git grep`` are issued against a revision, so
    the sibling working tree is never consulted, nothing is written, and the ZARC-side read paths
    are not involved. Raises ``LookupError`` when the repository or ref cannot be resolved.
    """
    import subprocess

    root = _sibling_repo_path(repo)

    def run(*args: str) -> str:
        return subprocess.run(("git", "-C", str(root)) + args,
                              capture_output=True, text=True, encoding="utf-8").stdout

    target = revision or UPSTREAM_OBSERVATION_REVISION
    probe = run("rev-parse", "--verify", target)
    if not probe.strip() or len(probe.strip()) != 40:
        raise LookupError(f"no OAIF object store at {root} resolving {target}")
    rev = probe.strip()
    schema_consts = {}
    for name in run("ls-tree", "--name-only", "-r", f"{rev}:schemas").split():
        if not name.endswith(".schema.json"):
            continue
        try:
            document = json.loads(run("show", f"{rev}:schemas/{name}"))
        except ValueError:
            continue
        const = ((document.get("properties") or {}).get("format") or {}).get("const")
        if const:
            schema_consts[const] = "schemas/" + name
    hits = run("grep", "-h", "-o", "-E", '"format"[[:space:]]*:[[:space:]]*"oaif[^"]*"',
               rev, "--", "*.json", ":(exclude)tests")
    values = [m.group(1) for m in re.finditer(r'"(oaif[^"]*)"\s*$', hits, re.M)]
    formats = sorted({v for v in values if " " not in v})
    near_misses = sorted({v for v in values if " " in v})
    gates = json.loads(run("show", f"{rev}:governance/release-gates.json") or "{}")
    return {"revision": rev, "version": run("show", f"{rev}:VERSION").strip(),
            "gates": gates.get("gates", {}), "release_gate_format": gates.get("format"),
            "schema_consts": schema_consts, "document_format_tokens": formats,
            "document_format_near_misses": near_misses}



def _load_json(path: pathlib.Path):
    return A.loads(path.read_bytes().decode("utf-8"))


def vendor_rows() -> dict[str, dict]:
    manifest = _load_json(ROOT / "VENDOR-MANIFEST.json")
    return {row["path"]: row for row in manifest["files"]}


def schema_const(rel: str):
    """rel is the vendored path of the schema, e.g. schemas/baseline.schema.json."""
    document = _load_json(ROOT / rel)
    declared = (document.get("properties") or {}).get("format") or {}
    return declared.get("const"), document


def scan_census() -> dict:
    """Every distinct format token in the vendored tree, with its declaration sites.

    Instance tokens are the values carried by documents; schema-declared tokens are the
    consts the vendored schemas close their documents with. A token can appear in both
    sets (all instance tokens with a published schema do); the census records that.
    """
    rows = vendor_rows()
    instances: dict[str, list[dict]] = {}
    for rel in sorted(rows):
        if rel == "VENDOR-MANIFEST.json":
            continue
        target = ROOT / rel
        if target.suffix == ".json":
            document = _load_json(target)
            token = document.get("format") if isinstance(document, dict) else None
            if isinstance(token, str) and token.startswith("oaif"):
                instances.setdefault(token, []).append(
                    {"path": rel, "syntax": "json", "sha256_file": rows[rel]["sha256"],
                     "size": rows[rel]["size"]})
        elif target.suffix in (".yaml", ".yml"):
            match = YAML_FORMAT_RX.search(target.read_text(encoding="utf-8"))
            if match:
                instances.setdefault(match.group(1), []).append(
                    {"path": rel, "syntax": "yaml", "sha256_file": rows[rel]["sha256"],
                     "size": rows[rel]["size"]})
    schema_tokens: dict[str, str] = {}
    for name in sorted((ROOT / "schemas").glob("*.schema.json")):
        token, _document = schema_const("schemas/" + name.name)
        if isinstance(token, str):
            schema_tokens[token] = "schemas/" + name.name
    require(frozenset(instances) == EXPECTED_INSTANCE_TOKENS,
            "vendored instance format tokens moved away from the ten this record covers: "
            + repr(sorted(set(instances) ^ EXPECTED_INSTANCE_TOKENS)))
    only = frozenset(schema_tokens) - frozenset(instances)
    require(only == EXPECTED_SCHEMA_ONLY_TOKENS,
            "schema-declared tokens without instances moved: "
            + repr(sorted(only ^ EXPECTED_SCHEMA_ONLY_TOKENS)))
    tokens = []
    for token in sorted(instances):
        paths = instances[token]
        tokens.append({"token": token,
                       "declared_at": {"schema": schema_tokens.get(token),
                                       "instances": paths,
                                       "instance_count": len(paths),
                                       "json_instances": sum(1 for p in paths if p["syntax"] == "json"),
                                       "yaml_instances": sum(1 for p in paths if p["syntax"] == "yaml")}})
    schema_only = [{"token": token, "declared_at": {"schema": schema_tokens[token], "instances": []}}
                   for token in sorted(only)]
    return {"tokens": tokens, "schema_only_tokens": schema_only}


def project_property(declared: dict) -> dict:
    """The keywords both consumers' validators agree on, same rule as the vector set."""
    return {keyword: value for keyword, value in sorted(declared.items())
            if keyword in {"type", "const", "enum", "pattern"}}


def projection_for(token: str, schema_name: str | None) -> dict:
    if schema_name:
        _const, document = schema_const(schema_name)
        projection = {"type": document["type"],
                      "required": list(document["required"]),
                      "additionalProperties": document.get("additionalProperties"),
                      "properties": {name: project_property(declared) for name, declared
                                     in sorted((document.get("properties") or {}).items())}}
        limits = sorted(name for name, declared in (document.get("properties") or {}).items()
                        if not project_property(declared))
        return {"projection": projection, "projection_source": schema_name, "projection_limits": limits}
    # profiles and release-gates publish no JSON Schema in the candidate tree; the shape
    # is transcribed from the vendored instance itself and the record says so.
    rel = VENDORED_EXERCISE_PATHS[token]
    document = _load_json(ROOT / rel)
    properties = {}
    for name, value in sorted(document.items()):
        if name == "format":
            properties[name] = {"const": token}
        else:
            properties[name] = {"type": "object" if isinstance(value, dict)
                                else "array" if isinstance(value, list)
                                else "string" if isinstance(value, str)
                                else "boolean" if isinstance(value, bool)
                                else "integer" if isinstance(value, int) else "unknown"}
    return {"projection": {"type": "object", "required": sorted(document),
                           "additionalProperties": False, "properties": properties},
            "projection_source": "instance-shape:" + rel, "projection_limits": []}


# ---------------------------------------------------------------------------
# synthetic instance documents, authored in non-canonical key order
# ---------------------------------------------------------------------------

SYNTHETIC_DOCS: dict[str, list[tuple[str, object]]] = {
    "oaif/2.0.0": [
        ("description", "Synthetic interface exercising the oaif/2.0.0 token; debit debit."),
        ("version", "1.0.0"),
        ("members", {"speed": {"kind": "property", "type": "uint16", "access": "read"}}),
        ("id", "org.zarc.formattokens.interface"),
        ("format", "oaif/2.0.0"),
    ],
    "oaif.value/2.0.0": [
        ("value", {"kind": "scalar", "unit": "Cel", "magnitude": "21"}),
        ("member", "cabin_temperature"),
        ("type", "scalar"),
        ("format", "oaif.value/2.0.0"),
    ],
    "oaif.model-plan/2.0.0": [
        ("scope", "ONE_MEMBER_MODEL_REVIEW_ONLY"),
        ("technology", "vss"),
        ("member", "speed"),
        ("contract", {"id": "org.zarc.formattokens.plan", "version": "1.0.0"}),
        ("profile_version", "1.0.0"),
        ("profile", "vss_sensor_u32"),
        ("format", "oaif.model-plan/2.0.0"),
    ],
    "oaif.wire-plan/2.0.0": [
        ("scope", "ONE_MEMBER_REVIEW_ONLY"),
        ("technology", "json"),
        ("member", "speed"),
        ("contract", {"id": "org.zarc.formattokens.wire", "version": "1.0.0"}),
        ("profile_version", "1.0.0"),
        ("profile", "json_u32"),
        ("format", "oaif.wire-plan/2.0.0"),
    ],
    "oaif.composition/2.0.0": [
        ("description", "Synthetic composition exercising oaif.composition/2.0.0; dbits."),
        ("version", "1.0.0"),
        ("id", "org.zarc.formattokens.composition"),
        ("connections", [{"provider": "c1.speed", "consumer": "c2.speed",
                          "contract": "org.zarc.formattokens.wire"}]),
        ("components", {"c1": {"provides": ["speed"], "requires": []},
                        "c2": {"provides": [], "requires": ["speed"]}}),
        ("contracts", {"org.zarc.formattokens.wire":
                       {"id": "org.zarc.formattokens.wire", "version": "1.0.0"}}),
        ("format", "oaif.composition/2.0.0"),
    ],
    "oaif.binding/2.0.0": [
        ("technology_version", "RFC-8259"),
        ("technology", "json"),
        ("status", "review_only"),
        ("members", {"speed": {"target": "org.zarc.formattokens.wire", "classification": "exact",
                               "assumptions": [], "losses": [], "evidence_refs": []}}),
        ("version", "1.0.0"),
        ("id", "org.zarc.formattokens.binding"),
        ("contract", {"sha256": "0" * 64}),
        ("format", "oaif.binding/2.0.0"),
    ],
    "oaif.binding-catalog/2.0.0": [
        ("scope", "Synthetic two-row register exercising the catalog token rules only; "
                  "no row implies qualification."),
        ("entries", [
            {"id": "ZSYN-JSON", "name": "Synthetic JSON slice", "layer": "data",
             "regions": ["global"], "reference": "https://example.invalid/zsyn",
             "state": "EXECUTABLE_SLICE", "profile": "json_u32", "profile_version": "1.0.0",
             "scope": "synthetic uint32 scalar", "qualification": "local only",
             "exercise_kind": "WIRE"},
            {"id": "ZSYN-TARGET", "name": "Synthetic planned target", "layer": "data",
             "regions": ["global"], "reference": "https://example.invalid/zsyn2",
             "state": "PLANNED_NOT_TESTED", "profile": None, "profile_version": None,
             "scope": "synthetic placeholder", "qualification": "local only",
             "exercise_kind": None},
        ]),
        ("format", "oaif.binding-catalog/2.0.0"),
    ],
    "oaif.baseline/2.0.0": [
        ("counts", {"files": 1}),
        ("files", [{"path": "README.md", "sha256": "0" * 64, "size": 1}]),
        ("prior_ci_run", 50424937942),
        ("prior_ci_tests", 83),
        ("source_revision", "1" * 40),
        ("status", "FROZEN_REVIEW_CANDIDATE"),
        ("format", "oaif.baseline/2.0.0"),
    ],
    "oaif.profiles/2": [
        ("profiles", {"synthetic_review": {"required_facets": ["state"]},
                      "synthetic_run": {"required_facets": ["delivery", "timing"]}}),
        ("core", "implicit"),
        ("format", "oaif.profiles/2"),
    ],
    "oaif.release-gates/2": [
        ("gates", {"consumer_cutover": "NOT_AUTHORIZED",
                   "normative_admission": "NOT_APPROVED",
                   "release_authorization": "NOT_GRANTED"}),
        ("status", "FROZEN_REVIEW_CANDIDATE"),
        ("candidate_version", "2.0.0"),
        ("format", "oaif.release-gates/2"),
    ],
}


def _authored_text(token: str) -> tuple[dict, str]:
    document = dict(SYNTHETIC_DOCS[token])
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    canonical_order = sorted(document, key=lambda key: [ord(ch) for ch in key])
    require(list(document) != canonical_order,
            token + " authored order is already canonical")
    require('"format":"' + token + '"' in text, token)
    return document, text


def refusal_inputs(token: str, document: dict, text: str) -> list[dict]:
    canonical = A.canonical_bytes(document).decode("utf-8")
    const_text = text.replace('"format":"' + token + '"', '"format":"' + RETIRED_TOKEN + '"')
    return [
        {"id": "F-CONST", "kind": "refuse", "layer": "validate",
         "input_text": const_text, "expect_violation_member": "format",
         "title": "a stale format token fails the declared const of " + token},
        {"id": "F-DUP", "kind": "refuse", "layer": "read",
         "input_text": '{"d":1,"d":2,' + canonical[1:], "expect_refusal_needle": "duplicate member",
         "title": "a duplicate member name is refused on the read path of " + token},
        {"id": "F-RANGE", "kind": "refuse", "layer": "read",
         "input_text": '{"big":' + BIG_INT + "," + canonical[1:],
         "expect_refusal_needle": BIG_INT,
         "title": "a structural integer past +/- (2^53-1) is refused ahead of " + token},
        {"id": "F-CLOSED", "kind": "refuse", "layer": "validate",
         "input_text": canonical[:-1] + ',"zarc_extra":1}', "expect_violation_member": "zarc_extra",
         "title": "a key outside the closed top level is refused by " + token},
    ]


def build_fixture() -> dict:
    census = scan_census()
    rows = vendor_rows()
    blocks = []
    for entry in census["tokens"]:
        token = entry["token"]
        _const, schema_name = None, entry["declared_at"]["schema"]
        projection = projection_for(token, schema_name)
        document, text = _authored_text(token)
        canonical = A.canonical_bytes(document).decode("utf-8")
        blocks.append({
            "token": token,
            "id": "FT-" + re.sub(r"[^A-Za-z0-9]+", "-", token.replace("oaif.", "")).strip("-").upper(),
            "input_text": text + "\n",
            "key_order": list(document),
            "canonical_text": canonical,
            "digest": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "projection": projection["projection"],
            "projection_source": projection["projection_source"],
            "projection_limits": projection["projection_limits"],
            "refusals": refusal_inputs(token, document, text),
        })
    fixture = {
        "schema": FIXTURE_SCHEMA,
        "title": "Shared synthetic format-token exercises for the OAIF 2.0.0 candidate",
        "generated_by": "python -m engineering.tooling.verification.oaif_format_tokens --write",
        "authority": {"repository": "zarc-labs/OAIF", "commit": A.pin()["candidate_commit"],
                      "tree": A.pin()["candidate_tree"], "version": A.CANDIDATE_VERSION,
                      "status": A.STATUS},
        "steward": {"repository": CONSUMER, "path": FIXTURE_REL,
                    "census_source": "live scan of docs/upstream/oaif-2.0.0 at the pinned subset"},
        "consumer_copy": {"repository": COUNTERPART, "path": FIXTURE_REL,
                          "identity": "the file is copied byte-for-byte; a consumer proves identity "
                                      "by its own SHA-256 and never re-derives an expectation"},
        "digest_rule": "SHA-256 over the compact canonical UTF-8 JSON without the final LF "
                       "(specification/core.md:26).",
        "claim_limit": "Synthetic instance documents exercising the format vocabulary. These are "
                       "not upstream bytes and no row here certifies, qualifies or interoperates "
                       "with a real target.",
        "census": census,
        "schema_file_digests": {name: rows["schemas/" + name]["sha256"]
                                for name in sorted(p.name for p in (ROOT / "schemas").iterdir()
                                                   if p.name.endswith(".schema.json"))},
        "blocks": blocks,
        "counts": {"tokens_with_instances": len(blocks),
                   "schema_only_tokens": len(census["schema_only_tokens"]),
                   "exercises": sum(len(b["refusals"]) + 1 for b in blocks)},
    }
    return fixture


# ---------------------------------------------------------------------------
# live execution
# ---------------------------------------------------------------------------

def _zarc_validate(document: dict, projection: dict) -> list[str]:
    return V.top_level_violations(document, projection)


def run_zarc_exercises(fixture: dict) -> dict:
    """Execute every fixture leg through ZARC's own code and return per-token verdicts."""
    results = {}
    for block in fixture["blocks"]:
        token = block["token"]
        legs: list[dict] = []
        text = block["input_text"]
        try:
            parsed = A.loads(text)
        except Exception as exc:  # broad by design: the refusal is recorded, not the type
            parsed, legs = None, [{"id": block["id"], "kind": "parse", "status": "FAIL",
                                   "detail": str(exc)}]
        if parsed is not None:
            digest = A.document_digest(parsed)
            violations = _zarc_validate(parsed, block["projection"])
            authored_order = list(parsed)
            legs.append({"id": block["id"], "kind": "canonicalize", "status": "PASS" if all((
                digest == block["digest"],
                A.canonical_bytes(parsed).decode("utf-8") == block["canonical_text"],
                authored_order == block["key_order"],
                hashlib.sha256(A.canonical_bytes(parsed)).hexdigest() == digest,
            )) else "FAIL", "digest": digest})
            legs.append({"id": block["id"] + "-SCHEMA", "kind": "schema-pass",
                         "status": "PASS" if violations == [] else "FAIL",
                         "detail": violations or None})
        for refusal in block["refusals"]:
            status, detail = "FAIL", "no result"
            if refusal["layer"] == "read":
                try:
                    A.loads(refusal["input_text"])
                    detail = "accepted an input the read clause forbids"
                except Exception as exc:  # broad by design: the needle check below decides
                    message = str(exc)
                    if refusal["expect_refusal_needle"] in message:
                        status, detail = "PASS", message
                    else:
                        detail = "refused for a different reason: " + message
            else:
                mutated = A.loads(refusal["input_text"])
                violations = _zarc_validate(mutated, block["projection"])
                if violations and refusal["expect_violation_member"] in " ".join(violations):
                    status, detail = "PASS", violations[0]
                else:
                    detail = "expected a violation naming " + refusal["expect_violation_member"]
            legs.append({"id": token_refusal_id(token, refusal["id"]), "kind": "refuse",
                         "status": status, "detail": detail})
        results[token] = legs
    return results


def token_refusal_id(token: str, refusal_id: str) -> str:
    short = token.replace("oaif.", "").replace("/2.0.0", "").replace("/2", "").replace("/", "-")
    return "FT-" + short.upper() + "-" + refusal_id


def run_vendored_legs(fixture: dict) -> dict:
    """Parse and canonicalise the real vendored bytes for every instance token."""
    anchors = {row["path"]: row for row in _load_json(ANCHOR_SET)["rows"]}
    rows = vendor_rows()
    out = {}
    for block in fixture["blocks"]:
        token = block["token"]
        rel = VENDORED_EXERCISE_PATHS[token]
        document = S.load_source(ROOT / rel)
        digest = A.document_digest(document)
        manifest_row = rows[rel]
        status = digest and manifest_row["sha256"] == hashlib.sha256(
            (ROOT / rel).read_bytes()).hexdigest()
        detail = {"path": rel, "canonical_digest": digest,
                  "file_sha256": manifest_row["sha256"]}
        if token in ANCHORED_TOKENS:
            anchor = anchors.get(rel)
            detail["anchor_digest_matches"] = bool(anchor) and anchor["canonical_digest"] == digest
            status = bool(detail["anchor_digest_matches"])
        if token == "oaif.binding-catalog/2.0.0":
            states = {}
            planned_ok = True
            for entry in document["entries"]:
                states[entry["state"]] = states.get(entry["state"], 0) + 1
                if entry["state"] != "EXECUTABLE_SLICE" and not (
                        entry["exercise_kind"] is None and entry["profile"] is None):
                    planned_ok = False
            detail["states"] = states
            detail["planned_rows_null_kind_and_profile"] = planned_ok
            status = status and planned_ok
        out[token] = {"status": "PASS" if status else "FAIL", "detail": detail}
    return out


def run_vectors_leg() -> dict:
    """The independent-anchor row: ZARC's leg of the shared vector set, run live."""
    report = V.check()
    blob = hashlib.sha1(b"blob %d\0" % len(VECTORS_OUT.read_bytes())
                        + VECTORS_OUT.read_bytes()).hexdigest()
    return {"status": "PASS" if report["status"] == "PASS" else "FAIL",
            "vectors": report["vectors"], "problems": report["problems"],
            "fixture_git_blob": blob, "fixture_sha256": report["digest"]}


def serialise(document: dict) -> str:
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _best_class(classes: list[str]) -> str:
    """The headline class for a token. A measured disagreement leads; an inventory row
    (CARRIED_VERBATIM) never masks a leg that was not run."""
    for candidate in ("DISAGREE_MEASURED", "AGREE_MEASURED", "SINGLE_SIDE_MEASURED",
                      "AGREEMENT_NOT_INDEPENDENT", "NOT_RUN", "CARRIED_VERBATIM"):
        if candidate in classes:
            return candidate
    return "NOT_RUN"


def build_record(fixture: dict) -> dict:
    """Derive the coverage record from live runs. Nothing here is copied from prose."""
    census = fixture["census"]
    exercises = run_zarc_exercises(fixture)
    vendored = run_vendored_legs(fixture)
    vectors = run_vectors_leg()
    fixture_bytes = FIXTURE_OUT.read_bytes() if FIXTURE_OUT.exists() else serialise(fixture).encode("utf-8")
    rows: list[dict] = []
    for entry in census["tokens"]:
        token = entry["token"]
        block = next(b for b in fixture["blocks"] if b["token"] == token)
        synth = exercises[token]
        all_passed = all(leg["status"] == "PASS" for leg in synth)
        vend = vendored[token]
        exercises_rows = [{
            "id": "X-VENDORED-PARSE-CANONICALIZE", "kind": "canonicalize",
            "basis": "vendored-bytes", "path": VENDORED_EXERCISE_PATHS[token],
            "implementation": "engineering.integration.oaif_candidate.source.load_source + "
                              "engineering.tooling.verification.oaif_candidate_authority.document_digest",
            "evidence_class": "SINGLE_SIDE_MEASURED" if vend["status"] == "PASS" else "NOT_RUN",
            "status": vend["status"],
            "reason": None if vend["status"] == "PASS" else "vendored leg failed live: "
                      + json.dumps(vend["detail"], sort_keys=True),
            "evidence": vend["detail"],
            "note": "ZARC reaches the vendored candidate bytes; under Milestone A Studio holds "
                    "no vendored candidate tree, so the counterpart leg is NOT_RUN there. "
                    "The published golden-vector interface subset Studio does hold is carried "
                    "separately in Studio's record.",
        }, {
            "id": "X-SYNTHETIC-PARSE-CANONICALIZE", "kind": "canonicalize",
            "basis": "synthetic-fixture", "path": FIXTURE_REL,
            "implementation": "engineering.tooling.verification.oaif_candidate_authority.loads/"
                              "canonical_bytes (core.md:26 profile)",
            "evidence_class": "AGREEMENT_NOT_INDEPENDENT" if all_passed else "NOT_RUN",
            "status": "PASS" if all_passed else "FAIL",
            "reason": None if all_passed else "synthetic legs did not pass live",
            "evidence": {"digest": block["digest"]},
            "note": "Expectation authored by the steward's authority-derived generator; both "
                    "consumers measure their own implementation against it, so agreement is "
                    "real but not independent of the expectation's author.",
        }, {
            "id": "X-SYNTHETIC-SCHEMA-PASS", "kind": "schema-pass", "basis": "synthetic-fixture",
            "implementation": "engineering.tooling.verification.oaif_candidate_vectors."
                              "top_level_violations against the vendored projection",
            "evidence_class": "AGREEMENT_NOT_INDEPENDENT" if all_passed else "NOT_RUN",
            "status": "PASS" if all_passed else "FAIL",
            "reason": None if all_passed else "schema-pass leg did not pass live",
            "evidence": {"projection_source": block["projection_source"],
                         "projection_limits": block["projection_limits"]},
        }, {
            "id": "X-SYNTHETIC-REFUSALS", "kind": "refuse", "basis": "synthetic-fixture",
            "implementation": "core.md:24 read refusals + projection violations",
            "evidence_class": "AGREEMENT_NOT_INDEPENDENT" if all_passed else "NOT_RUN",
            "status": "PASS" if all_passed else "FAIL",
            "reason": None if all_passed else "refusal legs did not pass live",
            "evidence": {"leg_ids": [leg["id"] for leg in synth if leg["kind"] == "refuse"]},
        }]
        if token == "oaif/2.0.0" and vectors["status"] == "PASS":
            exercises_rows.append({
                "id": "X-VECTORS-UPSTREAM-ANCHOR", "kind": "parse", "basis": "shared-vector-set",
                "path": VECTORS_OUT.relative_to(REPO).as_posix(),
                "implementation": "engineering.tooling.verification.oaif_candidate_vectors.check",
                "evidence_class": "AGREE_MEASURED", "status": "PASS",
                "reason": None,
                "evidence": {"fixture_git_blob": vectors["fixture_git_blob"],
                             "anchor": "OAIF publishes this digest in examples/temperature."
                                       "binding.json /contract/sha256"},
                "note": "Both consumers execute C-01 against an expectation published upstream "
                        "before either consumer ran; each repository gates byte identity of the "
                        "shared set. Counterpart leg: " + COUNTERPART
                        + " tests/zarc-oaif-200-vectors.test.mjs.",
            })
        rows.append({
            "token": token, "declared_at": entry["declared_at"],
            "census_source": "live vendored scan",
            "token_class": _best_class([row["evidence_class"] for row in exercises_rows]),
            "exercises": exercises_rows,
        })
    for entry in census["schema_only_tokens"]:
        rows.append({
            "token": entry["token"], "declared_at": entry["declared_at"],
            "census_source": "live vendored scan", "token_class": "NOT_RUN",
            "exercises": [{
                "id": "X-CENSUS-INVENTORY", "kind": "reference-slice", "basis": "vendored-bytes",
                "path": entry["declared_at"]["schema"],
                "implementation": "schema const transcription only",
                "evidence_class": "CARRIED_VERBATIM", "status": "PASS", "reason": None,
                "evidence": {"sha256_file": fixture["schema_file_digests"][
                    pathlib.PurePosixPath(entry["declared_at"]["schema"]).name]},
            }, {
                "id": "X-NO-EXERCISE", "kind": "parse", "basis": "synthetic-fixture",
                "implementation": "not implemented in this wave",
                "evidence_class": "NOT_RUN", "status": "NOT_RUN",
                "reason": "no instance document for this token exists in the vendored subset and "
                          "this wave deliberately did not fabricate one; the schema const is "
                          "inventoried, not exercised",
            }],
        })
    by_class: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for row in rows:
        for exercise in row["exercises"]:
            by_class[exercise["evidence_class"]] = by_class.get(exercise["evidence_class"], 0) + 1
            by_kind[exercise["kind"]] = by_kind.get(exercise["kind"], 0) + 1
    record = {
        "schema": RECORD_SCHEMA, "consumer": CONSUMER, "counterpart": COUNTERPART,
        "generated": GENERATED,
        "generated_by": "python -m engineering.tooling.verification.oaif_format_tokens --write",
        "title": "OAIF 2.0.0 format-token coverage exercised by zarc-labs/ZARC consumer code",
        "authority": fixture["authority"],
        "fixture": {"path": FIXTURE_REL, "sha256": hashlib.sha256(fixture_bytes).hexdigest(),
                    "git_blob": hashlib.sha1(b"blob %d\0" % len(fixture_bytes)
                                             + fixture_bytes).hexdigest(),
                    "size": len(fixture_bytes)},
        "shared_vectors": {"path": VECTORS_OUT.relative_to(REPO).as_posix(),
                           "git_blob": vectors["fixture_git_blob"],
                           "sha256": vectors["fixture_sha256"],
                           "status": vectors["status"]},
        "evidence_vocabulary": list(EVIDENCE_VOCABULARY),
        "evidence_legend": dict(EVIDENCE_LEGEND),
        "claim_limit": "Representative coverage of the candidate format vocabulary measured with "
                       "ZARC consumer code and synthetic fixtures. No row certifies, qualifies or "
                       "claims interoperability with a real target; the vendored-bytes legs are "
                       "single-sided because only ZARC holds the bytes; the shared-anchor row is "
                       "the only agreement against an upstream-published expectation. Product "
                       "acceptance is NOT_RUN. The upstream_dialect_observation block is a "
                       "measurement of a mutable upstream ref recorded so a refusal can name a "
                       "foreign generation; it accepts none of those tokens and moves no pin.",
        "upstream_dialect_observation": upstream_dialect_observation(),
        "rows": rows,
        "counts": {"tokens": len(rows),
                   "instance_tokens": len(census["tokens"]),
                   "schema_only_tokens": len(census["schema_only_tokens"]),
                   "by_token_class": {cls: sum(1 for r in rows if r["token_class"] == cls)
                                      for cls in EVIDENCE_VOCABULARY if any(
                                          r["token_class"] == cls for r in rows)},
                   "by_exercise_class": by_class, "by_kind": by_kind},
    }
    return record


def write_all() -> dict:
    fixture = build_fixture()
    FIXTURE_OUT.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_OUT.write_text(serialise(fixture), encoding="utf-8", newline="\n")
    record = build_record(fixture)
    RECORD_OUT.parent.mkdir(parents=True, exist_ok=True)
    RECORD_OUT.write_text(serialise(record), encoding="utf-8", newline="\n")
    return {"fixture": {"path": FIXTURE_REL, "bytes": FIXTURE_OUT.stat().st_size},
            "record": {"path": RECORD_REL, "bytes": RECORD_OUT.stat().st_size},
            "counts": record["counts"],
            "upstream_dialect_observation": record["upstream_dialect_observation"]["counts"]}


def check_all() -> dict:
    fixture = build_fixture()
    problems: list[str] = []
    if FIXTURE_OUT.read_bytes().decode("utf-8") != serialise(fixture):
        problems.append("tests/fixtures/oaif-200/format-tokens.json differs from the derived set")
    record = build_record(fixture)
    if RECORD_OUT.read_bytes().decode("utf-8") != serialise(record):
        problems.append("the committed coverage record differs from a fresh live derivation")
    for row in record["rows"]:
        for exercise in row["exercises"]:
            if exercise["evidence_class"] not in EVIDENCE_VOCABULARY:
                problems.append(row["token"] + ": class outside the vocabulary")
            if exercise["evidence_class"] == "NOT_RUN" and not exercise.get("reason"):
                problems.append(row["token"] + ": NOT_RUN row without a reason")
    problems.extend(_check_upstream_observation(record))
    return {"status": "PASS" if not problems else "FAIL", "problems": problems,
            "counts": record["counts"]}


def _check_upstream_observation(record: dict) -> list[str]:
    """The 4.0.0 observation must stay an observation: recorded, classified, never accepted."""
    problems: list[str] = []
    block = record.get("upstream_dialect_observation")
    if not isinstance(block, dict):
        return ["the record carries no upstream_dialect_observation block"]
    if block.get("revision_is_a_pin") or block.get("zarc_authority_is_moved_by_this"):
        problems.append("the upstream observation claims pin or authority status")
    if block.get("evidence_class") != "SINGLE_SIDE_MEASURED":
        problems.append("the upstream observation is classified outside the honest one-sided "
                        "class: " + repr(block.get("evidence_class")))
    for row in block.get("tokens", []):
        if row["evidence_class"] not in EVIDENCE_VOCABULARY:
            problems.append(row["token"] + ": observation class outside the vocabulary")
        if row["accepted_by_zarc"]:
            problems.append(row["token"] + ": observation recorded as accepted")
    if block.get("counts", {}).get("tokens_accepted_by_zarc") != 0:
        problems.append("the upstream observation counts accepted tokens")
    if block.get("counts", {}).get("tokens_observed") != len(block.get("tokens", [])):
        problems.append("the upstream observation token count disagrees with its rows")
    observed = {row["token"] for row in block.get("tokens", [])}
    # An observed upstream token reaching anything ZARC actually reads would turn this record into
    # the acceptance it claims not to be. The retired token is the deliberate exception: the
    # refusal legs in build_fixture() exercise it precisely as the stale value it is.
    overlap = observed & (EXPECTED_INSTANCE_TOKENS | EXPECTED_SCHEMA_ONLY_TOKENS)
    if overlap:
        problems.append("the observed upstream set overlaps accepted candidate tokens: "
                        + ", ".join(sorted(overlap)))
    routed = block.get("routed_unpinned_dialects", {})
    for token, entry in routed.items():
        if entry.get("accepted_by_zarc"):
            problems.append(token + ": a routed dialect is recorded as accepted")
        # Every named refusal must trace to this measurement or to the retired-token record.
        if token not in observed | {RETIRED_TOKEN}:
            problems.append(token + ": routed by name with no measured basis in this record")
    if observed & (EXPECTED_INSTANCE_TOKENS | EXPECTED_SCHEMA_ONLY_TOKENS):
        problems.append("the observed upstream set overlaps a candidate token ZARC accepts")
    return problems


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.write:
        print(json.dumps(write_all(), indent=2, sort_keys=True))
        return 0
    report = check_all()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
