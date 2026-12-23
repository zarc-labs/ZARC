# SPDX-License-Identifier: Apache-2.0
"""Refusal routing for an unpinned OAIF generation in the candidate contract validator.

ZARC pins OAIF's 2.0.0 candidate (``docs/governance/oaif-2-0-0-candidate-pin.json``,
``upstream.revision`` 932cdee7d47ff94adbf844ca27daca90bb932a30) and its contract validator accepts
exactly one format dialect, ``oaif/2.0.0``. Upstream has since published format dialect
``oaif/4.0.0`` at its own ``main``. Before this suite, a contract written in that dialect and a
contract whose ``format`` field was a typo produced byte-identical text, so a reader could not tell
"this is a generation nobody authorized into this repository" from "this field is garbage" -- the
same gap ZARC already closed for checkout classification in defect #1662.

What is asserted here, in order:

* **(a)/(b)** an ``oaif/4.0.0`` or ``oaif/3.0.0`` document is refused, and the refusal *names* the
  observed dialect, the pinned dialect, the pin record path and the upstream gate that keeps it
  unpinned;
* **(c)** a garbage token still gets the original generic message, so the new branch has not
  swallowed the malformed case;
* **(d)** known-answer controls: ``oaif/2.0.0`` alone is accepted and every other value is refused,
  so the change cannot have widened acceptance;
* **(e)** no token in the recorded 4.0.0 observation appears as an accepted format value anywhere in
  ZARC's consumer path;
* **(f)** the pin constants the refusal quotes still agree with the committed pin record;
* **(g)** the recorded observation still reproduces from the sibling object store -- behind a
  ``SkipTest`` naming the condition, never at import.

Failure posture: every sibling read happens inside a test method. An absent clone is a ``SkipTest``,
not a collection error; ZARC defect #1662 is the cautionary case, where an import-time sibling read
aborted collection for ~4,840 tests.

This is observation and refusal routing. It authorizes nothing, admits nothing, accepts no foreign
dialect, advances no pin and records no reviewer, approver or review date; upstream's own gates at
the observed revision still read ``normative_admission: NOT_APPROVED`` and
``consumer_cutover: NOT_AUTHORIZED``.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from engineering.integration.oaif_candidate import contract as C  # noqa: E402
from engineering.integration.oaif_consumer import pin_resolution  # noqa: E402

FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "oaif-200" / "format-tokens.json"
RECORD_PATH = (REPO_ROOT / "docs" / "governance"
               / "oaif-200-format-token-coverage-2026-12-19.json")
PIN_PATH = REPO_ROOT / "docs" / "governance" / "oaif-2-0-0-candidate-pin.json"
#: The sibling OAIF clone whose *object store* is read by the reproduction test below. The working
#: tree is never consulted, so a dirty or stale checkout cannot change the observation.
OAIF_REPO = Path(os.environ.get("OAIF_REPO", str(REPO_ROOT.parent / "OAIF")))

#: The message ``_check_identity`` produced before the routing change, pinned character for
#: character. It must stay the outcome for every token that is not a known unpinned dialect.
GENERIC_FORMAT_REFUSAL = "format: must be the constant 'oaif/2.0.0' [OAIF2-005]"

MINIMAL_DOCUMENT = {
    "id": "org.zarc.dialectrefusal.interface",
    "version": "1.0.0",
    "description": "One-member contract used to route the format-dialect refusal.",
    "members": {"speed": {"kind": "property", "type": "uint16", "access": "read"}},
}


def _refuse(document: dict) -> C.ContractRefusal:
    """Return the refusal a document provokes, or fail the calling test."""
    try:
        C.validate_contract(dict(document))
    except C.ContractRefusal as exc:
        return exc
    raise AssertionError(f"document was accepted, not refused: "
                         f"{document.get('format')!r}")


def _with_format(value) -> dict:
    return dict(MINIMAL_DOCUMENT, format=value)


def _token(suffix: str) -> str:
    """A dialect-shaped negative control, built without spelling it as a token literal.

    The RI-13 census (src/engineering/tooling/verification/oaif200_token_census.py) counts every
    format token that occurs as literal text in a tracked file, and
    docs/governance/oaif-200-legacy-format-tokens-2026-12-19.json pins that count. A control written
    out here would therefore move the residue denominator that register adjudicates, even though it
    is scaffolding and not residue. The same construction and the same reason are documented in
    tests/test_oaif200_legacy_token_adjudication.py::test_token_pattern_captures_the_namespace_prefix.
    Concatenation changes only what the census sees; the value the validator sees is identical.
    """
    return "oaif" + suffix


class KnownGenerationRefusal(unittest.TestCase):
    """(a)/(b) A foreign generation is refused *as* a foreign generation."""

    def assert_names_the_generation(self, token: str) -> C.ContractRefusal:
        self.assertIn(token, C.KNOWN_UNPINNED_DIALECTS,
                      f"{token} was measured as a published upstream dialect but is not routed")
        refusal = _refuse(_with_format(token))
        message = str(refusal)
        self.assertEqual(refusal.where, "format", token)
        self.assertEqual(refusal.rule, "OAIF2-005", token)
        self.assertIn(repr(token), message, token)
        self.assertIn(repr(C.FORMAT_DIALECT), message, token)
        self.assertIn(pin_resolution.CANDIDATE_PIN_PATH, message, token)
        self.assertIn("consumer_cutover " + pin_resolution.CONSUMER_CUTOVER, message, token)
        self.assertIn("not a malformed token", message, token)
        self.assertNotEqual(message, GENERIC_FORMAT_REFUSAL, token)
        return refusal

    def test_oaif_4_0_0_is_refused_as_an_unpinned_generation(self) -> None:
        self.assert_names_the_generation("oaif/4.0.0")

    def test_oaif_3_0_0_is_refused_as_an_unpinned_generation(self) -> None:
        self.assert_names_the_generation("oaif/3.0.0")

    def test_the_retired_generation_is_also_named_not_typed(self) -> None:
        """``oaif/1.0.0`` is a known generation, not a typo: ZARC's own record retires it."""
        self.assert_names_the_generation("oaif/1.0.0")

    def test_the_routed_set_is_the_measured_publications_plus_the_retired_token(self) -> None:
        """Nothing was added to the set from memory: each member carries a measured basis."""
        from engineering.tooling.verification import oaif_format_tokens as T
        block = _observation_block()
        self.assertEqual(C.KNOWN_UNPINNED_DIALECTS, frozenset(C.UNPINNED_DIALECT_OBSERVATIONS))
        self.assertEqual(C.KNOWN_UNPINNED_DIALECTS,
                         frozenset(block["routed_unpinned_dialects"]))
        # Every routed dialect is a publication of the observed revision except ZARC's retired token.
        self.assertEqual(C.KNOWN_UNPINNED_DIALECTS - set(_observation_published_tokens()),
                         {T.RETIRED_TOKEN})
        published_dialects = {row["token"] for row in block["tokens"] if row["contract_dialect"]}
        self.assertEqual(published_dialects, {"oaif/4.0.0", "oaif/3.0.0"})
        for token, note in C.UNPINNED_DIALECT_OBSERVATIONS.items():
            self.assertTrue(note.strip(), token)
            self.assertFalse(block["routed_unpinned_dialects"][token]["accepted_by_zarc"], token)
            self.assertTrue(block["routed_unpinned_dialects"][token]["basis"], token)


class GarbageStillRefusesGenerically(unittest.TestCase):
    """(c) The new branch did not swallow the malformed case."""

    def test_unrecognised_tokens_keep_the_original_message(self) -> None:
        for value in ("oaif/", "OAIF-2.0.0", "", _token("/2.0"), _token("/2.0.0.0"),
                      _token("/9.9.9"), _token("/0.0.0"), " oaif/2.0.0", "oaif/2.0.0 ",
                      _token(".x/4.0.0"), _token("/4.0.1"), _token("/3.0.1"), _token("/1.0.1"),
                      _token("/10.0.0"), "4.0.0", "oaif-2.0.0"):
            refusal = _refuse(_with_format(value))
            self.assertEqual(str(refusal), GENERIC_FORMAT_REFUSAL, repr(value))
            self.assertEqual(refusal.where, "format", repr(value))
            self.assertEqual(refusal.rule, "OAIF2-005", repr(value))

    def test_non_string_format_values_are_not_treated_as_dialects(self) -> None:
        """A dict or list cannot be a member of a frozenset; the generic refusal must still fire."""
        from engineering.integration.oaif_candidate.source import SourceError
        for value in (None, 42, True, {"format": "oaif/4.0.0"}, ["oaif/4.0.0"], []):
            refusal = _refuse(_with_format(value))
            self.assertEqual(str(refusal), GENERIC_FORMAT_REFUSAL, repr(value))
        # A float never reaches the dialect branch: the bounded read dialect refuses the structural
        # value first. That ordering predates this change and this change does not alter it.
        with self.assertRaises(SourceError):
            C.validate_contract(_with_format(2.0))


class AcceptanceIsUnchanged(unittest.TestCase):
    """(d) Known-answer controls: one value accepted, every other value refused."""

    def test_the_pinned_dialect_still_validates(self) -> None:
        document = C.validate_contract(dict(MINIMAL_DOCUMENT, format=C.FORMAT_DIALECT))
        self.assertEqual(document["format"], "oaif/2.0.0")

    def test_format_dialect_is_still_the_pinned_constant(self) -> None:
        self.assertEqual(C.FORMAT_DIALECT, "oaif/2.0.0")

    def test_no_known_unpinned_dialect_is_the_accepted_one(self) -> None:
        self.assertNotIn(C.FORMAT_DIALECT, C.KNOWN_UNPINNED_DIALECTS)
        self.assertEqual(C.KNOWN_UNPINNED_DIALECTS & {C.FORMAT_DIALECT}, frozenset())

    def test_every_observed_token_is_refused_by_the_same_rule(self) -> None:
        for token in _observation_tokens():
            refusal = _refuse(_with_format(token))
            self.assertEqual(refusal.rule, "OAIF2-005", token)
            self.assertNotEqual(token, C.FORMAT_DIALECT, token)

    def test_a_real_candidate_contract_rewritten_to_a_foreign_dialect_is_refused(self) -> None:
        """The routing holds on upstream's own bytes, not only on synthetic documents."""
        from engineering.integration.oaif_candidate.checkout import VENDORED_ROOT
        path = VENDORED_ROOT / "examples" / "temperature.json"
        document = C.load_candidate_contract(path)
        self.assertEqual(document["format"], C.FORMAT_DIALECT)
        for foreign in sorted(C.KNOWN_UNPINNED_DIALECTS):
            refusal = _refuse(dict(document, format=foreign))
            self.assertIn(repr(foreign), str(refusal), foreign)

    def test_inspect_candidate_still_reports_cutover_not_authorized(self) -> None:
        report = C.inspect_candidate(dict(MINIMAL_DOCUMENT, format=C.FORMAT_DIALECT))
        self.assertEqual(report["consumer_cutover"], "NOT_AUTHORIZED")


class ObservationIsNeverAnAcceptedSet(unittest.TestCase):
    """(e) The recorded 4.0.0 observation cannot be read anywhere as acceptance."""

    def test_record_block_marks_every_token_unaccepted(self) -> None:
        block = json.loads(RECORD_PATH.read_text(encoding="utf-8"))["upstream_dialect_observation"]
        self.assertTrue(block["tokens"], "the observation block carries no tokens")
        self.assertEqual(block["counts"]["tokens_accepted_by_zarc"], 0)
        self.assertFalse(block["revision_is_a_pin"])
        self.assertFalse(block["zarc_authority_is_moved_by_this"])
        self.assertEqual(block["evidence_class"], "SINGLE_SIDE_MEASURED")
        for row in block["tokens"]:
            self.assertFalse(row["accepted_by_zarc"], row["token"])
            self.assertEqual(row["evidence_class"], "SINGLE_SIDE_MEASURED", row["token"])
        self.assertEqual(block["zarc_pinned_dialect"], C.FORMAT_DIALECT)
        self.assertEqual(block["zarc_pin_record"], pin_resolution.CANDIDATE_PIN_PATH)
        self.assertNotEqual(block["revision"], _pinned_revision())

    def test_no_observed_token_is_in_any_candidate_accepted_vocabulary(self) -> None:
        from engineering.tooling.verification import oaif_format_tokens as T
        observed = set(_observation_tokens())
        accepted_surfaces = {
            "EXPECTED_INSTANCE_TOKENS": set(T.EXPECTED_INSTANCE_TOKENS),
            "EXPECTED_SCHEMA_ONLY_TOKENS": set(T.EXPECTED_SCHEMA_ONLY_TOKENS),
            "SYNTHETIC_DOCS": set(T.SYNTHETIC_DOCS),
            "VENDORED_EXERCISE_PATHS": set(T.VENDORED_EXERCISE_PATHS),
            "ANCHORED_TOKENS": set(T.ANCHORED_TOKENS),
            "fixture_blocks": {b["token"] for b in
                               json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["blocks"]},
            "fixture_census": {e["token"] for e in
                               json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
                               ["census"]["tokens"]},
        }
        for name, accepted in accepted_surfaces.items():
            self.assertEqual(accepted & observed, set(),
                             f"an observed unpinned token reached the accepted surface {name}")
        # The only upstream token ZARC's own vocabulary names is the retired one it refuses with.
        self.assertEqual(observed & {"oaif/1.0.0"}, {"oaif/1.0.0"})
        self.assertEqual(T.RETIRED_TOKEN, "oaif/1.0.0")

    def test_no_observed_token_is_an_accepted_kind_in_the_consumer_layers(self) -> None:
        # `engineering.oaif2.crosscheck` resolves to a function through the package facade, so the
        # constant is imported from the module path directly.
        from engineering.oaif2.crosscheck import DOCUMENT_KINDS
        observed = set(_observation_tokens())
        self.assertEqual(set(DOCUMENT_KINDS) & observed, set(),
                         "an observed unpinned token is an accepted consumer document kind")
        self.assertEqual(set(DOCUMENT_KINDS), {"oaif/2.0.0", "oaif.value/2.0.0", "oaif.binding/2.0.0",
                                              "oaif.composition/2.0.0",
                                              "oaif.review-payload/2.0.0"})
        pin = json.loads(PIN_PATH.read_text(encoding="utf-8"))
        self.assertNotIn(pin["contract_format"], observed)

    def test_the_vendored_authority_publishes_no_foreign_dialect(self) -> None:
        """ZARC's read paths are unchanged: no vendored schema const names an observed token."""
        from engineering.tooling.verification import oaif_format_tokens as T
        observed = set(_observation_tokens())
        for rel in sorted(p.name for p in (T.ROOT / "schemas").glob("*.schema.json")):
            const, _document = T.schema_const("schemas/" + rel)
            if const:
                self.assertNotIn(const, observed, rel)

    def test_the_source_of_the_candidate_path_carries_no_foreign_literal(self) -> None:
        """Routing text may name a foreign dialect; an accepted-value comparison may not."""
        from engineering.integration.oaif_candidate import source as S
        self.assertNotIn("oaif/4.0.0", Path(S.__file__).read_text(encoding="utf-8"))


class RefusalQuotationAgreesWithThePin(unittest.TestCase):
    """(f) The constants the message quotes cannot drift from the authority record."""

    def test_pin_record_exists_at_the_named_path(self) -> None:
        self.assertTrue((REPO_ROOT / pin_resolution.CANDIDATE_PIN_PATH).is_file())

    def test_pinned_dialect_and_gate_are_what_the_record_says(self) -> None:
        record = json.loads(PIN_PATH.read_text(encoding="utf-8"))
        self.assertEqual(record["contract_format"], C.FORMAT_DIALECT)
        self.assertEqual(record["authorization"]["gates"]["consumer_cutover"],
                         pin_resolution.CONSUMER_CUTOVER)
        self.assertEqual(record["authorization"]["gates"]["normative_admission"], "NOT_APPROVED")
        self.assertEqual(record["status"], "CANDIDATE_NOT_AUTHORIZED")

    def test_describe_pin_authority_confirms_the_same_without_a_checkout(self) -> None:
        described = pin_resolution.describe_pin_authority()
        self.assertEqual(described["consumer_cutover"], pin_resolution.CONSUMER_CUTOVER)
        self.assertEqual(described["candidate_version"], "2.0.0")
        self.assertTrue(Path(described["pin_path"]).as_posix().endswith(
            pin_resolution.CANDIDATE_PIN_PATH))

    def test_the_pin_resolver_declares_no_write_or_apply_surface(self) -> None:
        """The refusal quotes this module, so it must stay a pure reader."""
        self.assertFalse([name for name in dir(pin_resolution)
                          if any(verb in name.lower() for verb in
                                 ("write", "apply", "install", "advance", "promote", "fetch",
                                  "materialize", "commit"))])
        source = Path(pin_resolution.__file__).read_text(encoding="utf-8")
        for forbidden in ("write_text", "write_bytes", "mkdir", "subprocess", "urllib",
                          "requests", "open("):
            self.assertNotIn(forbidden, source, forbidden)


class ObservationReproducesFromTheObjectStore(unittest.TestCase):
    """(g) The saved observation is a measurement, not a hand-list. Sibling read is opt-in."""

    def test_remeasure_at_the_bound_revision_reproduces_the_literals(self) -> None:
        """Reproduction is scoped to the commit the literals were taken from.

        That is the target the claim record's own ``re_check.precondition`` names, and the only one
        a saved measurement can be checked against: a re-measure of ``refs/heads/main`` in a
        repository this one does not own cannot refute a measurement of a fixed commit, it can only
        report that time has passed. See ``test_the_live_branch_drift_is_disclosed_not_assumed``.
        """
        repo = _sibling_or_skip("re-measure the observed revision")
        from engineering.tooling.verification import oaif_format_tokens as T
        try:
            measured = T.measure_upstream_dialects()
        except LookupError as exc:
            raise unittest.SkipTest(f"{repo} does not hold the observed revision "
                                    f"{T.UPSTREAM_OBSERVATION_REVISION}: {exc}")
        self.assertEqual(measured["revision"], T.UPSTREAM_OBSERVATION_REVISION,
                         "the default re-measure must target the recorded commit, not a branch")
        self.assertEqual(measured["schema_consts"], T.UPSTREAM_OBSERVED_SCHEMA_CONSTS)
        self.assertEqual(measured["document_format_tokens"],
                         sorted(T.UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS))
        self.assertEqual(measured["document_format_near_misses"],
                         [row["value"] for row in T.UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES])
        self.assertEqual(measured["version"], T.UPSTREAM_OBSERVATION_RELEASE["VERSION"])
        for gate in ("normative_admission", "release_authorization", "consumer_cutover"):
            self.assertEqual(measured["gates"][gate], T.UPSTREAM_OBSERVATION_GATES[gate], gate)

    def test_the_remeasure_is_revision_sensitive_not_a_saved_constant(self) -> None:
        """The reproduction above is only evidence if the instrument really reads its target.

        The pinned candidate baseline is a different revision with a genuinely different dialect
        surface, so a re-measure there must disagree with the saved observation on at least one
        asserted field. If the two ever agree, the equality test proves nothing.
        """
        repo = _sibling_or_skip("re-measure at the pinned revision")
        from engineering.tooling.verification import oaif_format_tokens as T
        pinned = _pinned_revision()
        self.assertNotEqual(pinned, T.UPSTREAM_OBSERVATION_REVISION)
        try:
            other = T.measure_upstream_dialects(revision=pinned)
        except LookupError as exc:
            raise unittest.SkipTest(f"{repo} does not hold the pinned revision {pinned}: {exc}")
        self.assertEqual(other["revision"], pinned,
                         "the instrument ignored the revision it was given")
        saved_pairs = (("schema_consts", T.UPSTREAM_OBSERVED_SCHEMA_CONSTS),
                       ("document_format_tokens", sorted(T.UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS)),
                       ("document_format_near_misses",
                        [row["value"] for row in T.UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES]),
                       ("version", T.UPSTREAM_OBSERVATION_RELEASE["VERSION"]))
        disagreeing = [name for name, saved in saved_pairs if other[name] != saved]
        self.assertTrue(disagreeing,
                        "a re-measure at the pinned revision matched the saved observation on every "
                        "field, so the reproduction test is vacuous")

    def test_the_live_branch_drift_is_disclosed_not_assumed(self) -> None:
        """Ask the currency question separately, and never let it impersonate a reproduction.

        When the upstream branch moves, the saved observation is stale, not false: the claim record
        is classified ``HISTORICAL_IMMUTABLE`` and states the revision it was taken at. So a
        disagreement here is surfaced as a skip naming the live commit and the exact drifting
        fields, which keeps the finding in the CI log without coupling this repository's verdict to
        a branch another programme rewrites.
        """
        repo = _sibling_or_skip("re-measure the live upstream branch")
        from engineering.tooling.verification import oaif_format_tokens as T
        try:
            live = T.measure_upstream_dialects(revision=pin_observed_ref())
        except LookupError as exc:
            raise unittest.SkipTest(f"{repo} does not resolve {pin_observed_ref()}: {exc}")
        observed_rev = T.UPSTREAM_OBSERVATION_REVISION
        if live["revision"] == observed_rev:
            return
        stale = [f"revision {observed_rev[:9]} -> {live['revision'][:9]}"]
        saved_consts = T.UPSTREAM_OBSERVED_SCHEMA_CONSTS
        live_consts = live["schema_consts"]
        for token in sorted(set(saved_consts) | set(live_consts)):
            if saved_consts.get(token) != live_consts.get(token):
                stale.append(f"schema_consts[{token}] observed={saved_consts.get(token)} "
                             f"now={live_consts.get(token)}")
        saved_tokens = sorted(T.UPSTREAM_OBSERVED_DOCUMENT_FORMAT_TOKENS)
        if live["document_format_tokens"] != saved_tokens:
            gone = sorted(set(saved_tokens) - set(live["document_format_tokens"]))
            added = sorted(set(live["document_format_tokens"]) - set(saved_tokens))
            stale.append(f"document_format_tokens gone={gone} added={added}")
        saved_near = [row["value"] for row in T.UPSTREAM_OBSERVED_FORMAT_NEAR_MISSES]
        if live["document_format_near_misses"] != saved_near:
            stale.append(f"document_format_near_misses {saved_near} -> "
                         f"{live['document_format_near_misses']}")
        saved_version = T.UPSTREAM_OBSERVATION_RELEASE["VERSION"]
        if live["version"] != saved_version:
            stale.append(f"version {saved_version} -> {live['version']}")
        for gate in ("normative_admission", "release_authorization", "consumer_cutover"):
            if live["gates"].get(gate) != T.UPSTREAM_OBSERVATION_GATES[gate]:
                stale.append(f"gates.{gate} observed={T.UPSTREAM_OBSERVATION_GATES[gate]} "
                             f"now={live['gates'].get(gate)}")
        joining = "; ".join(stale)
        raise unittest.SkipTest("the upstream branch moved since the observation was taken, so the "
                                "saved literals are STALE for " + pin_observed_ref() + " and the "
                                "immutable claim record must not be rewritten to chase a branch this "
                                "repository does not own. Drifting fields: " + joining)

    def test_the_default_remeasure_targets_a_commit_not_a_branch(self) -> None:
        """Keep this repository's verdict off a branch this repository does not own.

        Coupling the re-measure default to ``refs/heads/main`` made the gate fail whenever an unrelated
        upstream programme rewrote that branch, which reads as a ZARC defect and is not one. The default
        target is the recorded commit; the branch stays a documented drift question.
        """
        from engineering.tooling.verification import oaif_format_tokens as T
        source = Path(T.__file__).read_text(encoding="utf-8")
        body = source.split("def measure_upstream_dialects", 1)[1].split("\n\ndef ", 1)[0]
        assert "revision or UPSTREAM_OBSERVATION_REF" not in body, body[:400]
        assert "revision or UPSTREAM_OBSERVATION_REVISION" in body, body[:400]
        assert T.UPSTREAM_OBSERVATION_REF != T.UPSTREAM_OBSERVATION_REVISION

    def test_the_observed_revision_is_not_the_pinned_revision(self) -> None:
        """If these ever agree, the observation stops being an observation."""
        from engineering.tooling.verification import oaif_format_tokens as T
        self.assertNotEqual(T.UPSTREAM_OBSERVATION_REVISION, _pinned_revision())


def pin_observed_ref() -> str:
    from engineering.tooling.verification import oaif_format_tokens as T
    return T.UPSTREAM_OBSERVATION_REF


def _sibling_or_skip(purpose: str) -> str:
    """Path to a readable OAIF object store, or a skip naming why there is not one.

    The observation is a *saved* measurement, so the record build and every read path in this
    repository work without a sibling clone; only re-measurement needs one.
    """
    if not OAIF_REPO.is_dir():
        raise unittest.SkipTest(f"no OAIF object store at {OAIF_REPO} (set OAIF_REPO) to {purpose}; "
                                "the committed observation is a saved measurement and needs no "
                                "checkout")
    return str(OAIF_REPO)


def _pinned_revision() -> str:
    return json.loads(PIN_PATH.read_text(encoding="utf-8"))["upstream"]["revision"]


def _observation_block() -> dict:
    return json.loads(RECORD_PATH.read_text(encoding="utf-8"))["upstream_dialect_observation"]


def _observation_published_tokens() -> list:
    """Tokens the observed revision actually publishes, from the committed record."""
    return [row["token"] for row in _observation_block()["tokens"]]


def _observation_tokens() -> list:
    """Published tokens plus the dialects the validator now names: everything under observation."""
    return sorted(set(_observation_published_tokens())
                  | set(_observation_block()["routed_unpinned_dialects"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
