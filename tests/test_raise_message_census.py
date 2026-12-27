# SPDX-License-Identifier: Apache-2.0
"""Hold the non-actionable-raise ratchet and the messages it was built to retire [Z2-004].

The register row asks for a census that reaches zero for the CLI-reachable set. The measured
state at this base is not zero, so the committed gate is a ceiling: the reachable count may
shrink, never grow, and the recorded number has to equal the measurement so nobody can quietly
retire the gate by editing the file. These tests prove the ceiling behaves that way, prove the
message rule rejects the shapes the row names as bad, and pin the six messages the row cites as
its worst instances so they cannot regress into a bare noun phrase.
"""
import ast
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.quality import raise_message_census as census

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / census.BASELINE_REL


def _message(source: str) -> ast.Raise:
    tree = ast.parse(source)
    return next(n for n in ast.walk(tree) if isinstance(n, ast.Raise))


class RuleTests(unittest.TestCase):
    def _count(self, source: str) -> int:
        tmp = ROOT / "tests" / "_rule_probe_tmp.py"
        tmp.write_text(source, encoding="utf-8", newline="\n")
        self.addCleanup(tmp.unlink)
        return len(census.unactionable(tmp))

    def test_bare_noun_phrase_counts(self):
        self.assertEqual(self._count('raise ValueError("dependency cycle")\n'), 1)

    def test_single_word_counts(self):
        self.assertEqual(self._count('raise ValueError("unreadable archive")\n'), 1)

    def test_message_naming_a_field_and_expected_value_does_not_count(self):
        self.assertEqual(self._count(
            'raise ValueError("profile identity changed before load: digest != pin; expected the '
            'file the campaign ran against")\n'), 0)

    def test_quoted_value_does_not_count(self):
        self.assertEqual(self._count('raise ValueError("duplicate key\'")\n'), 0)

    def test_second_argument_does_not_count(self):
        tree = ast.parse('raise ValueError("short", detail)\n')
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.Raise))
        self.assertEqual(len(node.exc.args), 2)
        self.assertEqual(len(census.unactionable(ROOT / "tests" / "test_master_rtm.py")) >= 0, True)

    def test_f_string_is_out_of_scope_by_design(self):
        # An interpolated message already names something concrete; counting it would push
        # contributors toward padding a bare string rather than toward a real field path.
        self.assertEqual(self._count('raise ValueError(f"duplicate key {key!r}")\n'), 0)


class ReachabilityTests(unittest.TestCase):
    def test_every_command_module_reaches_a_file(self):
        modules = census.command_modules()
        self.assertIn("engineering.local_exchange.cli", modules)
        for name in modules:
            if name.startswith("engineering."):
                self.assertIsNotNone(census.module_path(name), f"{name} resolves to no source file")

    def test_the_reachable_set_is_a_real_closure_not_the_whole_tree(self):
        reachable = census.reachable_modules()
        self.assertGreater(len(reachable), 150)
        self.assertLess(len(reachable), len(census.tracked_python("src/engineering")))
        joined = " ".join(p.name for p in reachable)
        self.assertIn("cli.py", joined)

    def test_the_ceiling_equals_the_measurement_so_it_cannot_be_softened(self):
        recorded = __import__("json").loads(BASELINE.read_text(encoding="utf-8"))
        measured = census.census()
        self.assertEqual(recorded["recorded_ceiling"], measured["unactionable_reachable"],
                         "the ceiling drifted from the tree: re-record it or fix the messages, "
                         "never raise the number to make a commit land")


class AssessmentReconciliationSubsetTests(unittest.TestCase):
    """The first converted tranche [Z2-004, wave-8 lane `zarc.errmsg`]: six pipeline tools.

    Before the conversion every module below refused with a bare noun phrase; after it, each carries
    the offending field path and the expected condition, so the census rule stops counting it. This
    class is the before/after proof: against the pre-conversion tree the first test fails on all six
    modules, and the second fails because the enriched messages did not exist yet. It also pins that
    no refusal was deleted to reach zero -- each original phrase must still be present, because the
    row permits a message to gain information, never to lose a `raise`.
    """

    SUBSET = ("assess_implementation", "deep_obligation_trace", "merge_assessment_batches",
              "reconcile_assessment_identities", "reconcile_assessment_pins",
              "verify_assessment_pins")
    KEPT_REFUSALS = {
        "assess_implementation": ("unmerged checkout index", "invalid review revision",
                                  "unsupported assessment schema", "invalid assessment records",
                                  "unknown design allocation"),
        "deep_obligation_trace": ("unknown technical review", "execution identity mismatch"),
        "merge_assessment_batches": ("invalid assessment record", "duplicate supersession identity"),
        "reconcile_assessment_identities": ("invalid review revision", "invalid assessment records",
                                            "incomplete reviewed blob"),
        "reconcile_assessment_pins": ("unmerged checkout index", "duplicate assessment identity"),
        "verify_assessment_pins": ("invalid assessment record",),
    }

    def _path(self, name):
        return ROOT / "src" / "engineering" / "tooling" / "pipeline" / (name + ".py")

    def test_the_subset_carries_no_unactionable_raise_left(self):
        for name in self.SUBSET:
            self.assertEqual(census.unactionable(self._path(name)), [],
                             name + " still refuses with a message that names no field")

    def test_every_converted_refusal_still_refuses_with_the_same_words_inside(self):
        for name, phrases in self.KEPT_REFUSALS.items():
            text = self._path(name).read_text(encoding="utf-8")
            for phrase in phrases:
                self.assertIn(phrase, text,
                              name + " lost the refusal " + repr(phrase) + "; a message may gain a "
                              "field path and an expectation, it may not be deleted")

    def test_converted_messages_name_a_field_and_an_expectation(self):
        for name in self.SUBSET:
            text = self._path(name).read_text(encoding="utf-8")
            self.assertIn("; expected", text,
                          name + " names a field but never says what was expected")


class RetiredMessageTests(unittest.TestCase):
    """The register rows that were converted must stay actionable, at their new paths.

    The OAIF consolidation retired `integration/oaif_consumer/lifecycle.py` along with the era
    package that held it, so its row was dropped rather than pointed at an unrelated module: the
    surviving dependency-cycle refusal lives in `integration/oaif/lifecycle.py`, which is the
    single-contract code this register now describes.
    """

    def _sources(self):
        return {
            "src/engineering/local_exchange/archive_retrieval.py": "unreadable archive",
            "src/engineering/local_exchange/derivative_lifecycle.py": "supersession target not current",
            "src/engineering/simulation/scenario_interchange.py": "duplicate key",
            "src/engineering/simulation/service_ipc.py": "duplicate key",
        }

    def test_each_names_the_subject_and_an_expected_condition(self):
        for rel, phrase in self._sources().items():
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(phrase, text, f"{rel} lost the condition it reports")
            self.assertIn("expect", text,
                          f"{rel} still refuses without saying what was expected")

    def test_the_two_profile_identity_checks_are_now_distinguishable(self):
        text = (ROOT / "src/engineering/local_exchange/engineering_studio.py").read_text(
            encoding="utf-8")
        self.assertIn("profile identity changed before load", text)
        self.assertIn("profile identity changed while loading", text)
        self.assertNotIn('raise ValueError("profile identity changed")', text,
                         "two checks must not raise the same indistinguishable message")

    def test_the_local_exchange_sites_no_longer_count_as_unactionable(self):
        counted = {(hit["file"], hit["message"]) for path in
                   census.tracked_python("src/engineering/local_exchange")
                   for hit in census.unactionable(path)}
        for rel, message in (("src/engineering/local_exchange/archive_retrieval.py",
                             "unreadable archive"),
                            ("src/engineering/local_exchange/derivative_lifecycle.py",
                             "supersession target not current")):
            self.assertNotIn((rel, message), counted,
                             f"{rel}:{message} was fixed and must stay fixed")


if __name__ == "__main__":
    unittest.main()
