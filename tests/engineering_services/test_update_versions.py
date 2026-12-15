# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl, sign_development
from engineering.services.update_versions import version_decision


class UpdateVersionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key = Path(tmp.name) / "key.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.pem = openssl("pkey", "-in", self.key, "-pubout")
        self.current = {"class": "app", "target": "bench", "digest": "a"*64, "release": 2,
                        "interface": "i1", "state": "s1", "security_epoch": 3}
        self.candidate = dict(self.current, digest="b"*64, release=3)
        self.policy = {"class": "app", "target": "bench",
                       "compatibility": [["i1", "s1", "i1", "s1"]], "security_floor": 3,
                       "epoch_not_applicable_rationale": None, "recovery_key_sha256": sha256_bytes(self.pem)}

    def decide(self, candidate, recovery=None, now=10):
        return version_decision(self.current, candidate, self.policy,
                                expected_policy_sha256=sha256_object(self.policy), now=now, recovery=recovery)

    def test_upgrade_and_incompatibility(self):
        self.assertEqual(self.decide(self.candidate)["decision"], "UPGRADE")
        for change in ({"interface": "i2"}, {"state": "s2"}, {"target": "other"},
                       {"security_epoch": 2}, {"release": 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.decide(dict(self.candidate, **change))

    def test_exact_signed_recovery(self):
        candidate = dict(self.candidate, release=1)
        auth = {"schema": "zarc.recovery-authorization/1", "current_digest": self.current["digest"],
                "candidate_digest": candidate["digest"], "policy_sha256": sha256_object(self.policy),
                "target": "bench", "class": "app", "not_before": 5, "expires": 20,
                "decision": "ALLOW_RECOVERY"}
        raw = canonical_bytes(auth)
        recovery = (raw, sign_development(raw, self.key), self.pem)
        self.assertEqual(self.decide(candidate, recovery)["decision"], "AUTHORIZED_RECOVERY_CANDIDATE")
        with self.assertRaises(ValueError):
            self.decide(candidate, recovery, now=20)
        with self.assertRaises(ValueError):
            self.decide(dict(candidate, security_epoch=2), recovery)
        with self.assertRaises(ValueError):
            self.decide(dict(candidate, digest="c"*64), recovery)

if __name__ == "__main__":
    unittest.main()
