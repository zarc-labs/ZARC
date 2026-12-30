# SPDX-License-Identifier: Apache-2.0
"""Pin the single-source identity of the synthetic-observation replay schema.

`engineering.local_exchange.replay_schema` is the one place the replay report schema
name is written down; the replay executor and the regression link both import it so a
digest-bound replay and its reproduction export cannot drift to different identities.
The module itself defines no functions -- its testable surface is the constant's exact
value, its shape as a repository schema name, and the refusal behavior the consumers
key on that exact value: a replay report whose schema (or acceptance marker) differs
by one character is rejected by the binding check, never silently relabelled.
"""
import re
import unittest
from pathlib import Path

from engineering.local_exchange import incident_reproduction, observation_replay
from engineering.local_exchange.replay_schema import SCENARIO
from engineering.local_exchange.serialization import sha256_object

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_GRAMMAR = re.compile(r"^zarc\.[a-z][a-z0-9.-]*/[1-9][0-9]*$")
PACKAGE_SHA = "a" * 64


def signed_replay(report):
    return {"body": report, "sha256": sha256_object(report)}


def well_formed_report(**overrides):
    report = {"schema": SCENARIO, "acceptance": "NOT RUN",
              "reproduction_sha256": PACKAGE_SHA,
              "outputs": [{"id": "s1", "generation": 0}]}
    report.update(overrides)
    return report


class ReplaySchemaIdentityTests(unittest.TestCase):
    def test_scenario_value_is_pinned_exactly(self):
        self.assertEqual(SCENARIO, "zarc.synthetic-observation-replay/1")
        self.assertIsInstance(SCENARIO, str)

    def test_scenario_matches_the_repository_schema_grammar(self):
        self.assertIsNotNone(SCHEMA_GRAMMAR.match(SCENARIO),
                             f"{SCENARIO!r} is not a zarc.<family>/<version> schema name")

    def test_schema_name_is_written_down_exactly_once_under_src(self):
        holders = []
        for path in sorted((ROOT / "src").rglob("*.py")):
            if SCENARIO in path.read_text(encoding="utf-8", errors="replace"):
                holders.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(holders, ["src/engineering/local_exchange/replay_schema.py"],
                         "the replay schema name was re-declared outside its single source")

    def test_both_consumers_hold_the_same_object_not_a_copy(self):
        self.assertIs(observation_replay.SCENARIO, SCENARIO)
        self.assertIs(incident_reproduction.REPLAY_SCHEMA, SCENARIO)


class ReplaySchemaBindingTests(unittest.TestCase):
    """The binding check is where the constant earns its keep: exact equality only."""

    def bind(self, report):
        body = {"stimuli": [{"id": "s1"}]}
        return incident_reproduction._replay_binding(
            signed_replay(report), PACKAGE_SHA, body)

    def test_well_formed_report_binds_and_returns_the_report(self):
        report = well_formed_report()
        self.assertIs(self.bind(report), report)

    def test_foreign_or_mutated_schema_tokens_are_refused(self):
        cases = {
            "missing": lambda r: r.pop("schema"),
            "none": lambda r: r.update(schema=None),
            "empty": lambda r: r.update(schema=""),
            "version_bump": lambda r: r.update(schema="zarc.synthetic-observation-replay/2"),
            "near_miss_case": lambda r: r.update(
                schema="zarc.Synthetic-Observation-Replay/1"),
            "near_miss_prefix": lambda r: r.update(
                schema="zarc.synthetic-observation-replay/10"),
            "acceptance_claim": lambda r: r.update(acceptance="RUN"),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                report = well_formed_report()
                mutate(report)
                with self.assertRaisesRegex(ValueError, "invalid replay identity"):
                    self.bind(report)

    def test_tampered_digest_and_foreign_binding_are_refused(self):
        report = well_formed_report()
        with self.assertRaisesRegex(ValueError, "invalid replay digest"):
            incident_reproduction._replay_binding(
                {"body": report, "sha256": "0" * 64}, PACKAGE_SHA,
                {"stimuli": [{"id": "s1"}]})
        with self.assertRaisesRegex(ValueError, "does not bind to the linked reproduction"):
            self.bind(well_formed_report(reproduction_sha256="b" * 64))

    def test_outputs_must_cover_the_exported_stimuli_exactly(self):
        for outputs in ([], [{"id": "other", "generation": 0}],
                        [{"id": "s1", "generation": 1}]):
            with self.subTest(outputs=len(outputs)):
                with self.assertRaisesRegex(ValueError, "outputs do not cover"):
                    self.bind(well_formed_report(outputs=outputs))


if __name__ == "__main__":
    unittest.main()
