# SPDX-License-Identifier: Apache-2.0
"""Integration tests for the E02 draft OAIF consumer against the sibling OAIF
checkout's DRAFT contracts and review vectors (read-only, in-process).

These tests consume the OAIF review vectors and schema digests directly from
the sibling checkout resolved through ``OAIF_ROOT`` (default candidates
``../OAIF`` then ``../../OAIF`` relative to the repository root). Nothing is
fabricated and no network or install is used. Agreement with OAIF review vectors
demonstrates illustrative semantic consistency only, not independent
organizational review, normative admission or qualified-consumer status.

Retirement handling, recorded because a silent skip concealed it
---------------------------------------------------------------
OAIF 2.0.0 retires the surface asserted below: ``specifications/draft-*.md``,
``test-vectors/draft-*.json``, ``registry/draft-interfaces.json``,
``conformance/`` and ``candidates/0.1.0-candidate.1`` are gone and the
specification directory is singular. While ``_oaif_checkout_status`` could only
answer ``valid`` or ``incomplete``, a correct 2.0.0 checkout classified as
``incomplete``, so every test here skipped with a "checkout unavailable" reason
even though a valid checkout was present. A green suite therefore hid an inert
surface, and a skipped test is not a passed test.

Each legacy guarantee is now refused through :func:`legacy_surface_status`, which
returns one of five *measured* states and raises instead of reporting a refusal it
cannot evidence. :class:`LegacySurfaceAccountingTests` always runs -- it is never
skipped -- and fails if the refusal taxonomy, the recorded reasons or the
guarantee-coverage tables erode. :data:`LEGACY_GUARANTEE_COUNTERPARTS` names the
existing 2.0.0 evidence that genuinely carries a legacy obligation;
:data:`LEGACY_GUARANTEE_GAPS` records, as an open gap rather than a fiction, every
legacy obligation that no 2.0.0 test carries yet. Both tables must partition the
legacy classes exactly, which is what stops either list drifting.
"""
import hashlib
import importlib
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from engineering.integration.oaif_consumer import OaifConsumer
from engineering.integration.oaif_consumer.contracts import (
    CANDIDATE_CONSUMER_PACKAGE, CONSUMER_CUTOVER_ISSUE, ENVELOPE_CONTRACT,
    LEGACY_SPECIFICATION_DIRECTORY, OBSERVATION_CONTRACT, RETIRED_LEGACY_SURFACE,
    describe_checkout, resolve_oaif_root,
)
from engineering.integration.oaif_consumer import lifecycle, negotiation
from engineering.integration.oaif_consumer.observation import (
    admit_envelope, admit_observation,
)

OAIF_ROOT, OAIF_REASON = resolve_oaif_root()

# This suite exercises the preserved 0.1.x review surface, whose fixtures live at a
# historical OAIF revision that is deliberately not vendored. When a checkout IS
# present it must be the exact pinned revision: an older-but-ancestor tree would still
# satisfy a path-existence probe while returning stale content, so the guard compares
# commits rather than directory names. A wrong checkout fails loudly instead of
# producing green results from the wrong bytes.
LEGACY_PINNED_COMMIT = None
_pin_path = Path(__file__).resolve().parents[1] / "docs" / "oaif-review-pin.json"
if _pin_path.is_file():
    LEGACY_PINNED_COMMIT = json.loads(_pin_path.read_text(encoding="utf-8")).get("candidate_commit")

#: The OAIF generation ZARC is authorised to read, taken from the authority record itself. Read here
#: rather than imported from the classifier so the accounting cross-check below compares the shipped
#: predicate against an independent statement of the same expectation.
PINNED_GENERATION = "2.0.0"
_pin_record_path = (Path(__file__).resolve().parents[1] / "docs" / "governance" /
                    "oaif-2-0-0-candidate-pin.json")
if _pin_record_path.is_file():
    PINNED_GENERATION = (json.loads(_pin_record_path.read_text(encoding="utf-8"))
                         .get("candidate_version") or PINNED_GENERATION)

if OAIF_ROOT is not None and LEGACY_PINNED_COMMIT:
    from engineering.integration.oaif_consumer.contracts import _oaif_head_commit

    _observed = _oaif_head_commit(OAIF_ROOT)
    if _observed != LEGACY_PINNED_COMMIT:
        # Retained before the root is nulled, so the accounting can verify that a
        # "wrong revision" refusal really was a legacy-layout checkout and not some other
        # layout the classifier wrongly accepted.
        LEGACY_REJECTED_ROOT = OAIF_ROOT
        OAIF_REASON = (
            f"checkout at {OAIF_ROOT} is at {_observed!r}, not the pinned historical "
            f"revision {LEGACY_PINNED_COMMIT!r}"
        )
        OAIF_ROOT = None
        LEGACY_CHECKOUT_REJECTED = True
    else:
        LEGACY_CHECKOUT_REJECTED = False
        LEGACY_REJECTED_ROOT = None
else:
    LEGACY_CHECKOUT_REJECTED = False
    LEGACY_REJECTED_ROOT = None

# ---------------------------------------------------------------------------
# Five measured states, not one blanket skip.
# ---------------------------------------------------------------------------
SURFACE_LIVE = "live"
NOT_RUN_RETIRED_SURFACE = "retired-legacy-surface"
NOT_RUN_WRONG_REVISION = "wrong-pinned-revision"
NOT_RUN_NO_CHECKOUT = "no-checkout"
#: A candidate-layout checkout of a generation this repository has no authority to read. Distinct
#: from both "no checkout" (a directory is present) and "retired surface" (the presence of a
#: ``conformance/`` path in an unpinned tree says nothing about the pinned one). This is the state
#: whose absence made defect #1662 an import-time ``AssertionError``.
NOT_RUN_UNPINNED_GENERATION = "unpinned-generation"

#: The complete taxonomy. `_REFUSAL_REASONS` must cover every member except ``live``, which is the
#: one state that runs the DRAFT suite instead of refusing it.
LAYOUT_STATE_NAMES = (SURFACE_LIVE, NOT_RUN_RETIRED_SURFACE, NOT_RUN_WRONG_REVISION,
                      NOT_RUN_NO_CHECKOUT, NOT_RUN_UNPINNED_GENERATION)

# Where a 2.0.0 checkout would sit, scanned in the same precedence order that
# ``resolve_oaif_root`` uses, so the retirement claim is made about a real directory.
_CANDIDATE_SCAN = []
if os.environ.get("OAIF_ROOT"):
    _CANDIDATE_SCAN.append(Path(os.environ["OAIF_ROOT"]))
else:
    from engineering.integration.oaif_consumer.contracts import (  # noqa: E402
        DEFAULT_OAIF_ROOT_CANDIDATES, repository_root)

    _CANDIDATE_SCAN.extend(repository_root() / rel for rel in DEFAULT_OAIF_ROOT_CANDIDATES)

CANDIDATE_ROOT = None
UNPINNED_ROOT = None
for _relative in _CANDIDATE_SCAN:
    _evidence = describe_checkout(_relative)
    if _evidence["status"] == "oaif200" and CANDIDATE_ROOT is None:
        CANDIDATE_ROOT = Path(_evidence["path"])
    elif _evidence["status"] == "unpinned_generation" and UNPINNED_ROOT is None:
        UNPINNED_ROOT = Path(_evidence["path"])

NOT_RUN_MARK = "NOT_RUN"
NOT_RUN_TAIL = ("A skipped test is not a passed test; see "
                "docs/verification/release-plan.md (preserve skipped results) and "
                "docs/verification/dependency-host-qualification.md "
                "(review skips instead of reporting skipped coverage as a pass).")

RETIRED_SURFACE_REASON = (
    f"{NOT_RUN_MARK}: OAIF 2.0.0 retires the DRAFT surface asserted by this test "
    f"({', '.join(RETIRED_LEGACY_SURFACE)}). A 2.0.0 candidate checkout was found at "
    f"{CANDIDATE_ROOT}; it is not the surface below and consumer cutover is "
    f"NOT_AUTHORIZED ({CONSUMER_CUTOVER_ISSUE}); the 2.0.0 consumer path is "
    f"{CANDIDATE_CONSUMER_PACKAGE}. Coverage and open gaps are held by "
    f"LegacySurfaceAccountingTests. {NOT_RUN_TAIL}")
WRONG_REVISION_REASON = (
    f"{NOT_RUN_MARK}: a legacy-layout OAIF checkout is present but is not at the pinned "
    f"historical revision {LEGACY_PINNED_COMMIT}, so its DRAFT vectors may be stale: "
    f"{OAIF_REASON}. {NOT_RUN_TAIL}")
NO_CHECKOUT_REASON = (
    f"{NOT_RUN_MARK}: no OAIF checkout of any layout is reachable from this workspace, so "
    f"neither the preserved DRAFT surface nor the 2.0.0 candidate surface can be exercised "
    f"here. {OAIF_REASON}. {NOT_RUN_TAIL}")
UNPINNED_GENERATION_REASON = (
    f"{NOT_RUN_MARK}: an OAIF checkout exists at {UNPINNED_ROOT} in the candidate layout, but it "
    f"attests to a generation ZARC does not pin (pinned {PINNED_GENERATION!r}). The DRAFT surface "
    f"below is not what that tree carries either, and reading its bytes as authority is an owner "
    f"decision: consumer cutover is NOT_AUTHORIZED ({CONSUMER_CUTOVER_ISSUE}). {NOT_RUN_TAIL}")

_REFUSAL_REASONS = {
    NOT_RUN_RETIRED_SURFACE: RETIRED_SURFACE_REASON,
    NOT_RUN_WRONG_REVISION: WRONG_REVISION_REASON,
    NOT_RUN_NO_CHECKOUT: NO_CHECKOUT_REASON,
    NOT_RUN_UNPINNED_GENERATION: UNPINNED_GENERATION_REASON,
}


def legacy_surface_status() -> str:
    """Return which of the five legacy-surface states this workspace is measured in.

    Raises ``AssertionError`` rather than reporting a refusal it cannot evidence, so
    a guarantee can never decay into a benign-looking skip.
    """
    if OAIF_ROOT is not None:
        evidence = describe_checkout(OAIF_ROOT)
        if evidence["status"] != "legacy":
            raise AssertionError(
                f"resolve_oaif_root returned {OAIF_ROOT}, which classifies as "
                f"{evidence['status']!r}, not 'legacy'; the layout predicate is wrong")
        if not (OAIF_ROOT / LEGACY_SPECIFICATION_DIRECTORY).is_dir():
            raise AssertionError(
                f"resolve_oaif_root returned {OAIF_ROOT}, which carries no "
                f"{LEGACY_SPECIFICATION_DIRECTORY}/ directory")
        if LEGACY_CHECKOUT_REJECTED:
            raise AssertionError("the revision guard rejected a checkout that this "
                                 "function is reporting as live")
        return SURFACE_LIVE
    if LEGACY_CHECKOUT_REJECTED:
        # A legacy-layout checkout exists at the wrong commit; claiming "no checkout"
        # or "retired surface" would both be false here.
        return NOT_RUN_WRONG_REVISION
    if CANDIDATE_ROOT is not None:
        evidence = describe_checkout(CANDIDATE_ROOT)
        if evidence["status"] != "oaif200":
            raise AssertionError(f"a 2.0.0 candidate checkout was resolved but classifies "
                                 f"as {evidence['status']!r}")
        if evidence["resolves_for_draft_surface"]:
            raise AssertionError("the retirement path must not resolve for the DRAFT surface")
        survivors = [name for name in RETIRED_LEGACY_SURFACE if name in evidence["retired_paths"]]
        if survivors:
            raise AssertionError(f"the legacy surface is reported retired yet these paths "
                                 f"still exist in {CANDIDATE_ROOT}: {', '.join(survivors)}")
        if not evidence["candidate_specification_count"]:
            raise AssertionError(f"{CANDIDATE_ROOT} classifies as oaif200 but holds no "
                                 "specification/*.md documents")
        return NOT_RUN_RETIRED_SURFACE
    if UNPINNED_ROOT is not None:
        # The #1662 path. A candidate-layout checkout of a generation ZARC does not pin is neither
        # "no checkout" nor evidence about the pinned 2.0.0 layout, so no assertion about retired
        # paths may be evaluated against it -- the presence of conformance/ there is a fact about a
        # release this repository has not adopted.
        evidence = describe_checkout(UNPINNED_ROOT)
        if evidence["status"] != "unpinned_generation":
            raise AssertionError(f"an unpinned-generation root was scanned but classifies as "
                                 f"{evidence['status']!r}")
        if evidence["resolves_for_draft_surface"]:
            raise AssertionError("an unpinned generation must not resolve for the DRAFT surface")
        if evidence["observed_version"] == PINNED_GENERATION:
            raise AssertionError("a checkout attesting the pinned generation is not unpinned")
        if not OAIF_REASON or "unpinned" not in str(OAIF_REASON).lower():
            raise AssertionError(f"resolve_oaif_root must name the generation gate for "
                                 f"{UNPINNED_ROOT}, got {OAIF_REASON!r}")
        return NOT_RUN_UNPINNED_GENERATION
    if not OAIF_REASON or "OAIF checkout" not in str(OAIF_REASON):
        raise AssertionError(f"no checkout of any layout resolved, but the measured reason "
                             f"is unexpected: {OAIF_REASON!r}")
    return NOT_RUN_NO_CHECKOUT


LEGACY_SURFACE = legacy_surface_status()


def requires_legacy_surface(case):
    """Refuse the legacy assertions with the measured state's reason, or run them."""
    reason = _REFUSAL_REASONS.get(LEGACY_SURFACE)
    return case if reason is None else unittest.skip(reason)(case)


if OAIF_ROOT is None and OAIF_REASON:
    OAIF_REASON = (
        f"{OAIF_REASON}; the preserved 0.1.x surface needs an explicit checkout at the "
        f"pinned historical revision {LEGACY_PINNED_COMMIT}"
    )


def _vectors(name):
    return json.loads((OAIF_ROOT / "test-vectors" / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Where each legacy obligation went. Judged against the evidence that exists at this
# revision; nothing here is aspirational. A counterpart entry is only permitted when
# the named class exists, collects at least one test and exercises real 2.0.0 bytes.
# ---------------------------------------------------------------------------
# class name -> what carries the obligation, and what demonstrably does not.
LEGACY_GUARANTEE_COUNTERPARTS = {
    "SurfaceProvenanceTests": {
        "counterparts": (
            ("tests.test_oaif_candidate_authority", "OaifCandidateAuthorityTest"),
            ("tests.test_oaif_vendor_subset", "SubsetVerificationTests"),
        ),
        "carries": ("the digest-provenance obligation now runs against the vendored 2.0.0 "
                    "bytes: every schema digest is compared to the value published upstream, "
                    "the integrity record's blob/sha/size identity is reproduced, and the "
                    "committed subset verifies offline"),
        "does_not_carry": "the DRAFT registry_entries and per-contract vector_count claims",
    },
    "CandidateComparisonTests": {
        "counterparts": (
            ("tests.test_oaif_candidate_authority", "OaifCandidateAuthorityTest"),
            ("tests.test_oaif_vendor_subset", "TamperTests"),
        ),
        "carries": ("the read-only comparison obligation: upstream counts are carried verbatim "
                    "and not relabelled, no gate is reported as passed by this consumer, and a "
                    "single changed byte names the file"),
        "does_not_carry": "comparison against candidates/0.1.0-candidate.1, which 2.0.0 "
                          "no longer ships",
    },
}

# Legacy obligations with NO 2.0.0 counterpart. Recorded as an open gap rather than mapped
# onto a test that does not actually assert them. Each entry says what would close it, so
# the gap is actionable instead of decorative.
LEGACY_GUARANTEE_GAPS = {
    "ObservationVectorTests": (
        "No 2.0.0 counterpart asserts observation or envelope admission against "
        "upstream-published expected verdicts. 2.0.0 ships no test-vectors/ directory; the "
        "anchor set at src/engineering/integration/oaif_candidate/vectors/"
        "oaif200-anchor-set.json carries a file digest, a canonical digest and a load outcome "
        "for 31 examples, but publishes no expected admission decision per case. Closes when a "
        "2.0.0 admission-verdict corpus is vendored and asserted."),
    "StatefulVectorTests": (
        "No 2.0.0 counterpart covers clock-quality, record-sequence, service-lifecycle or "
        "compatibility semantics from upstream bytes. tests/test_e02_oaif_consumer.py exercises "
        "these rules against ZARC-authored fixtures, which is self-consistency, not agreement "
        "with OAIF. Closes when 2.0.0 publishes stateful vectors ZARC can read."),
    "NegotiatedAdmissionVectorTests": (
        "No 2.0.0 counterpart exercises negotiated admission, and registry-bound admission has "
        "no 2.0.0 equivalent because registry/draft-interfaces.json is retired. Closes with a "
        "2.0.0 admission corpus plus the resolution surface that replaces registry/."),
    "ConsumerAgainstDraftProfileTests": (
        "No 2.0.0 counterpart drives ZARC consumer negotiation against real candidate bytes: "
        "engineering.integration.oaif_candidate carries source reading and canonicalization "
        "only, and consumer cutover is NOT_AUTHORIZED. Closes at cutover."),
}


# The 2.0.0 evidence that exists at this revision. A counterpart may only be drawn from
# here; pointing a retired DRAFT obligation at an unrelated passing test would otherwise
# satisfy the structural checks while asserting nothing about the obligation.
SANCTIONED_200_EVIDENCE_MODULES = frozenset({
    "tests.test_oaif200_canonical_anchors",
    "tests.test_oaif_candidate_authority",
    "tests.test_oaif_vendor_subset",
    "tests.test_oaif_200_cross_product_e2e",
})


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def legacy_guarantee_classes():
    """Every TestCase class in this module that the legacy refusal gate governs."""
    refusals = set(_REFUSAL_REASONS.values())
    return {name: obj for name, obj in globals().items()
            if isinstance(obj, type) and issubclass(obj, unittest.TestCase)
            and name not in ("LegacySurfaceAccountingTests", "CheckoutLayoutPredicateTests")
            and getattr(obj, "__unittest_skip__", False)
            and getattr(obj, "__unittest_skip_why__", "") in refusals}


def raw_layout_facts(path):
    """Directory and generation facts read straight from the filesystem with plain pathlib.

    Deliberately independent of ``_oaif_checkout_status`` and of the module constants that
    feed it: if the classifier or its constants are edited into a wrong answer, this probe
    still reports what is on disk and the cross-check below fails. Without that separation
    the accounting only compares the classifier's output to itself, which a mutated
    classifier satisfies. The generation is read from the checkout's own bytes, because a
    layout probe alone reports 2.0.0 and the current upstream main as the same directory.
    """
    p = Path(path)
    version = None
    source = None
    gates = p / "governance" / "release-gates.json"
    if gates.is_file():
        try:
            value = json.loads(gates.read_text(encoding="utf-8")).get("candidate_version")
        except (OSError, ValueError):
            value = None
        if isinstance(value, str) and value.strip():
            version, source = value.strip(), "governance/release-gates.json"
    if version is None and (p / "VERSION").is_file():
        try:
            value = (p / "VERSION").read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if value:
            version, source = value, "VERSION"
    return {"is_dir": p.is_dir(), "schemas": (p / "schemas").is_dir(),
            "specifications": (p / "specifications").is_dir(),
            "specification": (p / "specification").is_dir(),
            "version": version, "version_source": source,
            "pinned_version": PINNED_GENERATION}


def expected_status_from_raw_facts(facts):
    """The layout verdict implied by the raw facts, written independently."""
    if not facts["is_dir"]:
        return "absent"
    if not facts["schemas"]:
        return "incomplete"
    if facts["specifications"]:
        return "legacy"
    if not facts["specification"]:
        return "incomplete"
    if facts["version"] is None:
        # Candidate layout, generation unstated: the classifier may not guess.
        return "incomplete"
    return "oaif200" if facts["version"] == facts["pinned_version"] else "unpinned_generation"


@requires_legacy_surface
class SurfaceProvenanceTests(unittest.TestCase):
    def test_surface_available_with_digests(self):
        consumer = OaifConsumer()
        surface = consumer.surface
        self.assertEqual(surface["status"], "AVAILABLE")
        # Git may use SHA-1 (40 hex) or SHA-256 (64 hex) object names.
        self.assertTrue(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})",
                                     surface["oaif_commit"]),
                        f"unexpected oaif_commit: {surface['oaif_commit']!r}")
        for contract, files in surface["contracts"].items():
            for role, described in files.items():
                self.assertTrue(described["exists"], f"{contract}:{role}")
                self.assertTrue(re.fullmatch(r"[a-f0-9]{64}", described["sha256"]))
        self.assertEqual(surface["contracts"][OBSERVATION_CONTRACT]["vectors"]["vector_count"], 38)
        self.assertEqual(surface["contracts"][ENVELOPE_CONTRACT]["vectors"]["vector_count"], 10)
        self.assertEqual(surface["contracts"]["draft.oaif.negotiated-admission/1"]["vectors"]["vector_count"], 5)
        self.assertEqual(surface["stateful"]["status"], "AVAILABLE")
        ids = {entry["id"] for entry in surface["registry_entries"]}
        self.assertIn(OBSERVATION_CONTRACT, ids)
        self.assertIn(ENVELOPE_CONTRACT, ids)

    def test_review_report_is_marked_draft(self):
        review = OaifConsumer().review()
        record = review["record"]
        self.assertEqual(record["schema"], "zarc.oaif-draft-consumer-report/1")
        self.assertIs(record["normative_admission"], False)
        self.assertIs(record["qualified_consumer"], False)
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["network"], "NOT_USED")
        self.assertIn("PENDING", record["normative_approval"])
        self.assertTrue(record["payload"]["endpoint_declared"])
        self.assertEqual(record["payload"]["candidate_comparison"]["status"], "COMPARED")


@requires_legacy_surface
class ObservationVectorTests(unittest.TestCase):
    def test_observation_vectors_agree(self):
        fixture = _vectors("draft-observation-v1.json")
        checked = 0
        for vector in fixture["vectors"]:
            self.assertEqual(admit_observation(vector["record"]), vector["expected"],
                             vector["id"])
            checked += 1
        self.assertEqual(checked, 38)

    def test_envelope_vectors_agree(self):
        fixture = _vectors("draft-observation-envelope-v1.json")
        checked = 0
        for vector in fixture["vectors"]:
            self.assertEqual(admit_envelope(vector["record"]), vector["expected"],
                             vector["id"])
            checked += 1
        self.assertEqual(checked, 10)


@requires_legacy_surface
class StatefulVectorTests(unittest.TestCase):
    def test_clock_quality_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["clock"]:
            domain, epoch, local, reference, base, source, drift, accuracy, holdover = vector["anchor"]
            clock = lifecycle.new_anchor(domain, epoch, local, reference, base,
                                         source, drift, accuracy, holdover)
            for step in vector["steps"]:
                clock, outcome = lifecycle.project_reading(
                    clock, step["input"][0],
                    *(step["input"][1:2]))
                quality, timestamp, uncertainty = outcome
                self.assertEqual([quality, timestamp, uncertainty], step["expected"],
                                 vector["id"])

    def test_record_sequence_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        base = _vectors("draft-observation-v1.json")["vectors"][0]["record"]
        for vector in fixture["sequence"]:
            scope = lifecycle.begin_scope(base["producer"], base["epoch"],
                                          base["clock_domain"])
            for step in vector["steps"]:
                scope, status = lifecycle.observe_sequence(scope, {**base, **step["changes"]})
                self.assertEqual(status, step["expected"], vector["id"])

    def test_service_lifecycle_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["service"]:
            states = lifecycle.service_registry(vector["dependencies"])
            for step in vector["steps"]:
                service, target, preconditions, elapsed, deadline = step["input"]
                states, status = lifecycle.transition(
                    vector["dependencies"], states, service, target,
                    preconditions, elapsed, deadline)
                self.assertEqual(status, step["expected"], vector["id"])
                self.assertEqual(states, step["states"], vector["id"])

    def test_compatibility_vectors_agree(self):
        fixture = _vectors("draft-stateful-v1.json")
        for vector in fixture["compatibility"]:
            status, selection = negotiation.negotiate_compatibility(vector["left"],
                                                                    vector["right"])
            expected = vector["expected"]
            if expected[0] == "OK":
                self.assertEqual(status, "OK", vector["id"])
                self.assertEqual(selection, expected[1], vector["id"])
            else:
                self.assertEqual(status, expected[0], vector["id"])
                self.assertIsNone(selection, vector["id"])


@requires_legacy_surface
class NegotiatedAdmissionVectorTests(unittest.TestCase):
    def test_vectors_agree(self):
        fixture = _vectors("draft-negotiated-admission-v1.json")
        for vector in fixture["vectors"]:
            registry = {(vector["left"]["contract"], "1.0.0"): fixture["digest"]}
            status, context = negotiation.negotiate_admission(vector["left"],
                                                              vector["right"], registry)
            self.assertEqual(status, vector["expected"], vector["id"])
            if context is not None:
                self.assertEqual(context.revision, "1.0.0")
                self.assertEqual(context.representation, "parsed-json")

    def test_registry_bound_admission(self):
        digest = hashlib.sha256((OAIF_ROOT / "specifications" /
                                 "draft-observation-envelope-profile.md").read_bytes()).hexdigest()
        row = {"revision": "1.0.0", "digest": digest,
               "representations": ["parsed-json"], "offered": [], "required": []}
        endpoint = {"contract": ENVELOPE_CONTRACT, "revisions": [row]}
        registry = {(ENVELOPE_CONTRACT, "1.0.0"): digest}
        status, context = negotiation.negotiate_admission(endpoint, endpoint, registry)
        self.assertEqual(status, "OK")
        record = _vectors("draft-observation-envelope-v1.json")["vectors"][0]["record"]
        self.assertEqual(negotiation.admit_with_context(context, record, registry), "OK")
        self.assertEqual(negotiation.admit_with_context(
            context, dict(record, revision="2.0.0"), registry), "INVALID")
        self.assertEqual(negotiation.admit_with_context(context, record, {}),
                         "INCOMPATIBLE")


@requires_legacy_surface
class CandidateComparisonTests(unittest.TestCase):
    def test_mit_candidate_compared_read_only(self):
        comparison = OaifConsumer().compare_candidate()
        self.assertEqual(comparison["status"], "COMPARED")
        self.assertEqual(comparison["candidate_version"], "0.1.0-candidate.1")
        self.assertEqual(comparison["candidate_status"], "REVIEW_CANDIDATE")
        self.assertIs(comparison["candidate_normative_admission"], False)
        self.assertTrue(all(entry["license"] == "MIT"
                            for entry in comparison["contracts"]))
        self.assertTrue(all(entry["delivery_digest_matches"]
                            for entry in comparison["contracts"]))
        self.assertIn("NEITHER_CARRIES_NORMATIVE_ADMISSION",
                      comparison["relationship"])
        self.assertIn("PENDING", comparison["normative_approval"])
        self.assertIn(OBSERVATION_CONTRACT, comparison["draft_surface_contracts"])


@requires_legacy_surface
class ConsumerAgainstDraftProfileTests(unittest.TestCase):
    def test_consumer_negotiates_against_its_own_draft_surface(self):
        consumer = OaifConsumer()
        endpoint, reason = consumer.declare_endpoint()
        self.assertIsNone(reason)
        # A peer declaring the same schema digest and representation negotiates OK.
        status = consumer.negotiate_with_peer(endpoint)["record"]["payload"]["status"]
        self.assertEqual(status, "OK")
        # A peer with a mismatched digest is INCOMPATIBLE, never fabricated OK.
        mismatched = {"contract": endpoint["contract"], "revisions": [{
            "revision": "1.0.0", "digest": "f" * 64,
            "representations": ["parsed-json"], "offered": [], "required": []}]}
        self.assertEqual(
            consumer.negotiate_with_peer(mismatched)["record"]["payload"]["status"],
            "INCOMPATIBLE")


class CheckoutLayoutPredicateTests(unittest.TestCase):
    """Always runs. Exercises the five-state classifier directly, on synthetic layouts.

    The real workspace can only demonstrate one state at a time, so an assertion set that
    depended on it would go green under several wrong classifiers. These cases build each
    layout in a temporary directory and demand the exact verdict, including the
    falsifiability probes: ``specification/`` without ``schemas/`` is ``incomplete``, an
    empty directory is ``incomplete``, not ``oaif200``, and a candidate-layout tree that
    attests a foreign generation is never the pinned one.
    """

    def _mk(self, root, *subdirs, files=(), documents=None):
        d = root
        for sub in subdirs:
            (d / sub).mkdir(parents=True, exist_ok=True)
        for name in files:
            target = d / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
        for name, body in (documents or {}).items():
            target = d / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
        return d

    def test_all_five_states_are_distinguished(self):
        from engineering.integration.oaif_consumer.contracts import _oaif_checkout_status

        pinned = json.dumps({"candidate_version": PINNED_GENERATION})
        foreign = json.dumps({"candidate_version": "9.9.9-not-the-pinned-generation"})
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            legacy = self._mk(root / "legacy", "schemas", "specifications",
                              files=["specifications/draft-observation-profile.md"])
            cand = self._mk(root / "cand", "schemas", "specification",
                            files=["specification/overview.md"],
                            documents={"governance/release-gates.json": pinned})
            foreign_gen = self._mk(root / "foreign", "schemas", "specification",
                                   "conformance",
                                   files=["specification/core.md",
                                          "conformance/manifest.json"],
                                   documents={"governance/release-gates.json": foreign})
            version_only = self._mk(root / "version_only", "schemas", "specification",
                                    files=["specification/core.md"],
                                    documents={"VERSION": "9.9.9\n"})
            mute = self._mk(root / "mute", "schemas", "specification",
                            files=["specification/core.md"])
            broken_gates = self._mk(root / "broken_gates", "schemas", "specification",
                                    files=["specification/core.md"],
                                    documents={"governance/release-gates.json": "{not json"})
            incomplete = self._mk(root / "incomplete", "schemas")
            absent = root / "absent"
            spec_only = self._mk(root / "spec_only", "specification",
                                 files=["specification/overview.md"])
            empty = root / "empty"
            empty.mkdir()
            cases = (("legacy layout", legacy, "legacy"),
                     ("2.0.0 layout", cand, "oaif200"),
                     ("candidate layout, foreign generation", foreign_gen, "unpinned_generation"),
                     ("VERSION fallback, foreign generation", version_only, "unpinned_generation"),
                     ("candidate layout, unstated generation", mute, "incomplete"),
                     ("candidate layout, unreadable gate record", broken_gates, "incomplete"),
                     ("schemas only", incomplete, "incomplete"),
                     ("nothing at all", absent, "absent"),
                     ("specification/ without schemas/", spec_only, "incomplete"),
                     ("empty directory", empty, "incomplete"))
            for label, path, want in cases:
                with self.subTest(case=label):
                    self.assertEqual(_oaif_checkout_status(path), want)
                    # independent confirmation that the verdict matches the raw facts
                    self.assertEqual(expected_status_from_raw_facts(raw_layout_facts(path)), want)

    def test_a_foreign_generation_is_never_resolved_as_the_pinned_one(self):
        # The #1662 mechanism, reproduced on a synthetic tree: a candidate-layout checkout that
        # publishes conformance/ again was previously indistinguishable from the pinned 2.0.0
        # layout, and the DRAFT suite asserted its paths against the 2.0.0 retirement claim.
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            foreign = self._mk(root / "foreign", "schemas", "specification", "conformance",
                               files=["specification/core.md", "conformance/manifest.json"],
                               documents={"governance/release-gates.json":
                                          json.dumps({"candidate_version": "9.9.9"})})
            path, reason = resolve_oaif_root(str(foreign))
            self.assertIsNone(path, "an unpinned generation must not resolve for this module")
            for needle in ("unpinned", "9.9.9", "NOT_AUTHORIZED", "oaif_candidate"):
                self.assertIn(needle, reason, f"the refusal must name {needle!r}: {reason}")
            described = describe_checkout(foreign)
            self.assertEqual(described["status"], "unpinned_generation", described)
            self.assertEqual(described["observed_version"], "9.9.9", described)
            self.assertEqual(described["pinned_candidate_version"], PINNED_GENERATION, described)
            self.assertFalse(described["resolves_for_draft_surface"], described)
            # The pinned layout's own retirement claim is untouched by the foreign tree: conformance/
            # existing *there* is a fact about a release ZARC has not adopted.
            self.assertIn("conformance", described["retired_paths"], described)

    def test_the_pinned_generation_still_carries_the_retirement_assertions(self):
        # Both directions of the split: widening the classifier must not retire the guarantee that a
        # checkout attesting the pinned generation has the DRAFT surface actually gone.
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            pinned = self._mk(root / "pinned", "schemas", "specification", "conformance",
                              files=["specification/core.md", "conformance/manifest.json"],
                              documents={"governance/release-gates.json":
                                         json.dumps({"candidate_version": PINNED_GENERATION})})
            described = describe_checkout(pinned)
            self.assertEqual(described["status"], "oaif200", described)
            self.assertIn("conformance", described["retired_paths"], described)
            resolved, reason = resolve_oaif_root(str(pinned))
            self.assertIsNone(resolved)
            for needle in ("2.0.0 candidate checkout", "NOT_AUTHORIZED", "#60", "oaif_candidate"):
                self.assertIn(needle, reason, f"the retirement reason must name {needle!r}")

    def test_only_the_legacy_layout_resolves_for_this_module(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            legacy = self._mk(root / "legacy", "schemas", "specifications")
            cand = self._mk(root / "cand", "schemas", "specification",
                            files=["specification/overview.md"],
                            documents={"governance/release-gates.json":
                                       json.dumps({"candidate_version": PINNED_GENERATION})})
            lp, lreason = resolve_oaif_root(str(legacy))
            self.assertEqual(lp, legacy.resolve(), f"the legacy layout must resolve: {lreason}")
            self.assertIsNone(lreason)
            cp, creason = resolve_oaif_root(str(cand))
            self.assertIsNone(cp, "a 2.0.0 checkout must NOT satisfy the DRAFT consumer")
            for needle in ("2.0.0 candidate checkout", "NOT_AUTHORIZED", "#60", "oaif_candidate"):
                self.assertIn(needle, creason, f"the retirement reason must name {needle!r}")

    def test_describe_checkout_counts_what_survives(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            legacy = self._mk(root / "legacy", "schemas", "specifications", "test-vectors",
                              files=["specifications/draft-a.md", "specifications/draft-b.md",
                                     "specifications/other.md",
                                     "test-vectors/draft-observation-v1.json"])
            described = describe_checkout(legacy)
            self.assertEqual(described["status"], "legacy")
            self.assertTrue(described["resolves_for_draft_surface"])
            self.assertEqual(described["legacy_specification_count"], 2)
            self.assertEqual(described["candidate_specification_count"], 0)
            self.assertEqual(described["retired_paths"],
                             ["specifications", "test-vectors"], described["retired_paths"])
            cand = self._mk(root / "cand", "schemas", "specification",
                            files=["specification/a.md", "specification/b.md",
                                   "specification/c.md"],
                            documents={"governance/release-gates.json":
                                       json.dumps({"candidate_version": PINNED_GENERATION})})
            cd = describe_checkout(cand)
            self.assertEqual(cd["status"], "oaif200")
            self.assertFalse(cd["resolves_for_draft_surface"])
            self.assertEqual(cd["retired_paths"], [])
            self.assertEqual(cd["candidate_specification_count"], 3)
            self.assertEqual(describe_checkout(root / "nowhere")["retired_paths"], [])


class LegacySurfaceAccountingTests(unittest.TestCase):
    """Always runs. Turns the refusal to execute the DRAFT suite into a checked claim.

    The individual legacy tests above cannot assert anything without their fixtures, so
    they are skipped -- but this class is never skipped. It fails when the recorded state
    disagrees with the filesystem, when a skip reason loses its NOT_RUN marking, or when
    either coverage table drifts. Green here means the refusal was measured, not assumed.
    """

    def test_the_state_is_one_of_the_five_measured_values(self):
        self.assertIn(LEGACY_SURFACE, (SURFACE_LIVE, NOT_RUN_RETIRED_SURFACE,
                                       NOT_RUN_WRONG_REVISION, NOT_RUN_NO_CHECKOUT,
                                       NOT_RUN_UNPINNED_GENERATION))
        self.assertEqual(len(_REFUSAL_REASONS), 4, "every non-live state needs its own reason")
        self.assertEqual(sorted(_REFUSAL_REASONS), sorted(
            state for state in LAYOUT_STATE_NAMES if state != SURFACE_LIVE))

    def test_reported_verdicts_match_raw_facts_for_every_scanned_location(self):
        # Cross-checks the shipped classifier against literal directory names, so editing
        # _oaif_checkout_status or its directory constants cannot pass this suite.
        for location in _CANDIDATE_SCAN:
            facts = raw_layout_facts(location)
            with self.subTest(location=str(location)):
                self.assertEqual(describe_checkout(location)["status"],
                                 expected_status_from_raw_facts(facts),
                                 f"{facts} does not support the reported verdict")
        if CANDIDATE_ROOT is not None:
            self.assertEqual(describe_checkout(CANDIDATE_ROOT)["status"], "oaif200")
        if UNPINNED_ROOT is not None:
            evidence = describe_checkout(UNPINNED_ROOT)
            self.assertEqual(evidence["status"], "unpinned_generation", evidence)
            self.assertNotEqual(evidence["observed_version"], PINNED_GENERATION, evidence)
        if OAIF_ROOT is not None:
            self.assertEqual(describe_checkout(OAIF_ROOT)["status"], "legacy")

    def test_the_state_agrees_with_what_is_actually_on_disk(self):
        if LEGACY_SURFACE == SURFACE_LIVE:
            facts = raw_layout_facts(OAIF_ROOT)
            self.assertTrue(facts["specifications"],
                            f"'live' requires specifications/ on disk, got {facts}")
            self.assertFalse(LEGACY_CHECKOUT_REJECTED)
        elif LEGACY_SURFACE == NOT_RUN_RETIRED_SURFACE:
            facts = raw_layout_facts(CANDIDATE_ROOT)
            self.assertTrue(facts["schemas"] and facts["specification"],
                            f"'retired' requires schemas/ + specification/, got {facts}")
            self.assertFalse(facts["specifications"],
                             f"'retired' cannot be claimed while specifications/ exists: {facts}")
            self.assertIsNone(OAIF_ROOT, "a 2.0.0 checkout must never leave OAIF_ROOT set")
        elif LEGACY_SURFACE == NOT_RUN_WRONG_REVISION:
            self.assertTrue(LEGACY_CHECKOUT_REJECTED)
            self.assertIn("pinned historical revision", OAIF_REASON or "",
                          "a rejected revision must say so")
            # The rejected directory must really have been the legacy layout. If a 2.0.0
            # checkout was accepted and *then* rejected on revision, the refusal is
            # mislabelled and the layout predicate has regressed.
            self.assertIsNotNone(LEGACY_REJECTED_ROOT, "nothing was rejected")
            facts = raw_layout_facts(LEGACY_REJECTED_ROOT)
            self.assertTrue(facts["specifications"],
                            f"'wrong revision' refuses a DRAFT checkout, but {facts} is not a "
                            "legacy layout; the classifier accepted the wrong directory")
            self.assertFalse(facts["specification"] and not facts["specifications"],
                             f"'wrong revision' was reported for a pure 2.0.0 layout: {facts}")
        elif LEGACY_SURFACE == NOT_RUN_UNPINNED_GENERATION:
            facts = raw_layout_facts(UNPINNED_ROOT)
            self.assertTrue(facts["schemas"] and facts["specification"],
                            f"'unpinned generation' still requires the candidate layout: {facts}")
            self.assertFalse(facts["specifications"],
                             f"a DRAFT layout would be 'live', not unpinned: {facts}")
            self.assertIsNotNone(facts["version"],
                                 "the generation has to be attested by the tree's own bytes")
            self.assertNotEqual(facts["version"], PINNED_GENERATION, facts)
            self.assertIsNone(OAIF_ROOT, "an unpinned generation must never leave OAIF_ROOT set")
            self.assertIsNone(CANDIDATE_ROOT,
                              "a pinned-generation checkout exists, so the retirement state applies")
        elif LEGACY_SURFACE == NOT_RUN_NO_CHECKOUT:
            for location in _CANDIDATE_SCAN:
                self.assertEqual(expected_status_from_raw_facts(raw_layout_facts(location)),
                                 "absent", f"{location} exists, so 'no checkout' is false")
        else:  # pragma: no cover - guarded by test_the_state_is_one_of_the_five_measured_values
            self.fail(f"unreported legacy surface state: {LEGACY_SURFACE!r}")

    def test_a_live_surface_runs_the_legacy_tests_and_leaves_no_refusal(self):
        if LEGACY_SURFACE != SURFACE_LIVE:
            self.assertIsNone(OAIF_ROOT,
                              f"{LEGACY_SURFACE} refused the surface, so OAIF_ROOT must be "
                              "None rather than a path the DRAFT consumer cannot read")
            return
        self.assertEqual(legacy_guarantee_classes(), {},
                         "the DRAFT surface is live, so no legacy guarantee may be refused")
        self.assertEqual(OAIF_REASON, None)

    def test_the_retired_surface_claim_is_backed_by_the_checkout(self):
        if LEGACY_SURFACE != NOT_RUN_RETIRED_SURFACE:
            self.assertIsNone(
                CANDIDATE_ROOT if LEGACY_SURFACE != NOT_RUN_WRONG_REVISION else None,
                "a 2.0.0 checkout must not be reported while the legacy layout is present")
            return
        evidence = describe_checkout(CANDIDATE_ROOT)
        self.assertEqual(evidence["status"], "oaif200", evidence)
        self.assertFalse(evidence["resolves_for_draft_surface"],
                         f"a 2.0.0 checkout must never resolve for the DRAFT surface: {evidence}")
        self.assertEqual(evidence["retired_paths"], [],
                         f"unexpected survivors of the retired DRAFT surface: {evidence}")
        self.assertGreater(evidence["candidate_specification_count"], 0, evidence)
        self.assertTrue((CANDIDATE_ROOT / "schemas").is_dir())

    def test_the_resolution_reason_names_the_retirement_not_a_missing_checkout(self):
        if LEGACY_SURFACE == SURFACE_LIVE:
            self.skipTest("the DRAFT surface is live in this workspace, so no retirement "
                          "reason is measured")
        self.assertTrue(OAIF_REASON, "an unavailable legacy surface must state its reason")
        if LEGACY_SURFACE == NOT_RUN_RETIRED_SURFACE:
            for needle in ("2.0.0 candidate checkout", "NOT_AUTHORIZED", "#60", "oaif_candidate"):
                self.assertIn(needle, OAIF_REASON, f"the retirement reason must say {needle!r}")
            self.assertNotIn("lacks schemas/ or specifications/", OAIF_REASON,
                             "the retired binary verdict must not survive in the reason")
        elif LEGACY_SURFACE == NOT_RUN_UNPINNED_GENERATION:
            for needle in ("unpinned", "NOT_AUTHORIZED", "oaif_candidate"):
                self.assertIn(needle, OAIF_REASON,
                              f"the generation refusal must name {needle!r}: {OAIF_REASON}")
            self.assertNotIn("does not carry the retired DRAFT surface", OAIF_REASON,
                             "an unpinned generation is not evidence about the pinned layout")
        else:
            self.assertNotIn("does not carry the retired DRAFT surface", OAIF_REASON,
                             f"{LEGACY_SURFACE} must not borrow the retirement wording")

    def test_coverage_tables_partition_the_legacy_guarantees_exactly(self):
        legacy = set(legacy_guarantee_classes()) if LEGACY_SURFACE != SURFACE_LIVE else {
            "SurfaceProvenanceTests", "ObservationVectorTests", "StatefulVectorTests",
            "NegotiatedAdmissionVectorTests", "CandidateComparisonTests",
            "ConsumerAgainstDraftProfileTests"}
        mapped, gapped = set(LEGACY_GUARANTEE_COUNTERPARTS), set(LEGACY_GUARANTEE_GAPS)
        self.assertFalse(
            mapped & gapped, f"a guarantee cannot be both covered and open: {mapped & gapped}")
        self.assertEqual(
            mapped | gapped, legacy,
            f"coverage tables must match the legacy classes exactly; mapped-or-gapped="
            f"{sorted(mapped | gapped)} legacy={sorted(legacy)} -- adding a legacy test class "
            "without recording a counterpart or a gap, or deleting a gap without closing it, "
            "fails here")

    def test_every_recorded_counterpart_exists_and_collects_a_test(self):
        for legacy_class, record in sorted(LEGACY_GUARANTEE_COUNTERPARTS.items()):
            for module_name, counterpart in record["counterparts"]:
                with self.subTest(legacy_class=legacy_class, counterpart=counterpart):
                    self.assertNotEqual(module_name, __name__,
                                        "a class in this module cannot cover its own refusal")
                    self.assertIn(
                        module_name, SANCTIONED_200_EVIDENCE_MODULES,
                        f"{module_name} is not part of the 2.0.0 evidence set at this revision; "
                        "a DRAFT obligation may only be retired onto real candidate evidence")
                    try:
                        module = importlib.import_module(module_name)
                    except ModuleNotFoundError as exc:
                        self.fail(f"counterpart module {module_name} is missing: {exc}")
                    target = getattr(module, counterpart, None)
                    self.assertIsNotNone(
                        target, f"{module_name}.{counterpart} is missing, so the retired DRAFT "
                                f"guarantee would be uncovered rather than covered")
                    collected = list(_flatten(
                        unittest.defaultTestLoader.loadTestsFromTestCase(target)))
                    self.assertGreaterEqual(
                        len(collected), 1, f"{module_name}.{counterpart} collects no test")
                    self.assertFalse(getattr(target, "__unittest_skip__", False),
                                     f"{module_name}.{counterpart} is itself skipped, so it "
                                     "cannot stand in for a refused guarantee")

    def test_gaps_are_recorded_with_a_closing_condition(self):
        for legacy_class, description in sorted(LEGACY_GUARANTEE_GAPS.items()):
            with self.subTest(legacy_class=legacy_class):
                self.assertIn("Closes", description,
                              f"{legacy_class} is an open gap and must state what closes it")
                self.assertGreaterEqual(len(description), 120,
                                        f"{legacy_class}'s gap record is too thin to audit")

    def test_legacy_refusals_are_exactly_the_recorded_guarantees(self):
        if LEGACY_SURFACE == SURFACE_LIVE:
            self.assertEqual(legacy_guarantee_classes(), {})
            return
        # A class-level skip decorator propagates to every test method of the class, so
        # the expected set is the union of the refused classes' own test_* methods.
        expected = {f"{__name__}.{name}.{method}"
                    for name, case in legacy_guarantee_classes().items()
                    for method in dir(case)
                    if method.startswith("test_") and callable(getattr(case, method, None))}
        collected = unittest.defaultTestLoader.loadTestsFromModule(
            importlib.import_module(__name__))
        refusals = {test.id(): test.__unittest_skip_why__ for test in _flatten(collected)
                   if type(test).__name__ in legacy_guarantee_classes()
                   and getattr(test, "__unittest_skip__", False)}
        self.assertEqual(set(refusals), expected,
                         "every test of a refused legacy class must carry the refusal")
        self.assertEqual(len(refusals), 12,
                         f"expected the 12 recorded DRAFT-surface guarantees to be refused, "
                         f"found {sorted(refusals)}")
        want_reason = _REFUSAL_REASONS[LEGACY_SURFACE]
        for test_id, why in sorted(refusals.items()):
            # Literal substrings, not the constants that build the reasons: a reason and a
            # check derived from the same editable constant can both be changed together
            # and still pass, which is exactly the tautology this gate must avoid.
            self.assertIn("NOT_RUN", why or "",
                          f"{test_id} must name itself NOT_RUN rather than read as green")
            self.assertIn("A skipped test is not a passed test", why or "",
                          f"{test_id} must not present its refusal as a pass")
            self.assertEqual(
                why, want_reason,
                f"{test_id} was refused with a reason that does not match the measured state "
                f"{LEGACY_SURFACE!r}")


class CandidateAuthorityAlwaysRunsTests(unittest.TestCase):
    """Unguarded assertions, so this module can never be wholly vacuous in CI."""

    def test_pinned_candidate_authority_resolves_in_a_clean_clone(self):
        from engineering.tooling.verification import oaif_candidate_authority

        result = oaif_candidate_authority.surface()
        self.assertEqual(result["status"], "AVAILABLE", f"reason: {result['reason']}")
        self.assertEqual(result["files_verified"], 71)
        self.assertEqual(result["counts"]["schema"], 13)
        self.assertEqual(result["counts"]["specification"], 10)
        self.assertEqual(result["disposition"], "CANDIDATE_NOT_AUTHORIZED")

    def test_the_preserved_0_1_x_layout_is_absent_from_the_frozen_candidate(self):
        # If these paths ever reappear upstream, the two-track split below is obsolete
        # and this assertion is the signal to retire it deliberately.
        from engineering.tooling.verification import oaif_candidate_authority

        root = oaif_candidate_authority.authority_root()
        for retired in ("specifications", "test-vectors", "conformance", "registry", "candidates"):
            self.assertFalse(
                (root / retired).exists(),
                f"{retired}/ is a 0.1.x layout and must not appear in the 2.0.0 subset",
            )
        self.assertTrue((root / "specification").is_dir())

    def test_legacy_surface_reports_why_it_did_not_run(self):
        # A skip must name itself as NOT_RUN rather than reading as an unremarked green.
        if OAIF_ROOT is None:
            self.assertTrue(OAIF_REASON, "an unavailable legacy surface must state its reason")
            self.assertIn("pinned historical revision", OAIF_REASON)
        else:
            self.assertEqual(OAIF_REASON, None)
            self.assertEqual(LEGACY_CHECKOUT_REJECTED, False)


if __name__ == "__main__":
    unittest.main()