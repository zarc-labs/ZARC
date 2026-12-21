# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded crypto-provider migration reference (ZARC-ASR-014).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. The reference performs no real cryptography and grants no provider or key
authority; threat horizon, measured target resource cost and approved-provider
qualification remain external obligations. Unsupported providers stay OPEN.
"""
import unittest

from engineering.platform.crypto_provider_migration import (
    CryptoProviderMigration, MigrationRejection)


PROVIDERS = {
    "provider-a": {"algorithms": ("AES-256-GCM", "ECDSA-P384"),
                   "key_formats": ("pem", "der")},
    "provider-b": {"algorithms": ("AES-256-GCM", "ML-DSA-87"),
                   "key_formats": ("pem", "der")},
}
APPROVED = ("AES-256-GCM", "ECDSA-P384", "ML-DSA-87")


class CryptoProviderMigrationTests(unittest.TestCase):
    def build(self):
        return CryptoProviderMigration(providers=PROVIDERS, approved_algorithms=APPROVED)

    def usage(self, algorithm="AES-256-GCM", key_format="pem"):
        return {"algorithm": algorithm, "key_format": key_format}

    def test_compatible_migration_between_approved_providers(self):
        migration = self.build()
        result = migration.migrate("provider-a", "provider-b",
                                   [self.usage()], actor="security-owner")
        self.assertEqual(result["state"], "MIGRATED")
        self.assertEqual(result["target"], "provider-b")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_migration_to_unsupported_provider_stays_open(self):
        migration = self.build()
        result = migration.migrate("provider-a", "provider-unknown",
                                   [self.usage()], actor="security-owner")
        self.assertEqual(result["state"], "OPEN")
        self.assertEqual(result["reason"], "TARGET_PROVIDER_UNSUPPORTED")

    def test_policy_disallowed_algorithm_refused(self):
        migration = self.build()
        with self.assertRaises(MigrationRejection):
            migration.migrate("provider-a", "provider-b",
                              [self.usage(algorithm="DES")], actor="security-owner")

    def test_unsupported_algorithm_in_approved_target_refused(self):
        migration = self.build()
        with self.assertRaises(MigrationRejection):
            migration.migrate("provider-a", "provider-b",
                              [self.usage(algorithm="ECDSA-P384")], actor="security-owner")

    def test_unsupported_key_format_refused(self):
        migration = self.build()
        with self.assertRaises(MigrationRejection):
            migration.migrate("provider-a", "provider-b",
                              [self.usage(key_format="pkcs11")], actor="security-owner")

    def test_unknown_source_provider_refused(self):
        migration = self.build()
        with self.assertRaises(MigrationRejection):
            migration.migrate("provider-unknown", "provider-b",
                              [self.usage()], actor="security-owner")

    def test_empty_usage_migration_is_compatible(self):
        migration = self.build()
        result = migration.migrate("provider-a", "provider-b", [], actor="security-owner")
        self.assertEqual(result["state"], "MIGRATED")
        self.assertEqual(result["migrated_usages"], 0)

    def test_migrated_usage_count_and_no_authority(self):
        migration = self.build()
        result = migration.migrate("provider-a", "provider-b",
                                   [self.usage(), self.usage(algorithm="ML-DSA-87")],
                                   actor="security-owner")
        self.assertEqual(result["migrated_usages"], 2)
        self.assertFalse(result["authority_granted"])

    def test_report_tracks_counts_and_open(self):
        migration = self.build()
        migration.migrate("provider-a", "provider-b", [self.usage()], actor="security-owner")
        migration.migrate("provider-a", "provider-unknown", [self.usage()], actor="security-owner")
        report = migration.report()
        self.assertEqual(report["migrated"], 1)
        self.assertEqual(report["open"], 1)
        self.assertFalse(report["authority_granted"])


if __name__ == "__main__":
    unittest.main()
