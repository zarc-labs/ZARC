# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl, sign_development
from engineering.services.post_activation_health import HealthDecisionStore


class PostActivationHealthTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.path = root / "health.db"
        self.keys = [root / n for n in ("health.pem", "recovery.pem")]
        for key in self.keys:
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        self.pems = [openssl("pkey", "-in", k, "-pubout") for k in self.keys]
        self.policy = {"unit": "bench", "configuration_sha256": "c"*64,
                       "health_key_sha256": sha256_bytes(self.pems[0]),
                       "recovery_key_sha256": sha256_bytes(self.pems[1]),
                       "required_checks": ["startup", "interface"]}
        self.pin = sha256_object(self.policy)

    def store(self):
        return HealthDecisionStore(self.path, self.policy, expected_policy_sha256=self.pin)

    def signed(self, record, index):
        raw = canonical_bytes(record)
        return raw, sign_development(raw, self.keys[index]), self.pems[index]

    def health(self, activation, result="PASS"):
        return {"schema": "zarc.post-activation-health/1", "activation": activation,
                "unit": "bench", "configuration_sha256": "c"*64, "installed_digest": "b"*64,
                "policy_sha256": self.pin, "checks": {"startup": result, "interface": "PASS"},
                "compatibility": "PASS"}

    def test_installed_is_not_accepted_and_restart(self):
        self.store().installed("act1", "b"*64, "a"*64)
        self.assertEqual(self.store().read("act1")["state"], "HEALTH_PENDING")
        wrong = dict(self.health("act1"), installed_digest="d"*64)
        with self.assertRaises(ValueError):
            self.store().decide("act1", *self.signed(wrong, 0))
        result = self.store().decide("act1", *self.signed(self.health("act1"), 0))
        self.assertEqual(result["state"], "HEALTH_ACCEPTED")
        self.assertEqual(self.store().read("act1"), result)
        with self.assertRaises(ValueError):
            self.store().decide("act1", *self.signed(self.health("act1"), 0))

    def test_failed_health_and_authorized_recovery(self):
        self.store().installed("act2", "b"*64, "a"*64)
        result = self.store().decide("act2", *self.signed(self.health("act2", "FAIL"), 0))
        self.assertEqual(result["state"], "HEALTH_FAILED")
        record = {k: result[k] for k in ("activation", "unit", "configuration_sha256",
                                         "installed_digest", "previous_digest", "health_record_sha256")}
        record.update(schema="zarc.health-recovery/1", decision="ALLOW_PREVIOUS_IDENTITY",
                      policy_sha256=self.pin)
        with self.assertRaises(ValueError):
            self.store().recover("act2", *self.signed(record, 0), observed_digest="a"*64)
        self.assertEqual(self.store().recover("act2", *self.signed(record, 1),
                                            observed_digest="b"*64)["state"], "RECOVERY_BLOCKED")
        recovered = self.store().recover("act2", *self.signed(record, 1), observed_digest="a"*64)
        self.assertEqual(recovered["state"], "RECOVERY_IDENTITY_OBSERVED")
        self.assertEqual(self.store().read("act2"), recovered)

if __name__ == "__main__":
    unittest.main()
