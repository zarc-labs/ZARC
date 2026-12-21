# SPDX-License-Identifier: Apache-2.0
"""Reconstruction-input ledger refuses unsupported releases and reports unresolved inputs."""
import unittest

from engineering.platform.reconstruction_inputs import (
    assess_reconstruction, declare_supported,
)

NOW = 1_000_000


def entry(input_id="dep-1", kind="dependency", name="pkg", version="1.0",
          license="Apache-2.0", access="AVAILABLE", expiry=None,
          source="a" * 64, owner="platform-owner"):
    return {"input_id": input_id, "kind": kind, "name": name, "version": version,
            "license": license, "lawful_access": access, "access_expiry_ms": expiry,
            "source_sha256": source, "fallback_owner": owner}


def ledger(inputs=None, release="release-1"):
    return {"schema": "zarc.reconstruction-inputs/1", "release_id": release,
            "inputs": inputs if inputs is not None else [
                entry("tc-1", "toolchain", "gcc", "13"),
                entry("dep-1", "dependency", "pkg", "1.0"),
                entry("build-1", "build-instruction", "make", "4")]}


class ReconstructionInputTests(unittest.TestCase):
    def test_complete_ledger_is_declared_supported(self):
        record = declare_supported(ledger(), NOW)
        self.assertEqual(record["schema"], "zarc.reconstruction-support/1")
        self.assertEqual(record["release_id"], "release-1")
        self.assertTrue(record["supported"])
        self.assertEqual(record["input_count"], 3)
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(len(record["ledger_sha256"]), 64)

    def test_assess_reports_each_unresolved_class(self):
        cases = {
            "restricted": [entry("tc-1", "toolchain"), entry("dep-1", "dependency", access="RESTRICTED"),
                           entry("build-1", "build-instruction")],
            "unavailable": [entry("tc-1", "toolchain"), entry("dep-1", "dependency", access="UNAVAILABLE"),
                            entry("build-1", "build-instruction")],
            "expired": [entry("tc-1", "toolchain", expiry=NOW), entry("dep-1", "dependency"),
                        entry("build-1", "build-instruction")],
            "no-toolchain": [entry("dep-1", "dependency"), entry("build-1", "build-instruction")],
            "no-build-instruction": [entry("tc-1", "toolchain"), entry("dep-1", "dependency")],
            "no-dependency": [entry("tc-1", "toolchain"), entry("build-1", "build-instruction")],
        }
        for label, inputs in cases.items():
            with self.subTest(case=label):
                report = assess_reconstruction(ledger(inputs), NOW)
                self.assertFalse(report["supported"])
                self.assertTrue(report["unresolved"])
                self.assertEqual(report["acceptance"], "NOT RUN")

    def test_declare_supported_refuses_incomplete_ledger(self):
        for inputs in ([entry("tc-1", "toolchain", access="RESTRICTED"),
                        entry("dep-1", "dependency"), entry("build-1", "build-instruction")],
                       [entry("tc-1", "toolchain", expiry=NOW - 1),
                        entry("dep-1", "dependency"), entry("build-1", "build-instruction")],
                       [entry("tc-1", "toolchain"), entry("dep-1", "dependency")]):
            with self.subTest(inputs=str(inputs)[:40]), self.assertRaises(ValueError):
                declare_supported(ledger(inputs), NOW)

    def test_future_expiry_is_not_expired(self):
        inputs = [entry("tc-1", "toolchain", expiry=NOW + 1),
                  entry("dep-1", "dependency", expiry=NOW + 1),
                  entry("build-1", "build-instruction", expiry=NOW + 1)]
        report = assess_reconstruction(ledger(inputs), NOW)
        self.assertTrue(report["supported"])
        self.assertEqual(report["unresolved"], [])

    def test_structural_validation_refuses_bad_input(self):
        for bad in (entry(source="not-a-digest"), entry(license=""),
                    entry(owner=""), entry(kind="library"), entry(access="MAYBE"),
                    entry(expiry=0), entry(input_id=""),
                    {"schema": "zarc.reconstruction-inputs/2", "release_id": "r", "inputs": []},
                    ledger(inputs=[]), ledger(release=""),
                    ledger(inputs=[entry("tc-1", "toolchain"), entry("tc-1", "dependency")])):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                declare_supported(bad, NOW)


if __name__ == "__main__":
    unittest.main()
