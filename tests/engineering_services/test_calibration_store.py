# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.calibration_store import CalibrationStore, decode_calibration, TARGET
from engineering.services.trust import openssl, sign_development


class CalibrationStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.key = root / "key.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.pem = openssl("pkey", "-in", self.key, "-pubout")
        self.config = "a"*64
        self.data = root/"data"
        self.data.mkdir()
        self.old = canonical_bytes({"schema":"zarc.bench-calibration/1","scale_permille":1000,"offset_mv":0})
        self.new = canonical_bytes({"schema":"zarc.bench-calibration/1","scale_permille":1020,"offset_mv":-5})
        self.policy = {"schema":"zarc.update-admission-policy/1","target":TARGET,"hardware":"host",
                       "configuration_sha256":self.config,"trust_anchor":sha256_bytes(self.pem),
                       "signing_authority":"supplier","key_custodian":"fixture-custodian",
                       "revocation_path":"fixture-revocation","revoked_keys":[],
                       "maintenance_authority":"owner","dependencies":{},"dependents":{}}
        self.store = self.open()
        self.store.initialize(self.old,1)

    def open(self):
        return CalibrationStore(self.data, configuration_sha256=self.config)

    def stage(self, *, authorized=True, counter=2, signature=None):
        raw=canonical_bytes({"schema":"zarc.signed-update/2","target":TARGET,"hardware":"host",
                             "configuration_sha256":self.config,"artifact_sha256":sha256_bytes(self.new),
                             "counter":counter,"signing_authority":"supplier","maintenance_authority":"owner"})
        return self.store.stage(raw, sign_development(raw,self.key) if signature is None else signature,
                                self.pem,self.new,self.policy,expected_policy_sha256=sha256_object(self.policy),
                                observed_units={},observed_hardware="host",maintenance_authorized=authorized)

    def test_persistent_trial_and_acceptance(self):
        self.assertEqual(self.store.accepted(),self.old)
        self.stage()
        self.store=self.open()
        self.assertEqual(self.store.trial(),self.new)
        self.store=self.open()
        self.assertEqual(self.store.trial(),self.new)
        with self.assertRaises(ValueError): self.store.accepted()
        self.assertEqual(self.store.resolve(self.new,healthy=True),"READY")
        self.assertEqual(self.open().accepted(),self.new)

    def test_failed_health_requires_explicit_recovery_observation(self):
        self.stage()
        self.assertEqual(self.store.trial(),self.new)
        self.assertEqual(self.store.resolve(self.new,healthy=False),"RECOVERY_BLOCKED")
        self.store=self.open()
        self.assertEqual(self.store.recovery_data(),self.old)
        with self.assertRaises(ValueError): self.store.confirm_recovery(self.new)
        self.assertEqual(self.store.confirm_recovery(self.old),"READY")
        self.assertEqual(self.open().accepted(),self.old)

    def test_refusals(self):
        for args in ({"authorized":False},{"signature":bytes(64)},{"counter":1}):
            with self.subTest(args=args), self.assertRaises(ValueError): self.stage(**args)
        self.assertEqual(self.store.accepted(),self.old)
        with self.assertRaises(ValueError): decode_calibration(b"executable or unknown bytes")

    def test_corrupt_retained_data_blocks_trial(self):
        self.stage()
        (self.data/(sha256_bytes(self.new)+".data")).write_bytes(self.old)
        with self.assertRaises(ValueError): self.open().trial()


if __name__=="__main__":
    unittest.main()
