# SPDX-License-Identifier: Apache-2.0
"""Persistence regression campaign for the bounded persistent block (ZARC-SVC-010).

Every scenario drives a real two-slot POSIX block directory through corrupt,
interrupted and restart fixtures. A corrupted artifact must always be refused:
the campaign asserts the specified validity or recovery outcome and that no
refused state is ever silently accepted as the admitted payload. Storage
endurance, power-loss behaviour and physical qualification are NOT RUN.
"""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.services.persistent_block import MAX_RECORD, PersistentBlock


@unittest.skipUnless(os.name == "posix", "POSIX persistence contract")
class PersistenceRegressionCampaignTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.policy = {"schema": "zarc.persistent-block-policy/1", "identity": "campaign",
                       "versions": {"1": 8, "2": 16}, "default_version": "1",
                       "default_hex": "00", "transitions": [["1", "2"]], "write_budget": 6}
        self.pin = sha256_object(self.policy)
        self.block = self.reopen()

    def reopen(self):
        """Simulate a runtime restart: a fresh block over the same directory."""
        return PersistentBlock(self.root, self.policy, expected_policy_sha256=self.pin)

    def slot(self, index):
        return self.root / ("block-campaign-%d.json" % index)

    def test_corrupt_artifact_matrix_is_refused_never_accepted(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        self.block.write(b"b", expected_generation=1, authorized=True)
        original = self.slot(1).read_bytes()

        def mutate(**changes):
            record = json.loads(original)
            record.update(changes)
            return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()

        corruptions = {
            "payload altered": mutate(payload_hex="6161"),
            "integrity digest tampered": mutate(integrity_sha256="0" * 64),
            "policy identity tampered": mutate(policy_sha256="0" * 64),
            "unknown schema": mutate(schema="zarc.persistent-block/2"),
            "generation below range": mutate(generation=0),
            "generation over budget": mutate(generation=self.policy["write_budget"] + 1),
            "unknown schema version": mutate(version="9"),
            "non-hex payload": mutate(payload_hex="zz"),
            "payload over allocation": mutate(payload_hex="aa" * 17),
            "extra field": mutate(unexpected=1),
            "truncated record": original[:-1],
            "binary garbage": b"\x00\xffnot-a-record",
            "duplicate json key": original[:-1] + b',"generation":99}',
        }
        for name, raw in corruptions.items():
            with self.subTest(corruption=name):
                self.slot(1).write_bytes(raw)
                self.block = self.reopen()
                state = self.block.read()
                # The corrupt copy is never the admitted payload, and the
                # state is either degraded recovery or explicit unavailability.
                self.assertNotEqual(state["payload"], b"b")
                self.assertIn(state["status"], ("RECOVERED_DEGRADED", "UNAVAILABLE"))
        # Restore a valid redundant pair for the follow-on campaign.
        self.slot(1).write_bytes(original)
        self.block = self.reopen()
        self.assertEqual(self.block.read()["status"], "VALID")

    def test_both_slots_corrupt_reports_unavailable_and_refuses_writes(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        self.block.write(b"b", expected_generation=1, authorized=True)
        for index in (0, 1):
            self.slot(index).write_bytes(b"corrupt")
        self.block = self.reopen()
        state = self.block.read()
        self.assertEqual((state["status"], state["payload"]), ("UNAVAILABLE", None))
        self.assertEqual(state["reason"], "no admitted persistent copy")
        # Neither an authorized nor an unauthorized write falls back to defaults.
        for generation in (0, 1):
            with self.assertRaises(ValueError):
                self.block.write(b"c", expected_generation=generation, authorized=True)
        # A wiped directory with no recovery floor still never fabricates data.
        for index in (0, 1):
            self.slot(index).unlink()
        self.block = self.reopen()
        self.assertEqual(self.block.read(minimum_generation=1)["status"], "UNAVAILABLE")

    def test_symlink_and_non_regular_slot_refused(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        self.block.write(b"b", expected_generation=1, authorized=True)
        target = self.root / "outside.json"
        target.write_bytes(self.slot(1).read_bytes())
        self.slot(1).unlink()
        os.symlink(target, self.slot(1))
        self.block = self.reopen()
        state = self.block.read()
        self.assertEqual(state["status"], "RECOVERED_DEGRADED")
        self.assertNotEqual(state["payload"], b"b")
        self.slot(1).unlink()
        self.slot(1).mkdir()
        self.block = self.reopen()
        self.assertIn(self.block.read()["status"], ("RECOVERED_DEGRADED", "UNAVAILABLE"))

    def test_oversized_and_empty_records_refused(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        self.block.write(b"b", expected_generation=1, authorized=True)
        self.slot(1).write_bytes(b'{"x":1,' * (MAX_RECORD // 7 + 1) + b'"y":2}')
        self.block = self.reopen()
        self.assertEqual(self.block.read()["status"], "RECOVERED_DEGRADED")
        self.slot(1).write_bytes(b"")
        self.block = self.reopen()
        self.assertEqual(self.block.read()["status"], "RECOVERED_DEGRADED")

    def test_interrupted_write_reconciles_after_restart(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        persist = self.block._persist

        def before_replace(index, raw):
            raise OSError("interrupted before rename")

        with patch.object(self.block, "_persist", side_effect=before_replace):
            result = self.block.write(b"b", expected_generation=1, authorized=True)
        self.assertEqual(result["status"], "COMPLETION_UNKNOWN")
        self.block = self.reopen()
        self.assertEqual(self.block.read()["payload"], b"a")

        def after_replace(index, raw):
            persist(index, raw)
            raise OSError("completion response lost")

        with patch.object(self.block, "_persist", side_effect=after_replace):
            result = self.block.write(b"b", expected_generation=1, authorized=True)
        # The rename may have landed: never assert success, reconcile on restart.
        self.assertEqual(result["status"], "COMPLETION_UNKNOWN")
        self.block = self.reopen()
        state = self.block.read()
        self.assertIn(state["payload"], (b"a", b"b"))

    def test_generation_floor_blocks_stale_recovery(self):
        self.block.write(b"a", expected_generation=0, authorized=True)
        self.block.write(b"b", expected_generation=1, authorized=True)
        self.slot(1).write_bytes(b"corrupt")
        self.block = self.reopen()
        state = self.block.read(minimum_generation=2)
        self.assertEqual((state["status"], state["reason"]),
                         ("UNAVAILABLE", "generation below external recovery floor"))
        # Recovery at the surviving generation still needs explicit authorization.
        with self.assertRaises(ValueError):
            self.block.write(b"c", expected_generation=1, authorized=True)
        recovered = self.block.write(b"c", expected_generation=1, authorized=True,
                                     recovery_authorized=True)
        self.assertEqual(recovered["generation"], 2)

    def test_multi_round_regression_loop(self):
        """Write, restart, degrade, recover: the status lattice stays specified."""
        self.block.write(b"seed-a", expected_generation=0, authorized=True)
        self.block.write(b"seed-b", expected_generation=1, authorized=True)
        generation = 2
        for round_index in range(3):
            if generation >= self.policy["write_budget"]:
                # The budget is exhausted exactly at the declared policy limit.
                with self.assertRaisesRegex(ValueError, "budget"):
                    self.block.write(b"overflow", expected_generation=generation,
                                     authorized=True)
                break
            committed = self.block.write(b"round-%d" % round_index,
                                         expected_generation=generation, authorized=True)
            self.assertEqual(committed["generation"], generation + 1)
            generation += 1
            self.block = self.reopen()
            self.assertEqual(self.block.read()["payload"], b"round-%d" % round_index)
            # Degrade the older slot and require authorized recovery on restart.
            newest = self.block.read()
            self.slot(1 - newest["slot"]).write_bytes(b"corrupt")
            self.block = self.reopen()
            state = self.block.read()
            self.assertEqual(state["status"], "RECOVERED_DEGRADED")
            with self.assertRaises(ValueError):
                self.block.write(b"noauth", expected_generation=generation,
                                 authorized=True)
            recovered = self.block.write(b"rcv-%d" % round_index, expected_generation=generation,
                                         authorized=True, recovery_authorized=True)
            self.assertEqual(recovered["payload"], b"rcv-%d" % round_index)
            generation += 1
            self.block = self.reopen()
            self.assertEqual(self.block.read()["status"], "VALID")
        self.block = self.reopen()
        self.assertIn(self.block.read()["status"], ("VALID", "RECOVERED_DEGRADED"))


if __name__ == "__main__":
    unittest.main()