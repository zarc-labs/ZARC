# SPDX-License-Identifier: Apache-2.0
"""Boundaries of the bounded native-step runner and the Z1-001 retired package direction.

The provider classes this file used to exercise live in `engineering.simulation.renode_provider`
since Z1-001; only the runner, whose `subprocess.Popen` site is tracked by
`tests/test_tooling_layout.py::BoundedProcessTests`, stays here.
"""
import itertools
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.services import planner
from engineering.tooling.architecture import package_layering as gate

ROOT = Path(__file__).resolve().parents[2]
RETIRED = gate.edge_key("services", "simulation")
# The four packages the Z1-001 row names; `local_exchange <-> platform` was retired by PRD-063.
BAND = ("local_exchange", "platform", "services", "simulation")


class NativePlannerBoundaryTests(unittest.TestCase):
    def test_native_command_records_real_exit_and_output(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / 'logs' / 'native.log'
            planner.run_native_command(
                [sys.executable, '-c', 'print("synthetic fixture")'], root, os.environ.copy(), log)
            self.assertIn(b'synthetic fixture', log.read_bytes())
            with self.assertRaisesRegex(ValueError, 'failed with exit 7'):
                planner.run_native_command(
                    [sys.executable, '-c', 'raise SystemExit(7)'], root, os.environ.copy(), log)
            with self.assertRaisesRegex(ValueError, 'could not start'):
                planner.run_native_command([str(root / 'missing-executable')], root, os.environ.copy(), log)
            with patch.object(planner, 'MAX_NATIVE_LOG_BYTES', 4):
                with self.assertRaisesRegex(ValueError, 'log exceeded'):
                    planner.run_native_command(
                        [sys.executable, '-c', 'print("long output")'], root, os.environ.copy(), log)

    def test_native_command_timeout_is_reported(self):
        # Converted off the wall clock at Z4::Z4-024. The child used to run a 10 s sleep as its
        # deadline fixture; it now blocks on an Event nobody ever sets, so it cannot finish before
        # the timeout for any reason - the sleep's only role was "not yet", and an unset Event is
        # that property without a clock read. The subject is unchanged: a live child exceeding
        # NATIVE_STEP_TIMEOUT_SECONDS is reported as timed out, and that bound comes from the
        # patched constant plus the runner's own bounded wait, not from a waited-out period.
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(planner, 'NATIVE_STEP_TIMEOUT_SECONDS', 0.1):
                with self.assertRaisesRegex(ValueError, 'timed out'):
                    planner.run_native_command(
                        [sys.executable, '-c', 'import threading; threading.Event().wait()'],
                        root, os.environ.copy(), root / 'timeout.log')
            self.assertTrue((root / 'timeout.log').is_file())


class RetiredServicesToSimulationTests(unittest.TestCase):
    """Z1-001: the `services` -> `simulation` direction is retired and must stay retired.

    The pair used to be reciprocal -- 2 measured imports `services` -> `simulation` against 7 the
    other way -- and the census recorded it as `mutual_debt`. Both statements sat in
    `services/planner.py` and imported the Renode provider family, which is owned by
    `engineering.simulation` (where `provider.py`, `native_progress.py`, `qemu_provider.py` and the
    only production consumer `provider_session.py` already live). The classes moved; the runner
    stayed, so `simulation` -> `services` remains and `services` -> `simulation` is gone.

    `build_model` labels every reciprocal pair it measures as `mutual_debt`, so a later
    `package-layering --update` re-admits a re-formed edge without anyone deciding to. These
    assertions therefore refuse the edge against the tree before any re-publication.
    """

    @staticmethod
    def cycles(counts):
        """Package-level directed cycles of length <= 4 inside BAND, each ring counted once."""
        edges = {gate.edge_endpoints(key) for key in counts}
        nodes = sorted({package for pair in edges for package in pair} & set(BAND))
        outgoing = {node: {target for source, target in edges if source == node} for node in nodes}
        found = set()
        for start in nodes:
            for length in (2, 3, 4):
                for tail in itertools.permutations([n for n in nodes if n != start], length - 1):
                    ring = (start,) + tail
                    if all(ring[index + 1] in outgoing[ring[index]]
                           for index in range(len(ring) - 1)):
                        if start in outgoing[ring[-1]]:
                            found.add(min(ring[index:] + ring[:index]
                                          for index in range(len(ring))))
        return found

    def test_the_retired_direction_is_absent_from_the_tree(self):
        counts = gate.package_census(ROOT / gate.SRC)
        self.assertEqual(counts.get(RETIRED, 0), 0,
                         "a new `services` -> `simulation` import statement appeared: "
                         + ", ".join(sorted(counts)))
        self.assertNotIn(("services", "simulation"),
                         [tuple(sorted(pair)) for pair in gate.mutual_pairs(counts)])

    def test_the_documented_model_no_longer_declares_the_pair_as_debt(self):
        model = gate.load_model(ROOT / gate.MODEL_REL)
        self.assertNotIn(RETIRED, model["edges"])
        self.assertNotIn(["services", "simulation"],
                         [sorted(pair["packages"]) for pair in model["mutual_pairs"]])
        self.assertNotIn("| `services` | `simulation` |",
                         "\n".join(gate.extract_block((ROOT / gate.DOC_REL).read_text(
                             encoding="utf-8"))))

    def test_the_band_cycle_count_is_below_its_pre_retirement_ceiling(self):
        counts = gate.package_census(ROOT / gate.SRC)
        measured = len(self.cycles(counts))
        # Measured after the retirement: 15 package-level cycles of length <= 4 over the band
        # became 11. A ceiling, because lowering it is the desired direction; the pre-retirement
        # count was 15 and any new reciprocal edge inside the band pushes it back up.
        self.assertLessEqual(measured, 11,
                             f"band cycles of length <=4 grew to {measured}; the retired pair is "
                             "re-forming")
        forged = dict(counts, **{RETIRED: 1})
        self.assertGreater(len(self.cycles(forged)), measured,
                           "the negative control no longer distinguishes the retired edge: the "
                           "cycle census measures nothing")
        self.assertIn(("services", "simulation"),
                      [tuple(sorted(pair)) for pair in gate.mutual_pairs(forged)])

    def test_module_level_graph_remains_acyclic(self):
        self.assertEqual(gate.module_cycles(gate.module_graph(ROOT / gate.SRC)), [])


if __name__ == "__main__":
    unittest.main()
