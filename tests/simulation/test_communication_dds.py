# SPDX-License-Identifier: Apache-2.0
import hashlib
import os
import subprocess
import sys
import unittest

from engineering.simulation.communication_dds import (
    CONFIG, SDK, binding_profile, validate, validate_profile_declaration)


class DDSTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(validate(1, 1, 42), (1, 1, 42))
        for args in ((0, 1, 42), (1, 0, 42), (1, 1, -1), (True, 1, 0),
                     (1, 1, 2**32)):
            with self.assertRaises(ValueError):
                validate(*args)

    @unittest.skipUnless(os.environ.get('ZARC_RUN_DDS_FIXTURE') == '1',
                         'opt-in dedicated SDK fixture')
    def test_native(self):
        subprocess.run([sys.executable, '-c',
                        'from engineering.simulation.communication_dds import exchange; '
                        'assert exchange()["samples"] == [(1, 1, 42), (1, 2, 43), (2, 1, 44)]'],
                       check=True, timeout=15)


class BindingProfileTests(unittest.TestCase):
    def test_declares_exact_binding_and_feature_boundary(self):
        report = binding_profile()
        self.assertEqual(report["schema"], "zarc.dds-binding-profile/1")
        self.assertEqual(report["binding"], "CYCLONE_DDS")
        self.assertEqual(report["sdk"], SDK)
        self.assertEqual(report["domain"], 93)
        self.assertEqual(report["configuration_sha256"],
                         hashlib.sha256(CONFIG.encode("utf-8")).hexdigest())
        self.assertEqual(report["admitted_profile"],
                         "loopback-typed-sample-reliable-volatile")
        for feature in ("typed-uint32-sample-admission",
                        "reliable-volatile-bounded-qos", "unique-topic-per-run",
                        "finite-match-and-receive-wait", "loopback-only-discovery"):
            self.assertIn(feature, report["supported_features"])
        for feature in ("version-mismatch-negotiation", "link-loss-and-recovery",
                        "ethernet-edge-profile", "independent-protocol-peer",
                        "physical-phy-evidence"):
            self.assertIn(feature, report["unsupported_features"])
            self.assertNotIn(feature, report["supported_features"])
        self.assertEqual(report["independent_peer"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_validation_refuses_declarations_beyond_the_admitted_binding(self):
        report = binding_profile()
        self.assertEqual(validate_profile_declaration(report), report)
        bad = dict(report, configuration_sha256='0' * 64)
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, supported_features=report['supported_features'][:-1])
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, binding="OPEN_SIM")
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, sdk="99.99.99")
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, admitted_profile="ethernet-edge")
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, supported_features=report["supported_features"]
                   + ["ethernet-edge-profile"])
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, unsupported_features=report["unsupported_features"][:-1])
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, independent_peer="VERIFIED")
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)
        bad = dict(report, schema="zarc.dds-binding-profile/2")
        with self.assertRaises(ValueError):
            validate_profile_declaration(bad)


if __name__ == "__main__":
    unittest.main()
