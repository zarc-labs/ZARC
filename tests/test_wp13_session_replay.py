# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance leg five: synthetic session replay on the declared sequence/time basis.

Mandate 7(j), ZARC side. The session is a hand-authored synthetic fixture (this lane's Apache-2.0
header covers it; it declares no relation to any real product capture). The expected transcript
below is LITERAL in this file -- derived by hand from the published anchor parameters and the
documented rules (zero drift means `reference_ms == local`, uncertainty stays at the base value,
quality labels follow the SYNCHRONIZED/HOLDOVER/LOST definitions) -- never copied from a run of
the implementation under test. Tolerances: none. The mandate allows tolerances only where
justified; a deterministic synthetic session with zero drift has no measurement noise, so every
comparison below is exact equality. The Studio-side replay of the same pinned fixture is recorded
as NEEDS-INTEGRATION (Studio-wp13 lane); until it runs, matrix row j is PARTIAL, not DONE.
"""
from __future__ import annotations

import copy
import importlib
import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

L = importlib.import_module("engineering.integration.oaif.lifecycle")
O = importlib.import_module("engineering.integration.oaif.observation")

PRODUCER = "org.example.studio-replay"
EPOCH = "epoch1"
DOMAIN = "domain1"


def record(sequence: int, timestamp_ms: int, **overrides) -> dict:
    base = {"contract": O.OBSERVATION_CONTRACT, "major": 1, "minor": 0,
            "producer": PRODUCER, "epoch": EPOCH, "clock_domain": DOMAIN,
            "sequence": sequence, "timestamp_ms": timestamp_ms,
            "quality": "synchronized", "uncertainty_us": 0, "status": "available",
            "value_ppm": sequence, "unit": "1", "mandatory": []}
    base.update(overrides)
    return base


#: Hand-derived expectations for the declared replay, literal on purpose.
DECLARED_READINGS = (0, 50, 100, 150)
DECLINED_TRANSCRIPT = [
    {"sequence": index + 1, "timestamp_ms": stamp, "quality": "SYNCHRONIZED",
     "reference_ms": stamp, "uncertainty_us": 0}
    for index, stamp in enumerate(DECLARED_READINGS)
]


class SyntheticSessionReplayTests(unittest.TestCase):
    def test_the_declared_sequence_replays_to_the_pinned_transcript_exactly(self) -> None:
        clock = L.new_anchor(DOMAIN, EPOCH, 0, 0, 0, 0, 0, 1000, 1000)
        transcript = []
        for index, stamp in enumerate(DECLARED_READINGS):
            clock, (quality, reference_ms, uncertainty) = L.project_reading(clock, stamp)
            transcript.append({"sequence": index + 1, "timestamp_ms": stamp,
                               "quality": quality, "reference_ms": reference_ms,
                               "uncertainty_us": uncertainty})
        self.assertEqual(transcript, DECLINED_TRANSCRIPT,
                         "the replay drifted from the declared sequence/time basis")

    def test_the_declared_sequence_is_admissible_and_keeps_its_ordering_verdicts(self) -> None:
        state = L.begin_scope(PRODUCER, EPOCH, DOMAIN)
        for entry in DECLINED_TRANSCRIPT:
            state, outcome = L.observe_sequence(
                state, record(entry["sequence"], entry["timestamp_ms"]))
            self.assertEqual(outcome, "OK", f"sequence {entry['sequence']} refused")
        self.assertEqual(state.sequence, len(DECLINED_TRANSCRIPT))
        self.assertEqual(state.timestamp, DECLARED_READINGS[-1])

    def test_duplicate_and_regressing_records_refuse_without_mutating_state(self) -> None:
        """Mandate 7(d)/(j): refusals leave no partial state."""
        state = L.begin_scope(PRODUCER, EPOCH, DOMAIN)
        for entry in DECLINED_TRANSCRIPT:
            state, _ = L.observe_sequence(state, record(entry["sequence"],
                                                        entry["timestamp_ms"]))
        before = state
        duplicate = record(2, 50)
        next_state, outcome = L.observe_sequence(before, duplicate)
        self.assertEqual(outcome, "OUT_OF_ORDER")
        self.assertEqual(next_state, before)
        regress = record(5, 100)  # higher sequence, earlier timestamp
        next_state, outcome = L.observe_sequence(before, regress)
        self.assertEqual(outcome, "OUT_OF_ORDER")
        self.assertEqual(next_state, before, "a refused record mutated the sequencing state")

    def test_foreign_identity_records_are_incompatible_not_rescoped(self) -> None:
        state = L.begin_scope(PRODUCER, EPOCH, DOMAIN)
        before = copy.deepcopy(state)
        for override in ({"producer": "org.example.other"}, {"epoch": "epoch2"},
                         {"clock_domain": "domain2"}):
            next_state, outcome = L.observe_sequence(state, record(1, 0, **override))
            self.assertEqual(outcome, "INCOMPATIBLE", f"{override} was silently adopted")
            self.assertEqual(next_state, state)
        self.assertEqual(state, before)

    def test_malformed_records_are_invalid_and_never_admitted(self) -> None:
        state = L.begin_scope(PRODUCER, EPOCH, DOMAIN)
        for bad in (record(1, 0, contract="draft.oaif.observation/2"),
                    record(1, 0, quality="guessed"),
                    record(1, "0")):
            next_state, outcome = L.observe_sequence(state, bad)
            self.assertEqual(outcome, "INVALID")
            self.assertEqual(next_state, state)
        self.assertFalse(O.admit_observation(record(1, 0, contract="draft.oaif.observation/2")))

    def test_time_basis_projection_never_reads_a_host_clock(self) -> None:
        """7(j): the projection advances only on declared local milliseconds."""
        clock = L.new_anchor(DOMAIN, EPOCH, 0, 0, 0, 0, 0, 1000, 1000)
        _, (quality, reference, uncertainty) = L.project_reading(clock, 50)
        self.assertEqual((quality, reference, uncertainty), ("SYNCHRONIZED", 50, 0))
        # Zero tolerance by construction: no jitter window exists in this fixture, so an
        # assertion of exact equality above is the justified reading of the mandate.


if __name__ == "__main__":
    unittest.main()
