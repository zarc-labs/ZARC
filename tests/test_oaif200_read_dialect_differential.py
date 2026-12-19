# SPDX-License-Identifier: Apache-2.0
"""Differential gate for the OAIF 2.0.0 read dialect (resolves RI-15).

RI-15 recorded that ZARC carried two independent implementations of the
``specification/core.md:24`` read dialect and that no test fed one refusal vector to
more than one reader, so a divergence between them was silent. The owner authorised
resolving it. The resolution has two halves, and this file is the half that has to keep
working:

1. one named authority - ``engineering.integration.oaif_candidate.source``, designated
   in ``engineering/tooling/verification/oaif_read_dialect_readers.py`` on the clause
   coverage recorded there;
2. a differential matrix that feeds the same input to every live reader and fails if the
   verdict, the cited clause or the refusal code differs.

Everything asserted here cites ``docs/upstream/oaif-2.0.0/specification/core.md``.
``tests/fixtures/oaif-200/vectors.json`` is read and never written: its byte identity
with ZARC-Studio is the campaign's centerpiece (blob ``e97b5d64``, sha256
``7df67c78...638993``, 26,571 bytes), and this suite proves the designated authority
satisfies the published ``error_contains`` needles without having generated them.

Named limitation, stated rather than hidden: of the readers registered today, only the
authority claims the YAML source form, so the YAML leg of the matrix proves that the
authority's YAML refusals carry the clause. It is not yet a cross-reader agreement
proof. It becomes one automatically when a second YAML reader is registered - the
registry-completeness tests below are what make "registered" unavoidable.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

from engineering.tooling.verification import oaif_read_dialect_readers as CENSUS
from engineering.tooling.verification import oaif_candidate_authority as campaign

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests/fixtures/oaif-200/vectors.json"
FIXTURE_SHA256 = ("7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993")
FIXTURE_BYTES = 26_571

# core.md:24 refuses ``-0`` through "Only ... canonical integer tokens are implicitly
# interpreted"; this is the pair the two readers RI-15 found disagreed about.
SIGNED_ZERO = {"json": '{"n":-0}', "yaml": "n: -0\n"}
# core.md:24 "Structural integer tokens are restricted to +/- (2^53-1)": the admitted
# boundary and the first refusal past it on the negative side.
RANGE_PAIR = {"accept": '{"n":9007199254740991}', "refuse": '{"n":-9007199254740992}'}

# YAML-native counterparts, one per refusal the frozen vector set exercises on the JSON
# leg. core.md:24 admits these forms, and they are what distinguishes a YAML reader from
# a JSON reader handed YAML text that happens to parse.
YAML_REFUSALS = (
    ("Y-DUP", "core.md:24", "duplicate member", "a: 1\na: 2\n"),
    ("Y-DECIMAL", "core.md:24", "non-integer structural number", "a: 1.50\n"),
    ("Y-EXPONENT", "core.md:24", "non-integer structural number", "a: 1e3\n"),
    ("Y-RANGE", "core.md:24", "exceeds", "a: 9007199254740992\n"),
    ("Y-NONFINITE", "core.md:24", "nonstandard constant", "a: -.inf\n"),
    ("Y-ANCHOR", "core.md:24", "anchors, aliases and explicit YAML tags", "a: &x 1\nb: *x\n"),
    ("Y-DIRECTIVE", "core.md:24", "directives are not supported", "%YAML 1.2\n---\na: 1\n"),
    ("Y-MULTI", "core.md:24", "multiple documents", "a: 1\n---\na: 2\n"),
    ("Y-KEYTYPE", "core.md:24", "mapping keys must be strings", "{1: a}\n"),
)


def verdict(callable_, text):
    """(outcome, clause, refusal, message) for one read attempt.

    The clause and the refusal code are what make the comparison mean something: two
    readers that both raise but cite different lines of ``core.md`` disagree about which
    obligation the input violates, which RI-15 was exactly about.
    """
    try:
        callable_(text)
        return ("ACCEPT", "", "", "")
    except Exception as exc:  # noqa: BLE001 - the whole point is to capture the refusal
        clause = getattr(exc, "clause", None)
        refusal = getattr(exc, "refusal", None)
        return ("REFUSE",
                clause if isinstance(clause, str) else f"<no clause: {type(exc).__name__}>",
                refusal if isinstance(refusal, str) else f"<no code: {type(exc).__name__}>",
                str(exc))


class CensusTests(unittest.TestCase):
    """The reader list is derived from the tree, so a new reader cannot be omitted."""

    def test_the_fixture_is_the_byte_identical_shared_set(self):
        raw = FIXTURE.read_bytes()
        self.assertEqual(len(raw), FIXTURE_BYTES)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), FIXTURE_SHA256,
                         "the shared vector set changed; its identity with ZARC-Studio is "
                         "the campaign centerpiece and this suite must not be the cause")

    def test_the_designated_authority_is_the_only_self_implemented_dialect_reader(self):
        discovered = CENSUS.discover()
        self.assertIn(CENSUS.AUTHORITY_FILE, discovered,
                      f"positive control failed: {CENSUS.AUTHORITY_FILE} is not discovered "
                      f"by the fingerprint scan, so an empty result below would be vacuous "
                      f"(markers seen: {discovered})")
        self.assertEqual(CENSUS.classification_gap(), [],
                         "a second independent implementation of the core.md:24 read "
                         "dialect appeared. RI-15 was resolved by naming one authority; "
                         "either route the new module's read path through "
                         f"{CENSUS.AUTHORITY_MODULE} or record, in "
                         f"{CENSUS.__file__}, the technical reason two readers must "
                         f"coexist. Offender(s): "
                         f"{[(p, discovered[p]) for p in CENSUS.classification_gap()]}")

    def test_every_registered_reader_is_importable_and_offers_its_claimed_forms(self):
        for reader in CENSUS.READERS:
            with self.subTest(reader=reader.name):
                CENSUS.load(reader)
                self.assertTrue(reader.forms(), f"{reader.name} claims no source form")
                self.assertIn(reader.role, {"authority", "delegates"})

    def test_exactly_one_registered_reader_is_the_authority(self):
        authorities = [reader for reader in CENSUS.READERS if reader.role == "authority"]
        self.assertEqual(len(authorities), 1,
                         f"the dialect must have one named authority, found "
                         f"{[r.module for r in authorities]}")
        self.assertEqual(authorities[0].module, CENSUS.AUTHORITY_MODULE)
        self.assertEqual(authorities[0].name, CENSUS.authority().name)
        # The designation has to be the module discovery actually points at, not a claim
        # beside it: whatever implements the dialect must be the thing called authority.
        discovered = {CENSUS.dotted(path) for path in CENSUS.discover()}
        self.assertEqual(discovered, {CENSUS.AUTHORITY_MODULE},
                         f"discovery names {sorted(discovered)} as self-implemented readers "
                         f"but the census designates {CENSUS.AUTHORITY_MODULE}")

    def test_the_non_reader_exclusions_still_hold(self):
        # An exclusion is a claim about the tree, so it is re-measured rather than kept
        # because it was once true.
        for row in CENSUS.NON_READERS:
            with self.subTest(module=row["module"]):
                path = CENSUS.module_path(row["module"])
                markers = CENSUS.markers_for(path)
                self.assertLess(
                    len(markers), CENSUS.MIN_INDEPENDENT_MARKERS,
                    f"{row['module']} now carries {sorted(markers)}; it has begun "
                    f"implementing the core.md:24 dialect itself, so the census exclusion "
                    f"is false. Either delegate it to the authority or promote it into "
                    f"CENSUS.READERS so the matrix covers it. Reason recorded: {row['reason']}")
                self.assertTrue(row["reads"] and row["reason"])

    def test_the_delegating_reader_defines_no_dialect_rules_of_its_own(self):
        # The differential matrix compares verdicts, which is weaker than this: a reader
        # that cannot diverge structurally cannot diverge at all.
        path = CENSUS.module_path("engineering.tooling.verification.oaif_candidate_authority")
        text = path.read_text(encoding="utf-8")
        for fingerprint in ("object_pairs_hook", "parse_float", "parse_constant", "2 ** 53"):
            self.assertNotIn(fingerprint, text,
                             f"{fingerprint} reappeared in {path.name}: that module would "
                             f"again hold a private copy of a core.md:24 rule, which is the "
                             f"duplication RI-15 recorded")
        self.assertIn("read_dialect.read_json_source", text)


class DifferentialMatrixTests(unittest.TestCase):
    """Every live reader gets the same input and must reach the same conclusion."""

    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.vectors = [v for v in cls.document["vectors"] if v["class"] in CENSUS.VECTOR_CLASSES]
        cls.authority_module = CENSUS.load(CENSUS.authority())

    def _json_readers(self):
        return [(reader, CENSUS.load(reader)) for reader in CENSUS.READERS
                if reader.json_entry]

    def test_the_matrix_covers_the_published_refusal_and_acceptance_vectors(self):
        self.assertEqual(len([v for v in self.vectors if v["class"] == "read_refusal"]), 8,
                         "the frozen set's eight refusal vectors are the matrix input")
        self.assertEqual(len([v for v in self.vectors if v["class"] == "read_acceptance"]), 1)

    def test_readers_agree_on_every_vector_input(self):
        readers = self._json_readers()
        self.assertGreaterEqual(len(readers), 2,
                                "with fewer than two readers this suite asserts nothing "
                                "about agreement; the census is the place to fix that")
        for vector in self.vectors:
            outcomes = {}
            for reader, module in readers:
                outcomes[reader.name] = verdict(getattr(module, reader.json_entry),
                                                vector["input_text"])
            expected = outcomes[readers[0][0].name]
            with self.subTest(vector=vector["id"], rules=vector["rules"]):
                # The message is not compared: each reader exposes its own error type, so
                # the prefixes differ by design. What must agree is the verdict, the clause
                # cited and the refusal code.
                self.assertEqual(len({outcome[:3] for outcome in outcomes.values()}), 1,
                                 f"the readers disagree about {vector['id']} "
                                 f"({vector['title']}): {outcomes}")
                # The vector's own expectation, not the majority opinion, is the standard.
                if vector["class"] == "read_refusal":
                    self.assertEqual(expected[0], "REFUSE",
                                     f"{vector['id']} was accepted: {outcomes}")
                    self.assertEqual(expected[1], CENSUS.READ_DIALECT_CLAUSE,
                                     f"{vector['id']} was refused without citing the "
                                     f"clause that forbids it: {outcomes}")
                else:
                    self.assertEqual(expected[0], "ACCEPT", f"{vector['id']} was refused")

    def test_readers_refuse_with_the_vocabulary_the_shared_set_published(self):
        # vectors.json is byte-shared with ZARC-Studio and records ``error_contains``
        # needles. The designated authority has to satisfy them even though it did not
        # write them, or the cross-repo set describes a reader nobody ships.
        readers = self._json_readers()
        refusals = [v for v in self.vectors if v["class"] == "read_refusal"]
        self.assertTrue(refusals)
        for vector in refusals:
            needle = vector["expect"]["error_contains"]
            for reader, module in readers:
                with self.subTest(vector=vector["id"], reader=reader.name):
                    try:
                        getattr(module, reader.json_entry)(vector["input_text"])
                    except Exception as exc:  # noqa: BLE001
                        self.assertIn(needle, str(exc),
                                      f"{reader.name} refused {vector['id']} for "
                                      f"{str(exc)[:160]!r}, which does not contain the "
                                      f"needle the shared set publishes ({needle!r})")
                    else:
                        self.fail(f"{reader.name} accepted {vector['id']}")

    def test_the_integer_boundary_pair_is_judged_alike(self):
        readers = self._json_readers()
        for reader, module in readers:
            with self.subTest(reader=reader.name, case="in-range boundary"):
                self.assertEqual(verdict(getattr(module, reader.json_entry),
                                         RANGE_PAIR["accept"])[0], "ACCEPT")
            with self.subTest(reader=reader.name, case="past the negative bound"):
                outcome = verdict(getattr(module, reader.json_entry), RANGE_PAIR["refuse"])
                self.assertEqual(outcome[0], "REFUSE")
                self.assertEqual(outcome[1], CENSUS.READ_DIALECT_CLAUSE)
                self.assertEqual(outcome[2], "integer-range")

    def test_minus_zero_is_refused_by_every_reader(self):
        # RI-15's measured divergence: source.py refused -0 as a noncanonical integer
        # token and the campaign authority accepted it as 0. Recorded in
        # CENSUS.KNOWN_DIVERGENCE; if either side regresses this is the test that says so.
        self.assertEqual(CENSUS.KNOWN_DIVERGENCE["token"], "-0")
        for reader, module in self._json_readers():
            with self.subTest(reader=reader.name, form="json"):
                outcome = verdict(getattr(module, reader.json_entry), SIGNED_ZERO["json"])
                self.assertEqual(outcome[0], "REFUSE",
                                 f"{reader.name} accepted -0; core.md:24 interprets only "
                                 f"canonical integer tokens")
                self.assertEqual(outcome[1], CENSUS.READ_DIALECT_CLAUSE)
                self.assertEqual(outcome[2], "noncanonical-integer")

    def test_the_yaml_leg_is_covered_as_far_as_the_tree_allows(self):
        """Compare YAML verdicts across readers, and state the gap when there is one.

        This asserts the strongest claim the tree supports and never less: with two or
        more registered YAML readers it requires agreement, and while only the authority
        claims the YAML form it requires the registration to be exactly that, so the
        gap is a measured fact in the test body rather than an omission.
        """
        yaml_readers = [(reader, CENSUS.load(reader)) for reader in CENSUS.READERS
                        if reader.yaml_entry]
        self.assertTrue(yaml_readers, "no registered reader claims the YAML source form "
                                      "of core.md:24, so half the clause is untested")
        if len(yaml_readers) == 1:
            self.assertEqual([reader.name for reader, _ in yaml_readers],
                             [CENSUS.authority().name],
                             "the sole YAML reader is not the designated authority, which "
                             "means the authority does not cover the YAML form")
            return
        vectors = [(v_id, text) for v_id, _c, _n, text in YAML_REFUSALS]
        vectors += [("Y-NEG0", SIGNED_ZERO["yaml"]),
                    ("Y-RANGE-ACCEPT", "n: 9007199254740991\n")]
        for vector_id, text in vectors:
            outcomes = {reader.name: verdict(getattr(module, reader.yaml_entry), text)
                        for reader, module in yaml_readers}
            with self.subTest(vector=vector_id):
                self.assertEqual(len({tuple(v[:3]) for v in outcomes.values()}), 1,
                                 f"the YAML readers disagree about {vector_id}: {outcomes}")

    def test_the_authority_cites_the_clause_on_every_yaml_refusal(self):
        reader = CENSUS.authority()
        module = CENSUS.load(reader)
        call = getattr(module, reader.yaml_entry)
        for vector_id, clause, needle, text in YAML_REFUSALS:
            with self.subTest(vector=vector_id):
                outcome = verdict(call, text)
                self.assertEqual(outcome[0], "REFUSE", f"{vector_id} was accepted: {text!r}")
                self.assertEqual(outcome[1], clause,
                                 f"{vector_id} refused without citing {clause}: {outcome[:3]}")
                self.assertIn(needle, outcome[3],
                              f"{vector_id} cited the clause but reported {outcome[3][:160]!r}, "
                              f"which does not name the obligation the clause states")
        signed_zero = verdict(call, SIGNED_ZERO["yaml"])
        self.assertEqual(signed_zero[0], "REFUSE", "-0 was accepted as a YAML plain scalar")
        self.assertEqual(signed_zero[2], "noncanonical-integer")
        accepted = verdict(call, "n: 9007199254740991\n")
        self.assertEqual(accepted[0], "ACCEPT", f"the in-range boundary was refused: {accepted}")


class LayeringTests(unittest.TestCase):
    """The designation is recorded where package_layering can see the direction."""

    def setUp(self):
        self.model = json.loads(CENSUS.LAYERING_MODEL.read_text(encoding="utf-8"))

    def test_the_delegation_edge_is_declared_and_names_the_authority(self):
        edge = self.model["edges"].get(CENSUS.AUTHORITY_EDGE)
        self.assertIsNotNone(
            edge, f"{CENSUS.AUTHORITY_EDGE} is not in the layering model; run "
                  f"`python -m engineering.tooling.architecture.package_layering --update` "
                  f"so the real import direction is recorded")
        self.assertIn("core.md", edge["note"])
        self.assertIn("read dialect", edge["note"])
        self.assertIn(CENSUS.authority().module, edge["note"])

    def test_the_authority_does_not_import_from_a_consumer_band(self):
        self.assertNotIn(CENSUS.FORBIDDEN_REVERSE_EDGE, self.model["edges"],
                         "the read-dialect authority now imports from the tooling band it "
                         "is consumed by; that inverts the designation and would be a cycle")
        text = CENSUS.module_path(CENSUS.AUTHORITY_MODULE).read_text(encoding="utf-8")
        for upward in ("engineering.tooling", "engineering.integration.oaif_consumer",
                       "engineering.platform", "engineering.services", "engineering.simulation"):
            self.assertNotIn(upward, text,
                             f"the authority imports {upward}, which is a consumer band; "
                             f"core.md:24 has one authority and it may not depend on its "
                             f"readers")

    def test_the_module_graph_stays_acyclic_and_the_model_is_consistent(self):
        from engineering.tooling.architecture import package_layering
        errors, _counts, _model = package_layering.check(REPO)
        self.assertEqual(errors, [], "package_layering --check disagrees with the tree")
        cycles = package_layering.module_cycles(
            package_layering.module_graph(REPO / "src" / "engineering"))
        self.assertEqual(cycles, [], f"module-level import cycles: {cycles}")

    def test_the_campaign_authority_module_records_its_scope(self):
        text = CENSUS.module_path(campaign.__name__).read_text(encoding="utf-8")
        self.assertIn("SCOPE", text, "the module must state what it owns and what it does not")
        self.assertIn(CENSUS.AUTHORITY_MODULE, text)
        self.assertLess(text.index("SCOPE"), text.index("class RuleRefusal"),
                        "the scope statement belongs above the read path it qualifies")


if __name__ == "__main__":
    unittest.main()
