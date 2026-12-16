# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.deployment import State
from engineering.services.trust import openssl, sign_development
from engineering.services.update_admission import admit_update


class UpdateAdmissionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key = Path(tmp.name) / "key.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.pem = openssl("pkey", "-in", self.key, "-pubout")
        self.artifact = b"benign fixture"
        self.policy = {"schema": "zarc.update-admission-policy/1", "target": "bench",
                       "hardware": "host", "configuration_sha256": "a"*64,
                       "trust_anchor": sha256_bytes(self.pem), "signing_authority": "supplier",
                       "key_custodian": "fixture-custodian", "revocation_path": "fixture-revocation",
                       "revoked_keys": [], "maintenance_authority": "owner",
                       "dependencies": {"peer": [[1, 3], [2, 3]]}, "dependents": {"observer": [[1, 4], [2, 4]]}}
        self.metadata = {"schema": "zarc.signed-update/2", "target": "bench", "hardware": "host",
                         "configuration_sha256": "a"*64, "artifact_sha256": sha256_bytes(self.artifact),
                         "counter": 2, "signing_authority": "supplier", "maintenance_authority": "owner"}

    def admit(self, policy=None, units=None, hardware="host", metadata=None, signature=None):
        p = self.policy if policy is None else policy
        raw = canonical_bytes(self.metadata if metadata is None else metadata)
        return admit_update(State("b"*64, 1), raw, sign_development(raw, self.key) if signature is None else signature,
                            self.pem, self.artifact, p, expected_policy_sha256=sha256_object(p),
                            observed_units={"peer": 3, "observer": 4} if units is None else units,
                            observed_hardware=hardware, configuration="a"*64)

    def test_valid_signed_compatible_update(self):
        state, proof = self.admit()
        self.assertEqual(state.phase, "STAGED")
        self.assertEqual(proof["signature"], "PASS")
        self.assertFalse(proof["physical_activation_authority"])

    def test_refusals(self):
        for args in ({"units": {"peer": 3}}, {"units": {"peer": 2, "observer": 4}},
                     {"hardware": "other"}, {"signature": b"0"*64},
                     {"metadata": dict(self.metadata, artifact_sha256="c"*64)}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.admit(**args)
        for key, value in (("revocation_path", ""), ("key_custodian", ""),
                           ("revoked_keys", [self.policy["trust_anchor"]]),
                           ("signing_authority", "other"), ("dependencies", {})):
            policy = dict(self.policy, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.admit(policy=policy)

if __name__ == "__main__":
    unittest.main()
