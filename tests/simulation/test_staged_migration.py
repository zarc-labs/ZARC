# SPDX-License-Identifier: Apache-2.0
"""Fixed in-process migration campaign regression; no real bus access."""
import unittest
from unittest.mock import patch

from engineering.simulation import staged_migration as migration
from engineering.simulation import staged_migration_fixture as fixture


class StagedMigrationTests(unittest.TestCase):
    def test_baseline_replacement_fallback_and_reproduction(self):
        report = migration.run()
        self.assertEqual(report, migration.run())
        self.assertEqual(report["result"], "PASS_SCOPED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["native_or_independent_restbus"], "NOT RUN")
        self.assertEqual([s["stage"] for s in report["stages"]], ["baseline", "replacement", "fallback"])
        for stage in report["stages"]:
            self.assertEqual(stage["actual"], report["expected"])
            self.assertEqual(stage["verdict"], "PASS_SCOPED")
            self.assertEqual(stage["peer_sha256"], migration.PEER_PIN)
            self.assertEqual(stage["configuration_sha256"], migration.CONFIG_PIN)
            self.assertEqual([r["quality"] for r in stage["actual"]], ["VALID"]*4 + ["MISSING"]*2)
        baseline, replacement, fallback = report["stages"]
        self.assertEqual(baseline["receiver_sha256"], fallback["receiver_sha256"])
        self.assertNotEqual(baseline["receiver_sha256"], replacement["receiver_sha256"])
        self.assertEqual([r["value"] for r in replacement["actual"]], ["2.0", "3", "4.0", "7", None, None])

    def test_negative_cases_and_fixed_pin_admission(self):
        negative = migration.run()["negative_cases"]
        self.assertEqual(negative["mismatched_description"]["status"], "REFUSED")
        self.assertTrue(negative["unsupported_dbc"]["losses"])
        self.assertEqual(negative["unsupported_ldf"]["status"], "REFUSED")
        self.assertEqual(negative["missing_peer_update"]["status"], "REFUSED_STALE_VALUE")
        modified = fixture.DBC.replace(b"bench-1", b"bench-2")
        admitted, review = migration.admit(modified, fixture.LDF, dbc_pin=migration.digest(modified))
        self.assertIsNone(admitted)
        self.assertEqual(review["status"], "REFUSED")
        with patch.dict(fixture.CONFIG, period_ns=10_000_000):
            with self.assertRaisesRegex(ValueError, "schedule changed"):
                migration.run()

    def test_invalid_sentinel_wrong_identifier_and_missing_never_default(self):
        (mapping, cluster), _ = migration.admit(fixture.DBC, fixture.LDF)
        for frame in (fixture.ABI.pack(42, 2, b"\xff\x00"), fixture.ABI.pack(43, 2, b"\x06\x00"), None):
            self.assertEqual(migration.migrated_read(frame, None, mapping, cluster, 0), (None, None))
        self.assertEqual(migration.migrated_read(fixture.ABI.pack(42, 2, b"\x00\x00"), b"\x00",
                                                mapping, cluster, 0), ("-1.0", "0"))


if __name__ == "__main__":
    unittest.main()
