# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.platform.signal_migration import migrate_dbc


class SignalMigrationTests(unittest.TestCase):
    def setUp(self):
        self.raw = b'VERSION "fixture-1"\nBO_ 42 Bench: 2 Source\n SG_ Value : 0|8@1+ (0.5,-1) [-1|126.5] "unit" Sink\n'
        self.allocation = {"schema": "zarc.dbc-migration-allocation/1",
                           "edition": "DBC-DECLARED-LE-INTEGER-SUBSET/1", "receiver": "Sink",
                           "rights": {"basis": "SYNTHETIC", "review_sha256": "a"*64},
                           "signals": {"Bench.Value": {"native_id": "bench_value", "initial_raw": 0, "invalid_raw": 255}}}

    def migrate(self, raw=None, **changes):
        raw = self.raw if raw is None else raw
        args = {"expected_source_sha256": hashlib.sha256(raw).hexdigest(),
                "allocation": self.allocation, "expected_allocation_sha256": sha256_object(self.allocation)}
        return migrate_dbc(raw, **{**args, **changes})

    def test_exact_metadata_and_deterministic_generation(self):
        report = self.migrate()
        self.assertEqual(report, self.migrate())
        self.assertEqual(report["translation_result"], "CANDIDATE")
        record = report["candidate_configuration"]["signals"][0]
        self.assertEqual(record["source_id"], "Bench.Value")
        self.assertEqual(record["native_id"], "bench_value")
        self.assertEqual(record["factor_decimal"], "0.5")
        self.assertEqual(record["offset_decimal"], "-1")
        self.assertEqual(record["invalid_raw"], 255)
        self.assertEqual(record["direction"], "receive")
        self.assertEqual(report["native_build"], "NOT RUN")
        self.assertFalse(report["control_authority"])

    def test_unsupported_construct_blocks_configuration(self):
        for raw in (self.raw.replace(b"@1", b"@0"),
                    self.raw.replace(b"Value :", b"Value M :"),
                    self.raw + b'BA_ "unknown" 0;\n',
                    self.raw.replace(b"BO_ 42", b"BO_ 2048"),
                    self.raw.replace(b"Sink", b"Other"),
                    self.raw.replace(b"[ -1", b"[ 0") + b"BO_ 43 Empty: 1 Source\n"):
            with self.subTest(raw=raw):
                report = self.migrate(raw)
                self.assertEqual(report["translation_result"], "HOLD")
                self.assertIsNone(report["candidate_configuration"])
                self.assertTrue(report["losses"])

    def test_initial_invalid_and_fingerprints(self):
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.migrate(expected_source_sha256="b"*64)
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.migrate(expected_allocation_sha256="b"*64)
        self.allocation["signals"]["Bench.Value"]["invalid_raw"] = 0
        self.assertEqual(self.migrate()["translation_result"], "HOLD")

    def test_overlap_and_duplicate_native_id(self):
        self.allocation["signals"]["Bench.Other"] = {"native_id": "bench_value", "initial_raw": 0, "invalid_raw": 255}
        for start in (0, 8):
            raw = self.raw + (' SG_ Other : %d|8@1+ (1,0) [0|255] "u" Sink\n' % start).encode()
            report = self.migrate(raw)
            self.assertIsNone(report["candidate_configuration"])
            self.assertTrue(report["losses"])

if __name__ == "__main__":
    unittest.main()
