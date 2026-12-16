# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.services.persistent_block import PersistentBlock


@unittest.skipUnless(os.name == "posix", "POSIX persistence contract")
class PersistentBlockTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.policy = {"schema": "zarc.persistent-block-policy/1", "identity": "bench",
                       "versions": {"1": 8, "2": 16}, "default_version": "1",
                       "default_hex": "00", "transitions": [["1", "2"]], "write_budget": 4}
        self.block = self.open()

    def open(self):
        return PersistentBlock(self.root, self.policy, expected_policy_sha256=sha256_object(self.policy))

    def write(self, data, generation, **kwargs):
        return self.block.write(data, expected_generation=generation, authorized=True, **kwargs)

    def test_default_restart_and_redundant_recovery(self):
        default = self.block.read()
        self.assertEqual((default["status"], default["payload"]), ("DEFAULT_UNCOMMITTED", b"\0"))
        self.assertEqual(self.write(b"a", 0)["generation"], 1)
        self.assertEqual(self.write(b"b", 1)["generation"], 2)
        self.block = self.open()
        self.assertEqual(self.block.read()["payload"], b"b")
        (self.root/"block-bench-1.json").write_bytes(b"corrupt")
        recovered = self.block.read()
        self.assertEqual((recovered["status"], recovered["payload"]), ("RECOVERED_DEGRADED", b"a"))
        self.assertEqual(self.block.read(minimum_generation=2)["status"], "UNAVAILABLE")
        with self.assertRaises(ValueError):
            self.write(b"c", 1)
        self.assertEqual(self.write(b"c", 1, recovery_authorized=True)["payload"], b"c")
        for path in self.root.iterdir():
            path.write_bytes(b"bad")
        self.assertEqual(self.open().read()["status"], "UNAVAILABLE")

    def test_schema_migration_and_budget(self):
        self.write(b"a", 0)
        with self.assertRaises(ValueError):
            self.block.migrate("3", lambda x: x, expected_generation=1, authorized=True)
        with self.assertRaises(ValueError):
            self.block.migrate("2", lambda x: x*17, expected_generation=1, authorized=True)
        self.assertEqual(self.block.read()["generation"], 1)
        migrated = self.block.migrate("2", lambda x: x+b"b", expected_generation=1, authorized=True)
        self.assertEqual((migrated["version"], migrated["payload"]), ("2", b"ab"))
        self.assertEqual(self.open().read()["version"], "2")
        self.write(b"c", 2)
        self.write(b"d", 3)
        with self.assertRaisesRegex(ValueError, "budget"):
            self.write(b"e", 4)

    def test_interrupted_completion_and_capacity(self):
        self.write(b"a", 0)
        with self.assertRaises(ValueError):
            self.write(b"123456789", 1)
        with patch.object(self.block, "_persist", side_effect=OSError("interrupted")):
            result = self.write(b"b", 1)
        self.assertEqual(result["status"], "COMPLETION_UNKNOWN")
        self.assertEqual(self.open().read()["payload"], b"a")
        persist = self.block._persist
        def after_replace(index, raw):
            persist(index, raw)
            raise OSError("completion response lost")
        with patch.object(self.block, "_persist", side_effect=after_replace):
            self.assertEqual(self.write(b"b", 1)["status"], "COMPLETION_UNKNOWN")
        self.assertEqual(self.open().read()["payload"], b"b")
        with self.assertRaises(ValueError):
            self.write(b"c", 1)

    def test_external_policy_and_duplicate_generation(self):
        self.write(b"a", 0)
        path = self.root/"block-bench-0.json"
        (self.root/"block-bench-1.json").write_bytes(path.read_bytes())
        self.assertEqual(self.open().read()["status"], "UNAVAILABLE")
        with self.assertRaises(ValueError):
            PersistentBlock(self.root, self.policy, expected_policy_sha256="0"*64)

    def test_policy_snapshot_cannot_change_admitted_limits(self):
        snapshot = self.block.policy
        snapshot["versions"]["1"] = 99
        snapshot["write_budget"] = 99
        self.policy["versions"]["1"] = 99
        with self.assertRaises(ValueError):
            self.write(b"123456789", 0)
        with self.assertRaises(AttributeError):
            self.block.policy_sha256 = "0"*64
        self.assertEqual(self.block.policy["versions"]["1"], 8)

    def test_migration_refusal_precedes_callback(self):
        self.write(b"a", 0)
        self.write(b"b", 1)
        (self.root/"block-bench-1.json").write_bytes(b"corrupt")
        def unexpected(_):
            self.fail("unadmitted callback executed")
        with self.assertRaises(ValueError):
            self.block.migrate("2", unexpected, expected_generation=1, authorized=True)
        self.write(b"c", 1, recovery_authorized=True)
        self.write(b"d", 2)
        self.write(b"e", 3)
        with self.assertRaises(ValueError):
            self.block.migrate("2", unexpected, expected_generation=4, authorized=True)

    def test_failed_readback_has_unknown_completion(self):
        self.write(b"a", 0)
        persist = self.block._persist
        def damaged(index, raw):
            persist(index, raw)
            self.block._path(index).write_bytes(b"corrupt")
        with patch.object(self.block, "_persist", side_effect=damaged):
            self.assertEqual(self.write(b"b", 1)["status"], "COMPLETION_UNKNOWN")
        self.assertEqual(self.block.read()["status"], "RECOVERED_DEGRADED")

    def test_competing_owner_cannot_write_or_read_during_migration(self):
        self.write(b"a", 0)
        other = self.open()
        def transform(payload):
            with self.assertRaisesRegex(ValueError, "busy"):
                other.write(b"competing", expected_generation=1, authorized=True)
            with self.assertRaisesRegex(ValueError, "busy"):
                other.read()
            return payload + b"b"
        result = self.block.migrate("2", transform, expected_generation=1, authorized=True)
        self.assertEqual((result["generation"], result["payload"]), (2, b"ab"))
        self.assertEqual(other.read()["payload"], b"ab")
        with self.assertRaises(ValueError):
            other.write(b"stale", expected_generation=1, authorized=True)

    def test_failed_migration_releases_lock(self):
        self.write(b"a", 0)
        def fail(_):
            raise RuntimeError("transform failed")
        with self.assertRaises(RuntimeError):
            self.block.migrate("2", fail, expected_generation=1, authorized=True)
        other = self.open()
        self.assertEqual(other.write(b"b", expected_generation=1, authorized=True)["generation"], 2)

    def test_distinct_blocks_do_not_contend(self):
        self.write(b"a", 0)
        policy = dict(self.policy, identity="independent")
        other = PersistentBlock(self.root, policy, expected_policy_sha256=sha256_object(policy))
        def transform(payload):
            self.assertEqual(other.write(b"x", expected_generation=0, authorized=True)["payload"], b"x")
            return payload
        self.block.migrate("2", transform, expected_generation=1, authorized=True)
        self.assertEqual(other.read()["payload"], b"x")

if __name__ == "__main__":
    unittest.main()
