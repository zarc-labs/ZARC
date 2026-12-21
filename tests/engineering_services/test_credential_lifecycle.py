# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded credential lifecycle reference (ZARC-ASR-005).

Fail-then-pass evidence: these tests are authored before the module exists, so
the first run fails with ModuleNotFoundError; the module is then added and the
same selector must pass. Every fixture is a benign in-repo synthetic case. None
of these tests grants a device, a provider or a vehicle any authority; the module
explicitly records hardware effect and acceptance as NOT RUN.
"""
import unittest

from engineering.services.credential_lifecycle import CredentialLifecycle, CredentialRejection


class CredentialLifecycleTests(unittest.TestCase):
    def build(self):
        return CredentialLifecycle(providers=("reference/1", "hardware-backed/1"),
                                   regions=("region-a", "region-b"), owner="security-owner")

    def record(self, **overrides):
        base = {"credential_id": "cred-1", "device_identity": "device-1",
                "provider": "hardware-backed/1", "region": "region-a",
                "hardware_backed": True}
        base.update(overrides)
        return base

    def test_provision_records_active_credential(self):
        lifecycle = self.build()
        result = lifecycle.provision(self.record())
        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(result["device_identity"], "device-1")
        self.assertEqual(result["provider"], "hardware-backed/1")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["hardware_effect"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_provision_refuses_unapproved_provider(self):
        lifecycle = self.build()
        with self.assertRaises(CredentialRejection):
            lifecycle.provision(self.record(provider="unknown-provider"))

    def test_provision_refuses_hardware_request_on_software_provider(self):
        lifecycle = self.build()
        with self.assertRaises(CredentialRejection):
            lifecycle.provision(self.record(provider="reference/1", hardware_backed=True))

    def test_provision_refuses_unknown_region(self):
        lifecycle = self.build()
        with self.assertRaises(CredentialRejection):
            lifecycle.provision(self.record(region="region-z"))

    def test_duplicate_identity_refused_while_active(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        with self.assertRaises(CredentialRejection):
            lifecycle.provision(self.record(credential_id="cred-2"))

    def test_duplicate_identity_allowed_after_revocation(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        lifecycle.revoke("cred-1", actor="security-owner", reason="decommission")
        result = lifecycle.provision(self.record(credential_id="cred-2"))
        self.assertEqual(result["status"], "ACTIVE")

    def test_authorized_replacement_rotates_identity_ownership(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        result = lifecycle.replace("cred-1", self.record(credential_id="cred-2"),
                                   actor="security-owner", authorized=True)
        self.assertEqual(result["replaced"], "cred-1")
        self.assertEqual(result["status"], "ACTIVE")

    def test_replacement_refused_when_unauthorized(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        with self.assertRaises(CredentialRejection):
            lifecycle.replace("cred-1", self.record(credential_id="cred-2"),
                              actor="security-owner", authorized=False)

    def test_rotation_advances_credential_version(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        result = lifecycle.rotate("cred-1", actor="security-owner")
        self.assertEqual(result["version"], 2)
        self.assertEqual(result["device_identity"], "device-1")

    def test_revocation_marks_credential_revoked(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        result = lifecycle.revoke("cred-1", actor="security-owner", reason="decommission")
        self.assertEqual(result["status"], "REVOKED")

    def test_rotation_refused_by_non_owner(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        with self.assertRaises(CredentialRejection):
            lifecycle.rotate("cred-1", actor="intruder")

    def test_audit_records_counted_refusals_and_actions(self):
        lifecycle = self.build()
        lifecycle.provision(self.record())
        try:
            lifecycle.provision(self.record(provider="unknown-provider"))
        except CredentialRejection:
            pass
        report = lifecycle.report()
        self.assertGreaterEqual(report["audit_entries"], 2)
        self.assertEqual(report["refused_count"], 1)
        self.assertFalse(report["authority_granted"])


if __name__ == "__main__":
    unittest.main()
