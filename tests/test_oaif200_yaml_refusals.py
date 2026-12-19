# SPDX-License-Identifier: Apache-2.0
"""Measure what ``specification/core.md:24`` makes the restricted YAML reader refuse.

RI-12 / matrix cell D-09 sat at NOT_RUN for an honest reason: the YAML leg of the
read-dialect clause carried only the positive ``parse_yaml`` liveness check at the end
of ``tests/test_oaif200_canonical_anchors.py`` when this set was authored, while the
JSON leg of the same clause was already pinned by the frozen shared vector set. The
clause lists refusals a reader can get wrong in ways that change a canonical digest, so
one positive case was not coverage. Since then ``tests/test_oaif200_source_rules.py``
added direct ``parse_yaml`` refusals for several classes, but none of those rows carries
a permissive control (proving the refusal could have failed), a minimal-sibling control
(attributing it to the named construct) or a stage attribution (separating this
repository's own rule from the installed reader's error text), so the clause-level
coverage D-09 needs was still absent.

This suite closes the gap by measurement rather than restatement. Every input, expected
outcome and per-row digest comes from ``tests/fixtures/oaif-200/yaml-refusals.json``.
ZARC commits these bytes with this suite. DATED CORRECTION 2026-12-19: what this paragraph
first said -- that the Studio twin was not landed and no Studio-side reader suite was
committed anywhere -- is superseded. ``zarc-labs/ZARC-Studio`` now carries these same bytes
and a reader suite of its own, merged into that repository's ``pre-main`` at
``4b6dd83d14dd4134f9187b01c59136b6cfeb0240``, and that suite re-derives every ``studio``
outcome against them with Studio's own engine. What does not change is this file's scope: no
test here runs Studio's code, so the ``studio`` column is still measured by Studio's twin and
not by this one, and matrix cell D-09 keeps its status token because a cross-repo
reclassification is not evidence this suite produces. Three things are checked per ZARC row,
not one:

* the restricted reader refuses, and refuses at a named stage -- its own rule, the installed
  third-party reader, the structural tree walk, or the byte intake bound;
* a *permissive* reader (``pyyaml.safe_load`` and friends) takes the same bytes, so the
  refusal assertion is demonstrably able to fail;
* a minimal sibling that drops only the offending construct is accepted, so the refusal is
  attributed to that construct and not to the document's shape.

Rows are bound twice over: to a sentence the designated authority prints, and to the refusal
code, the ``OAIF2-004`` rule and the ``core.md:24`` clause it attaches to that error. The second
binding is the one that survives a rewording -- after RI-15 landed (pre-main 5bbdae18) made
``engineering.integration.oaif_candidate.source`` the single implementation of this dialect, its
refusal prose moved and every needle here was re-measured against it, while no outcome, stage or
class changed. That re-derivation is recorded in the set's own ``provenance``.

Two limits on the claim. The permissive leg exists only where PyYAML does, so those rows are
labelled SINGLE_SIDE_MEASURED instead of being reported as cross-repo agreement. And refusals
whose text comes from the installed reader are labelled THIRD_PARTY_READER: they are real
refusals today, but they are not rules this repository authored, so a reader swap could move
them without a line of ZARC code changing. ``core.md:24`` is cited in every assertion below so
a future edit has to argue with the clause rather than with this file.

This asserts dialect refusals on the read path only. It is not conformance, not
qualification, not product acceptance. Nothing here changes a reader's semantics: the suite
measures the reader that already ships.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from engineering.integration.oaif_candidate.source import (  # noqa: E402
    MAX_BYTES,
    MAX_DEPTH,
    MAX_NODES,
    SAFE_INT,
    SourceError,
    SourceToolUnavailable,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
)
from engineering.tooling.verification import oaif_candidate_authority as authority  # noqa: E402

try:  # the restricted reader is a pinned dependency; its absence is a finding, not a skip
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

SET_PATH = REPO_ROOT / "tests" / "fixtures" / "oaif-200" / "yaml-refusals.json"
VECTORS_PATH = REPO_ROOT / "tests" / "fixtures" / "oaif-200" / "vectors.json"
SPEC_PATH = REPO_ROOT / "docs" / "upstream" / "oaif-2.0.0" / "specification" / "core.md"

CLAUSE = "core.md:24"
CLAUSE_LINE = 24
CLAUSE_SOURCE = "specification/core.md:24"
SINGLE_SIDE = "SINGLE_SIDE_MEASURED"

# The identity of the shared set. Studio's twin suite now carries the same literals, so these
# pins bind both copies: the set is one document read in two repositories, and a drift in either
# fails the twin that no longer matches it.
SET_SCHEMA = "zarc.oaif200-yaml-refusal-set/1"
SET_SHA256 = "7055fc64d78d0d138015ebd3e6771a72139e36acf1f9abb6f26e8d8d5fa64e76"
SET_BYTES = 53_909
CASE_COUNT = 45
VECTORS_SHA256 = "7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993"
CANDIDATE_COMMIT = "932cdee7d47ff94adbf844ca27daca90bb932a30"
CANDIDATE_TREE = "69285762bd0720a38ba51d8f2b89a501153d3cf2"
# The only rows where the two controlled readers genuinely disagree, both outside the words
# of core.md:24: recorded as a width difference rather than reconciled away.
DIVERGENT_IDS = ("Y-DIV-01", "Y-DIV-02")

# Stage attribution: who refused. OWN_RULE is a decision this repository wrote down;
# THIRD_PARTY_READER is the installed library's error surfacing through the wrapper.
OWN_RULE = "OWN_RULE"
THIRD_PARTY_READER = "THIRD_PARTY_READER"
CHECK_TREE = "CHECK_TREE"
BYTE_INTAKE = "BYTE_INTAKE"


def digest_of(node) -> str:
    """Recompute a recorded input digest, so the bytes cannot drift from the claim.

    A row whose input carries a lone surrogate has no UTF-8 form -- which is exactly why
    core.md:24 refuses it -- so its digest is taken over the compact JSON array of UTF-16
    code units the row spells out instead.
    """
    if node["kind"] == "codepoints":
        payload = json.dumps(node["codepoints"], separators=(",", ":"))
    else:
        payload = node["text"]
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generated_text(spec: str) -> str:
    """Materialise a ``generated`` input; the spec is the only thing the set stores."""
    kind, _, arg = spec.partition(":")
    if kind == "nest":
        depth = int(arg)
        return "".join("  " * i + "k%d:\n" % i for i in range(depth)) + "  " * depth + "v: 1\n"
    if kind == "keys":
        count = int(arg)
        return "".join("k%d: 1\n" % i for i in range(count))
    if kind == "oversize":
        return "a: " + "x" * (MAX_BYTES + 8) + "\n"
    raise AssertionError(f"unknown generator {spec!r} for {CLAUSE}")


def input_text(node) -> str:
    if node["kind"] == "text":
        return node["text"]
    if node["kind"] == "codepoints":
        return "".join(chr(unit) for unit in node["codepoints"])
    return generated_text(node["spec"])


def measure_yaml(text: str, stage: str = ""):
    """Run the consumer's own YAML path; report outcome, stage, message, value and refusal.

    The fifth element is the ``SourceError`` itself, so a row can be judged on the structured
    ``refusal``/``rule``/``clause`` the designated authority attaches, not only on prose that a
    later edit is free to reword. It is ``None`` for an accepted document.
    """
    if stage == BYTE_INTAKE:
        try:
            with tempfile.TemporaryDirectory() as holder:
                path = Path(holder) / "document.yaml"
                path.write_bytes(text.encode("utf-8"))
                load_source(path)
        except SourceToolUnavailable as exc:  # never credit a refusal to a missing tool
            raise AssertionError(f"{CLAUSE}: the YAML reader is not installed: {exc}") from exc
        except SourceError as exc:
            return ("REFUSE", BYTE_INTAKE, str(exc), None, exc)
        return ("ACCEPT", "", "", None, None)
    try:
        value = parse_yaml(text)
    except SourceToolUnavailable as exc:
        raise AssertionError(f"{CLAUSE}: the YAML reader is not installed: {exc}") from exc
    except SourceError as exc:
        owner = OWN_RULE if exc.__cause__ is None else THIRD_PARTY_READER
        return ("REFUSE", owner, str(exc), None, exc)
    try:
        check_tree(value)
    except SourceError as exc:
        return ("REFUSE", CHECK_TREE, str(exc), value, exc)
    return ("ACCEPT", "", "", value, None)


def measure_json(text: str):
    """The JSON leg of the same clause, through the consumer's reader and tree walk."""
    try:
        value = parse_json(text)
    except SourceToolUnavailable as exc:
        raise AssertionError(f"{CLAUSE}: the JSON reader is not installed: {exc}") from exc
    except SourceError as exc:
        return ("REFUSE", OWN_RULE if exc.__cause__ is None else THIRD_PARTY_READER, str(exc))
    try:
        check_tree(value)
    except SourceError as exc:
        return ("REFUSE", CHECK_TREE, str(exc))
    return ("ACCEPT", "", "")


def measure_authority(text: str):
    """The verification tooling's own strict reader, for cross-checking inside one repo."""
    try:
        authority.loads(text)
    except authority.RuleRefusal as exc:
        return ("REFUSE", str(exc))
    except Exception as exc:  # noqa: BLE001 - the vectors also pin the raw decoder's wording
        return ("REFUSE", f"{type(exc).__name__}: {exc}")
    return ("ACCEPT", "")


def permissive_outcome(reader: str, text: str) -> str:
    """What an unconstrained YAML reader does with the same bytes."""
    if reader == "pyyaml.safe_load":
        yaml.safe_load(text)
    elif reader == "pyyaml.safe_load_all":
        list(yaml.safe_load_all(text))
    elif reader == "pyyaml.compose":
        yaml.compose(text, Loader=yaml.BaseLoader)
    else:
        raise AssertionError(f"{CLAUSE}: unknown permissive reader {reader!r}")
    return "ACCEPTS"


class YamlRefusalSetTests(unittest.TestCase):
    """ZARC's half of the shared YAML refusal set for core.md:24."""

    @classmethod
    def setUpClass(cls):
        if yaml is None:  # pragma: no cover
            raise AssertionError(
                f"{CLAUSE}: PyYAML is absent, so every refusal below would be an import "
                "error wearing a test's clothes; that is a finding, not a pass")
        cls.raw = SET_PATH.read_bytes()
        cls.document = json.loads(cls.raw.decode("utf-8"))
        cls.cases = cls.document["cases"]
        cls.by_id = {row["id"]: row for row in cls.cases}
        cls.zarc = {}
        cls.sibling = {}
        cls.permissive = {}
        for row in cls.cases:
            text = input_text(row["input"])
            cls.zarc[row["id"]] = measure_yaml(text, row["expect"]["zarc"].get("stage", ""))
            sibling = row["control"]["minimal_difference"]
            if sibling is not None:
                cls.sibling[row["id"]] = measure_yaml(input_text(sibling))
            reader = row["control"]["permissive_reader"]
            if reader == "none":
                cls.permissive[row["id"]] = "N/A"
                continue
            try:
                cls.permissive[row["id"]] = permissive_outcome(reader, text)
            except Exception as exc:  # noqa: BLE001 - "ERRORS" is itself a measured outcome
                cls.permissive[row["id"]] = "ERRORS:" + type(exc).__name__
        cls.vectors = json.loads(VECTORS_PATH.read_bytes())

    # -- liveness and identity ---------------------------------------------------------------

    def test_the_reader_under_test_is_present_and_accepts_a_plain_document(self):
        # Without this a refusal could be a missing dependency. Every row below is only
        # evidence because the reader is live, which is what core.md:24 asks the reader to be.
        self.assertEqual(parse_yaml("a: 1\n"), {"a": 1}, f"{CLAUSE}: the reader is not live")
        self.assertEqual(parse_yaml("a: {}\nb: [1, 2]\n"), {"a": {}, "b": [1, 2]},
                         f"{CLAUSE}: flow collections must be admitted, not refused")
        accepted = [name for name, row in self.zarc.items() if row[0] == "ACCEPT"]
        self.assertGreaterEqual(len(accepted), 10,
                                f"{CLAUSE}: only {len(accepted)} rows accept, so a refusal "
                                "cannot be told apart from a dead reader")

    def test_the_shared_set_is_the_bytes_this_repository_pinned(self):
        self.assertEqual(self.document["schema"], SET_SCHEMA)
        self.assertEqual(len(self.raw), SET_BYTES, f"{CLAUSE}: the shared set changed size")
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), SET_SHA256,
                         f"{CLAUSE}: the shared set no longer matches its pinned digest")
        self.assertEqual(len(self.cases), CASE_COUNT)
        self.assertEqual(len(self.cases), self.document["counts"]["cases"])
        self.assertEqual(self.document["authority"]["clause"], CLAUSE_SOURCE)
        self.assertEqual(self.document["authority"]["commit"], CANDIDATE_COMMIT)
        self.assertEqual(self.document["authority"]["tree"], CANDIDATE_TREE)
        self.assertEqual(self.document["authority"]["status"], authority.STATUS)
        self.assertEqual(self.document["provenance"]["evidence_class"], "CLAUSE_DERIVED")
        self.assertEqual(self.document["provenance"]["not_generated_by"].split(",")[0],
                         "engineering.tooling.verification.oaif_candidate_vectors")

    def test_the_set_quotes_the_clause_verbatim_at_the_line_it_cites(self):
        # An invented class is worse than a missing one: it launders a preference into a spec.
        line = SPEC_PATH.read_text(encoding="utf-8").splitlines()[CLAUSE_LINE - 1]
        classes = self.document["mandated_classes"]
        self.assertEqual(len(classes), self.document["counts"]["mandated_classes"])
        self.assertTrue(all(row["sentence"] for row in classes),
                        f"{CLAUSE}: a mandated class must name the sentence it comes from")
        quoted = [row["sentence"] for row in classes]
        quoted += [row["sentence"] for row in self.document["non_mandated_groups"]
                   if row["sentence"]]
        self.assertEqual(len({row["sentence"] for row in classes}), 7,
                         f"{CLAUSE}: the set rests on seven sentences; if that changed, so did "
                         "the reading of the clause")
        for sentence in quoted:
            with self.subTest(sentence=sentence[:48]):
                self.assertIn(sentence, line,
                              f"{CLAUSE_SOURCE}: quoted sentence is not at the cited line")
        pin = authority.pin()
        self.assertEqual(pin["candidate_commit"], self.document["authority"]["commit"])
        self.assertEqual(pin["candidate_tree"], self.document["authority"]["tree"])

    def test_every_offending_input_digests_to_what_the_set_records(self):
        # The cross-repo evidence for a refusal is the digest of the offending input,
        # recomputed here rather than copied from a table.
        rows = [row for row in self.cases if row["input"].get("kind") != "generated"]
        self.assertEqual(len(rows), CASE_COUNT - 4, f"{CLAUSE}: generated rows carry no digest")
        for row in rows:
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(digest_of(row["input"]), row["input"]["sha256"])
            sibling = row["control"]["minimal_difference"]
            if sibling is not None:
                with self.subTest(case=row["id"], control="minimal_difference"):
                    self.assertEqual(digest_of(sibling), sibling["sha256"])

    # -- coverage of the clause ---------------------------------------------------------------

    def test_every_class_the_clause_names_has_a_measured_yaml_refusal(self):
        classes = {row["id"]: row for row in self.document["mandated_classes"]}
        groups = {row["id"]: row for row in self.document["non_mandated_groups"]}
        by_class = {}
        for row in self.cases:
            by_class.setdefault(row["class"], []).append(row)
        self.assertEqual(len(classes), self.document["counts"]["mandated_classes"])
        self.assertFalse(set(by_class) - set(classes) - set(groups),
                         f"{CLAUSE}: the set carries a class the clause does not name")
        for name, definition in classes.items():
            rows = [row for row in by_class.get(name, []) if row["mandate"] == "MANDATED"]
            with self.subTest(cls=name, clause=CLAUSE):
                self.assertTrue(rows, f"{name} is named by {CLAUSE} but has no case: "
                                      f"{definition['statement']}")
                live = [row for row in rows if self.zarc[row["id"]][0] == "REFUSE"]
                self.assertTrue(live, f"{name}: the reader refuses nothing here, only on paper")
                for row in live:
                    self.assertTrue(row["construct"], f"{row['id']} names no construct")
                    self.assertTrue(row["control"]["permissive_reader"] != "none"
                                    or row["control"]["permissive_proof"],
                                    f"{row['id']} has no control explaining why the refusal bites")

    def test_the_strict_reader_refuses_at_the_recorded_stage_for_every_row(self):
        refused = [row for row in self.cases if row["expect"]["zarc"]["outcome"] == "REFUSE"]
        self.assertEqual(len(refused), self.document["counts"]["by_outcome"]["REFUSE"])
        for row in refused:
            expect = row["expect"]["zarc"]
            outcome, stage, message, _, error = self.zarc[row["id"]]
            with self.subTest(case=row["id"], cls=row["class"], clause=CLAUSE):
                self.assertEqual(outcome, "REFUSE",
                                 f"{row['id']} ({row['construct']}) was accepted: {message!r} "
                                 f"contradicts {CLAUSE}")
                self.assertEqual(stage, expect["stage"],
                                 f"{row['id']} refused at {stage}, not {expect['stage']}")
                self.assertIn(expect["message_contains"], message,
                              f"{row['id']} refused for {message!r}, not for "
                              f"{expect['message_contains']!r} as {CLAUSE} requires")
                # The prose above is the authority's sentence; this is its vocabulary. Binding
                # both means a rewording has to be recorded in the shared set, not quietly
                # absorbed here, and a refusal that loses its code stops being a named rule.
                self.assertIsNotNone(error, f"{row['id']}: refused with no SourceError to inspect")
                self.assertEqual(error.refusal, expect["refusal"],
                                 f"{row['id']} refused as {error.refusal!r}, not "
                                 f"{expect['refusal']!r} for {CLAUSE}")
                self.assertEqual(error.clause, CLAUSE,
                                 f"{row['id']}: {error.refusal!r} cites {error.clause!r}, "
                                 f"not {CLAUSE!r}")
                self.assertEqual(error.rule, "OAIF2-004",
                                 f"{row['id']}: {error.refusal!r} traces to {error.rule!r}, "
                                 f"not the requirement that owns the clause")

    def test_accepted_rows_carry_the_recorded_document_and_shape(self):
        admitted = [row for row in self.cases if row["expect"]["zarc"]["outcome"] == "ACCEPT"]
        self.assertEqual(len(admitted), self.document["counts"]["by_outcome"]["ACCEPT"])
        for row in admitted:
            outcome, _, message, value, _err = self.zarc[row["id"]]
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(outcome, "ACCEPT",
                                 f"{row['id']} ({row['construct']}) was refused: {message!r}, "
                                 f"although {CLAUSE} does not forbid it")
                expected = row["expect"]["zarc"]
                if "value" in expected:
                    self.assertEqual(value, expected["value"])
                else:
                    self.assertEqual(expected["check"], "shape")
                    self.assertIsInstance(value, dict)
                    self.assertTrue(value)

    def test_a_permissive_reader_swallows_the_input_the_strict_reader_refuses(self):
        # Control, not decoration: each refusal is paired with a reader that takes the same
        # bytes, so the assertion provably distinguishes two behaviours.
        # SINGLE_SIDE_MEASURED: the permissive leg is PyYAML, which Studio does not ship, so
        # no row below is counted as cross-repo agreement.
        rows = [row for row in self.cases if row["control"]["permissive_reader"] != "none"]
        self.assertGreaterEqual(len(rows), 35,
                                f"{CLAUSE}: a set with no permissive control proves nothing")
        swallowed = 0
        for row in rows:
            expect = row["control"]["permissive_outcome"]
            with self.subTest(case=row["id"], leg=SINGLE_SIDE, clause=CLAUSE):
                self.assertTrue(row["control"]["permissive_proof"],
                                f"{row['id']} names a permissive reader with no proof text")
                measured = self.permissive[row["id"]]
                self.assertTrue(measured.startswith(expect),
                                f"{row['id']}: the permissive reader did {measured}, the set "
                                f"records {expect}, so refusing {row['construct']} is not shown "
                                f"to be a choice {CLAUSE} forces")
                if expect == "ACCEPTS" and row["expect"]["zarc"]["outcome"] == "REFUSE":
                    swallowed += 1
        paired = sum(1 for row in self.cases if row["control"]["permissive_outcome"] == "ACCEPTS"
                     and row["expect"]["zarc"]["outcome"] == "REFUSE")
        self.assertEqual(swallowed, paired,
                         f"{CLAUSE}: {paired} rows claim a permissive acceptance of a refusal "
                         f"but only {swallowed} were measured that way")
        self.assertGreaterEqual(swallowed, 30,
                                f"{CLAUSE}: only {swallowed} refusals had a permissive reader "
                                "that took the same bytes, so the refusals are unmeasured")

    def test_a_sibling_without_the_offending_construct_is_accepted(self):
        # Attribution: the document's shape is not what triggers the refusal.
        rows = [row for row in self.cases if row["control"]["minimal_difference"] is not None]
        self.assertGreaterEqual(len(rows), 30, f"{CLAUSE}: too few sibling controls")
        for row in rows:
            outcome, stage, message, _, _err = self.sibling[row["id"]]
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(outcome, "ACCEPT",
                                 f"{row['id']}: the sibling of {row['construct']!r} was refused "
                                 f"at {stage} for {message!r}, so coverage of {CLAUSE} here "
                                 "would not isolate the construct")

    # -- the boundaries the clause is easy to get wrong on ------------------------------------

    def test_the_interoperable_integer_boundary_is_judged_on_both_sides(self):
        # "Structural integer tokens are restricted to +/- (2^53-1)."
        self.assertEqual(SAFE_INT, 2 ** 53 - 1)
        cases = (
            ("a: 9007199254740991\n", "9007199254740991", "ACCEPT"),
            ("a: -9007199254740991\n", "-9007199254740991", "ACCEPT"),
            ("a: 9007199254740992\n", "9007199254740992", "REFUSE"),
            ("a: -9007199254740992\n", "-9007199254740992", "REFUSE"),
        )
        for text, token, want in cases:
            outcome, _, message, value, error = measure_yaml(text)
            with self.subTest(token=token, clause=CLAUSE):
                self.assertEqual(outcome, want, f"{text!r} -> {message!r}")
                if want == "REFUSE":
                    self.assertIn("exceeds +/- (2^53-1)", message)
                    self.assertEqual(error.refusal, "integer-range", f"{text!r} -> {error.refusal!r}")
                # the JSON leg of the same sentence, measured through both strict readers
                json_text = '{"n": %s}' % token
                self.assertEqual(measure_json(json_text)[0], want)
                self.assertEqual(measure_authority(json_text)[0], want)
        # and the exact-quantity spelling the clause prescribes is always admitted
        self.assertEqual(measure_yaml('a: "9007199254740992"\n')[0], "ACCEPT")
        self.assertEqual(measure_json('{"n":"9007199254740992"}')[0], "ACCEPT")
        for row_id, want in (("Y-INT-01", "ACCEPT"), ("Y-INT-02", "REFUSE"),
                             ("Y-INT-03", "ACCEPT"), ("Y-INT-04", "REFUSE")):
            with self.subTest(case=row_id, clause=CLAUSE):
                self.assertEqual(self.zarc[row_id][0], want)

    def test_canonical_integer_spelling_and_negative_zero_are_judged_separately(self):
        # Canonical integer tokens are the only implicitly interpreted numbers, so -0 -- which
        # cannot survive canonicalisation -- is refused while its quoted form is a string.
        pairs = (
            ("a: -0\n", "REFUSE", "noncanonical integer token", "noncanonical-integer"),
            ("a: 007\n", "REFUSE", "non-integer structural number", "non-integer-number"),
            ("a: +1\n", "REFUSE", "non-integer structural number", "non-integer-number"),
            ("a: 12345678901234567890\n", "REFUSE", "noncanonical integer token", "noncanonical-integer"),
            ("a: 0\n", "ACCEPT", "", ""),
            ('a: "-0"\n', "ACCEPT", "", ""),
            ('a: "yes"\n', "ACCEPT", "", ""),
        )
        for text, want, needle, code in pairs:
            outcome, _, message, value, error = measure_yaml(text)
            with self.subTest(text=text.strip(), clause=CLAUSE):
                self.assertEqual(outcome, want, f"{text!r} -> {message!r} for {CLAUSE}")
                if want == "REFUSE":
                    self.assertIn(needle, message)
                    self.assertEqual(error.refusal, code, f"{text!r} -> {error.refusal!r}")
                else:
                    self.assertIsInstance(value, dict)
        self.assertEqual(self.zarc["Y-CANON-01"][0], "REFUSE")
        self.assertEqual(self.zarc["Y-CANON-04"][0], "ACCEPT")

    def test_non_integer_and_non_finite_numeric_tokens_are_refused_not_rounded(self):
        # Non-integer structural tokens and floats are refused; exact quantities are strings.
        rows = [row for row in self.cases
                if row["class"] in ("NON_INTEGER_TOKEN", "NONFINITE_TOKEN")
                and row["expect"]["zarc"]["outcome"] == "REFUSE"]
        self.assertEqual(len(rows), 10, f"{CLAUSE}: the numeric classes lost coverage")
        for row in rows:
            outcome, stage, message, _, _err = self.zarc[row["id"]]
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(outcome, "REFUSE", f"{row['id']}: {message!r}")
                self.assertEqual(stage, OWN_RULE)
        for row_id in ("Y-FLOAT-01", "Y-NONFIN-01", "Y-NONFIN-02"):
            with self.subTest(case=row_id, leg=SINGLE_SIDE, clause=CLAUSE):
                self.assertEqual(self.permissive[row_id], "ACCEPTS",
                                 f"{row_id}: nothing to refuse without a permissive acceptance")
        self.assertTrue(math.isnan(yaml.safe_load("a: .nan\n")["a"]),
                        f"{CLAUSE}: the permissive reader must reach a float no canonical form "
                        "can carry, or this refusal proves nothing")

    def test_ambiguous_plain_scalars_stay_text_rather_than_becoming_a_type(self):
        # The sentence about quoting is a SHOULD, so no refusal is claimed here; what is
        # pinned is that both readers leave the same scalars as text.
        text = ("t: true\nf: false\nn: null\ntilde: ~\nletter: y\n"
                "affirmative: yes\nstamp: 2026-12-19\n")
        value = parse_yaml(text)
        check_tree(value)
        self.assertEqual(value["t"], True)
        self.assertEqual(value["f"], False)
        self.assertIsNone(value["n"])
        for key in ("tilde", "letter", "affirmative", "stamp"):
            with self.subTest(scalar=key, clause=CLAUSE):
                self.assertIsInstance(value[key], str,
                                      f"{key} was interpreted; {CLAUSE} advises quoting rather "
                                      "than refusing, so the two readers must at least agree")
        self.assertEqual(self.zarc["Y-ACC-03"][0], "ACCEPT")

    def test_multi_document_streams_are_refused_and_one_start_is_not_a_stream(self):
        # The parser rejects multiple documents; the boundary is two documents, not the marker.
        self.assertEqual(measure_yaml("---\na: 1\n")[0], "ACCEPT")
        self.assertEqual(measure_yaml("a: 1\n---\nb: 2\n")[0], "REFUSE")
        self.assertEqual(measure_yaml("a: 1\n...\n---\nb: 2\n")[0], "REFUSE")
        for row_id in ("Y-ACC-01", "Y-MULTI-01", "Y-MULTI-02"):
            with self.subTest(case=row_id, clause=CLAUSE):
                want = self.by_id[row_id]["expect"]["zarc"]["outcome"]
                self.assertEqual(self.zarc[row_id][0], want)
        self.assertEqual(self.permissive["Y-MULTI-01"], "ACCEPTS",
                         f"{SINGLE_SIDE}: the permissive leg must yield two documents, or "
                         f"{CLAUSE} is refusing nothing")

    def test_anchors_aliases_tags_and_directives_are_refused_as_authoring_constructs(self):
        rows = [row for row in self.cases
                if row["class"] in ("YAML_ALIAS", "YAML_ANCHOR", "YAML_TAG", "YAML_DIRECTIVE")]
        self.assertEqual(len(rows), 7, f"{CLAUSE}: the authoring-construct classes lost coverage")
        for row in rows:
            outcome, stage, message, _, _err = self.zarc[row["id"]]
            with self.subTest(case=row["id"], cls=row["class"], clause=CLAUSE):
                self.assertEqual(outcome, "REFUSE",
                                 f"{row['id']} ({row['construct']}): {message!r}")
                self.assertEqual(stage, OWN_RULE,
                                 f"{row['id']}: {CLAUSE} expects ZARC's own rule to refuse "
                                 f"{row['construct']}, not the library's error text")
                self.assertIn(row["expect"]["zarc"]["message_contains"], message)

    def test_duplicate_keys_and_non_string_keys_are_refused_at_the_parser(self):
        rows = [row for row in self.cases
                if row["class"] in ("YAML_DUPLICATE_KEY", "NON_STRING_KEY")]
        self.assertEqual(len(rows), 4, f"{CLAUSE}: the key rules lost coverage")
        for row in rows:
            outcome, stage, message, _, _err = self.zarc[row["id"]]
            with self.subTest(case=row["id"], cls=row["class"], clause=CLAUSE):
                self.assertEqual(outcome, "REFUSE", f"{row['id']}: {message!r}")
                self.assertEqual(stage, OWN_RULE)
                self.assertIn(row["expect"]["zarc"]["message_contains"], message)
        self.assertEqual(self.permissive["Y-KEY-01"], "ACCEPTS",
                         f"{SINGLE_SIDE}: a permissive reader keeps the int key, which no JSON "
                         f"object can represent -- the reason {CLAUSE} says keys are strings")

    def test_surrogate_refusals_are_attributed_to_the_stage_that_decided(self):
        # "UTF-8 only; invalid Unicode surrogate code points refused."
        for row_id in ("Y-SUR-01", "Y-SUR-02"):
            row = self.by_id[row_id]
            outcome, stage, message, _, _err = self.zarc[row_id]
            with self.subTest(case=row_id, clause=CLAUSE):
                self.assertEqual(outcome, "REFUSE", f"{row_id}: {message!r}")
                self.assertEqual(stage, row["expect"]["zarc"]["stage"])
        # A raw lone surrogate never reaches ZARC's own check: the installed reader's scanner
        # rejects it. A resolved escape does reach the tree walk. The distinction matters
        # because only the second is a rule this repository owns.
        self.assertEqual(self.zarc["Y-SUR-01"][1], THIRD_PARTY_READER)
        self.assertEqual(self.zarc["Y-SUR-02"][1], CHECK_TREE)
        self.assertIn("lone surrogate code point", self.zarc["Y-SUR-02"][2])
        self.assertEqual(self.zarc["Y-SUR-02"][4].refusal, "lone-surrogate",
                         f"Y-SUR-02 refused as {self.zarc['Y-SUR-02'][4].refusal!r}")
        self.assertEqual(self.zarc["Y-SUR-01"][4].refusal, "malformed-source",
                         f"Y-SUR-01 refused as {self.zarc['Y-SUR-01'][4].refusal!r}")
        self.assertEqual(self.permissive["Y-SUR-02"], "ACCEPTS",
                         f"{SINGLE_SIDE}: the permissive reader hands back a string carrying "
                         f"the surrogate, which is what {CLAUSE} refuses to encode")

    def test_the_reference_limits_are_measured_but_not_counted_as_dialect(self):
        # The clause names 1 MiB, 48 levels and 50,000 nodes, then says they are authoring
        # tool limits. Measured here, recorded so a constant drift is caught, never reported
        # as dialect conformance.
        self.assertEqual((MAX_BYTES, MAX_DEPTH, MAX_NODES), (1_048_576, 48, 50_000))
        limits = [row for row in self.cases if row["mandate"] == "REFERENCE_LIMIT"]
        self.assertEqual(len(limits), self.document["counts"]["by_mandate"]["REFERENCE_LIMIT"])
        for row in limits:
            outcome, stage, message, _, _err = self.zarc[row["id"]]
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(outcome, row["expect"]["zarc"]["outcome"],
                                 f"{row['id']} ({row['construct']}): {message!r}")
                if outcome == "REFUSE":
                    self.assertEqual(stage, row["expect"]["zarc"]["stage"])
        self.assertEqual(self.zarc["Y-LIM-01"][0], "ACCEPT")
        self.assertEqual(self.zarc["Y-LIM-02"][0], "REFUSE")
        self.assertEqual(self.zarc["Y-LIM-04"][1], BYTE_INTAKE)
        self.assertNotIn("REFERENCE_LIMIT", [row["class"] for row in self.cases
                                             if row["mandate"] == "MANDATED"])

    # -- recorded-agreement and cross-reader claims --------------------------------------------

    def test_the_recorded_agreement_labels_match_the_measured_zarc_rows(self):
        # The studio column is a recorded expectation from the set's authoring, not a
        # re-measurement: ZARC is measured live here, and the set's own agreement labels
        # are checked for self-consistency. Rows where the readers genuinely differ are
        # recorded rather than reconciled.
        agreed = 0
        divergent = []
        for row in self.cases:
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertEqual(self.zarc[row["id"]][0], row["expect"]["zarc"]["outcome"],
                                 f"{row['id']}: the reader moved away from the shared set")
                same = row["expect"]["zarc"]["outcome"] == row["expect"]["studio"]["outcome"]
                recorded = True if row["divergence"] is None else row["divergence"]["same_outcome"]
                self.assertEqual(recorded, same, f"{row['id']}: the set mislabels the agreement")
                if same:
                    agreed += 1
                else:
                    divergent.append(row["id"])
                if row["mandate"] == "MANDATED":
                    self.assertTrue(same, f"{row['id']}: a class {CLAUSE} mandates must not "
                                          "diverge between the two controlled readers")
        self.assertEqual(agreed, self.document["counts"]["same_outcome_rows"])
        self.assertEqual(sorted(divergent), sorted(DIVERGENT_IDS))
        self.assertEqual(len(divergent), self.document["counts"]["divergent_rows"])
        for row_id in divergent:
            self.assertEqual(self.by_id[row_id]["mandate"], "NOT_NAMED_BY_CLAUSE",
                             f"{row_id} diverges on {CLAUSE} while marked mandated")

    def test_the_delegated_share_of_the_refusals_is_the_recorded_count(self):
        # How much of this coverage is ZARC's own rule? If a reader swap moves a refusal into
        # the library, or out of it, this count moves and the register text has to change.
        stages = {}
        for row in self.cases:
            outcome, stage, _, _, _err = self.zarc[row["id"]]
            if outcome == "REFUSE":
                stages[stage] = stages.get(stage, 0) + 1
        self.assertEqual(sum(stages.values()),
                         self.document["counts"]["by_outcome"]["REFUSE"])
        self.assertEqual(stages.get(THIRD_PARTY_READER, 0),
                         self.document["counts"]["refusals_delegated_to_the_third_party_reader"],
                         f"{CLAUSE}: the delegated share changed: {stages}")
        self.assertGreaterEqual(stages.get(OWN_RULE, 0), 25,
                                f"{CLAUSE}: only {stages.get(OWN_RULE, 0)} refusals are this "
                                f"repository's own rule: {stages}")

    def test_the_json_leg_of_the_clause_is_reused_from_the_frozen_vector_set(self):
        # No private copy: the shared vectors are the input, read from the same file both
        # repositories pin, and the two strict readers inside ZARC agree row by row.
        self.assertEqual(hashlib.sha256(VECTORS_PATH.read_bytes()).hexdigest(), VECTORS_SHA256)
        self.assertEqual(self.document["companion"]["sha256"], VECTORS_SHA256)
        self.assertEqual(self.document["companion"]["path"],
                         "tests/fixtures/oaif-200/vectors.json")
        by_id = {row["id"]: row for row in self.vectors["vectors"]}
        rules = self.vectors["rules"]
        checked = 0
        for class_name, ids in self.document["companion"]["reused"].items():
            for vector_id in ids:
                with self.subTest(vector=vector_id, cls=class_name, clause=CLAUSE):
                    row = by_id[vector_id]
                    want = "REFUSE" if row["class"] == "read_refusal" else "ACCEPT"
                    for rule_id in row["rules"]:
                        self.assertEqual(rules[rule_id]["source"], CLAUSE_SOURCE,
                                         f"{vector_id} is reused for {class_name} but is pinned "
                                         "to a different clause")
                    source_outcome = measure_json(row["input_text"])[0]
                    authority_outcome = measure_authority(row["input_text"])[0]
                    self.assertEqual(source_outcome, want,
                                     f"{vector_id}: the consumer path says {source_outcome}, "
                                     f"the set expects {want} for {CLAUSE}")
                    self.assertEqual(authority_outcome, want,
                                     f"{vector_id}: ZARC's two strict readers disagree on {CLAUSE}")
                    checked += 1
        self.assertEqual(checked, sum(len(ids) for ids in
                                      self.document["companion"]["reused"].values()))
        self.assertGreaterEqual(checked, 7)

    def test_the_json_surrogate_refusal_lives_in_the_tree_walk_not_the_parser(self):
        # Recorded because a checkbox would hide it: the consumer's JSON parser admits the
        # lone surrogate in R-07 and the structural walk is what refuses it, so a caller that
        # skips that walk round-trips input core.md:24 forbids.
        row = {v["id"]: v for v in self.vectors["vectors"]}["R-07"]
        self.assertEqual(row["input_text"], '{"s":"\\ud800"}')
        value = parse_json(row["input_text"])
        self.assertIn("\ud800", value["s"])
        with self.assertRaises(SourceError) as caught:
            check_tree(value)
        self.assertIn("surrogate", str(caught.exception))
        outcome, stage, _ = measure_json(row["input_text"])
        self.assertEqual((outcome, stage), ("REFUSE", CHECK_TREE))

    def test_no_refusal_row_is_credited_to_an_unavailable_tool(self):
        # SourceToolUnavailable subclasses SourceError, so a bare assertRaises would pass in
        # an environment with no YAML library at all.
        for row in self.cases:
            if row["expect"]["zarc"]["outcome"] != "REFUSE":
                continue
            with self.subTest(case=row["id"], clause=CLAUSE):
                self.assertTrue(self.zarc[row["id"]][2], f"{row['id']} refused silently")
                self.assertNotIn("not installed", self.zarc[row["id"]][2].lower())
        marker = SourceToolUnavailable("a refusal that is only a missing dependency")
        self.assertIsInstance(marker, SourceError,
                              f"{CLAUSE}: the vacuity risk this guard exists for is real")


if __name__ == "__main__":
    unittest.main()
