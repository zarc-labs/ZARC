# SPDX-License-Identifier: Apache-2.0
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.trust import openssl, sign_development
from engineering.services.virtual_artifact_deployment import VirtualArtifactDeployment


class VirtualArtifactDeploymentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "unit.db"
        self.key = self.root / "key.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", self.key)
        self.pem = openssl("pkey", "-in", self.key, "-pubout")
        self.old = b"original virtual image"
        self.new = b"replacement virtual image"
        self.config = "a" * 64
        self.policy = {"schema": "zarc.update-admission-policy/1", "target": "bench",
                       "hardware": "virtual", "configuration_sha256": self.config,
                       "trust_anchor": sha256_bytes(self.pem), "signing_authority": "supplier",
                       "key_custodian": "fixture-custodian", "revocation_path": "fixture-revocation",
                       "revoked_keys": [], "maintenance_authority": "owner",
                       "dependencies": {}, "dependents": {}}
        self.open().initialize(self.old, counter=1)

    def open(self):
        return VirtualArtifactDeployment(self.path, unit="bench", configuration_sha256=self.config)

    def stage(self, sequence=0, signature=None, authorized=True):
        metadata = canonical_bytes({"schema": "zarc.signed-update/2", "target": "bench",
            "hardware": "virtual", "configuration_sha256": self.config,
            "artifact_sha256": sha256_bytes(self.new), "counter": 2,
            "signing_authority": "supplier", "maintenance_authority": "owner"})
        return self.open().stage_signed(sequence, metadata=metadata,
            signature=sign_development(metadata, self.key) if signature is None else signature,
            public_key=self.pem, artifact=self.new, policy=self.policy,
            expected_policy_sha256=sha256_object(self.policy), observed_units={},
            observed_hardware="virtual", maintenance_authorized=authorized)

    def test_read_only_observation_binds_store_identity_without_authority(self):
        pin = "b" * 40
        def snapshot(phase, sequence, selected):
            exported = self.open().observation(source_commit=pin)
            r = exported["record"]
            self.assertEqual(exported["record_sha256"], sha256_object(r))
            self.assertEqual((r["phase"], r["sequence"], r["selected_digest"]),
                             (phase, sequence, selected))
            self.assertEqual(r["configuration_sha256"], self.config)
            self.assertEqual(r["declared_source_commit"], pin)
            self.assertIsNone(r["observed_runtime_digest"])
            self.assertFalse(r["physical_activation_authority"])
            self.assertEqual(r["acceptance"], "NOT RUN")
            self.assertEqual(self.open().inspect()["sequence"], sequence)
            return r

        old, new = sha256_bytes(self.old), sha256_bytes(self.new)
        self.assertIsNone(snapshot("READY", 0, old)["pending_digest"])
        self.stage()
        self.assertEqual(snapshot("STAGED", 1, old)["pending_digest"], new)
        self.open().select_trial(1, maintenance_authorized=True)
        self.assertEqual(snapshot("HEALTH_PENDING", 2, new)["accepted_digest"], old)
        self.open().complete_trial(2, observed_artifact=self.new, healthy=False,
                                   maintenance_authorized=True)
        snapshot("RECOVERY_BLOCKED", 3, None)
        self.open().confirm_recovery(3, observed_artifact=self.old, healthy=True,
                                     maintenance_authorized=True)
        snapshot("READY", 4, old)

    def test_observation_refuses_missing_store_and_corrupt_payload(self):
        missing = self.root / "missing.db"
        obj = VirtualArtifactDeployment(missing, unit="bench", configuration_sha256=self.config)
        with self.assertRaises(ValueError):
            obj.observation(source_commit="b" * 40)
        self.assertFalse(missing.exists())
        with self.assertRaises(ValueError):
            self.open().observation(source_commit="not-a-revision")
        db = sqlite3.connect(self.path)
        try:
            db.execute("UPDATE image SET payload=?", (b"tampered",))
            db.commit()
        finally:
            db.close()
        with self.assertRaises(ValueError):
            self.open().observation(source_commit="b" * 40)

    def test_inspect_is_read_only_and_refuses_missing_store(self):
        missing = self.root / "missing.db"
        obj = VirtualArtifactDeployment(missing, unit="bench", configuration_sha256=self.config)
        with self.assertRaises(ValueError):
            obj.inspect()
        self.assertFalse(missing.exists())
        before = self.path.read_bytes()
        summary = self.open().inspect()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(summary["sequence"], 0)
        self.assertEqual(summary["phase"], "READY")

    def test_signed_install_and_reopen(self):
        self.assertEqual(self.stage()[0], 1)
        self.assertEqual(self.open().selected_artifact()[3], self.old)
        self.assertEqual(self.open().select_trial(1, maintenance_authorized=True), 2)
        self.assertEqual(self.open().selected_artifact()[3], self.new)
        self.assertEqual(self.open().complete_trial(2, observed_artifact=self.new, healthy=True,
                                                   maintenance_authorized=True), 3)
        self.assertEqual(self.open().selected_artifact()[1:], ("READY", sha256_bytes(self.new), self.new))
        self.assertEqual(self.open().inspect()["native_execution"], "NOT RUN")

    def test_failed_trial_restores_original_bytes(self):
        self.stage()
        self.open().select_trial(1, maintenance_authorized=True)
        self.assertEqual(self.open().complete_trial(2, observed_artifact=self.new, healthy=False,
                                                   maintenance_authorized=True), 3)
        self.assertEqual(self.open().inspect()["phase"], "RECOVERY_BLOCKED")
        with self.assertRaises(ValueError):
            self.open().selected_artifact()
        self.assertEqual(self.open().recovery_artifact(3, maintenance_authorized=True),
                         (3, sha256_bytes(self.old), self.old))
        self.assertEqual(self.open().inspect()["phase"], "RECOVERY_BLOCKED")
        self.assertEqual(self.open().confirm_recovery(3, observed_artifact=self.old, healthy=True,
                                                      maintenance_authorized=True), 4)
        self.assertEqual(self.open().selected_artifact()[1:], ("READY", sha256_bytes(self.old), self.old))

    def test_recovery_refuses_stale_wrong_unhealthy_and_unauthorized_observations(self):
        self.stage()
        self.open().select_trial(1, maintenance_authorized=True)
        self.open().complete_trial(2, observed_artifact=self.new, healthy=False,
                                   maintenance_authorized=True)
        for sequence, artifact, healthy, authorized in (
                (2, self.old, True, True), (3, self.new, True, True),
                (3, self.old, False, True), (3, self.old, True, False)):
            with self.subTest(sequence=sequence, healthy=healthy, authorized=authorized):
                with self.assertRaises(ValueError):
                    self.open().confirm_recovery(sequence, observed_artifact=artifact, healthy=healthy,
                                                 maintenance_authorized=authorized)
        with self.assertRaises(ValueError):
            self.open().recovery_artifact(3, maintenance_authorized=False)
        self.assertEqual(self.open().inspect()["phase"], "RECOVERY_BLOCKED")
        self.assertEqual(self.open().inspect()["sequence"], 3)

    def test_refused_signature_stale_checkpoint_and_wrong_observation(self):
        with self.assertRaises(ValueError):
            self.stage(signature=b"0" * 64)
        with self.assertRaises(ValueError):
            self.stage(authorized=False)
        self.assertEqual(self.open().inspect()["sequence"], 0)
        self.stage()
        with self.assertRaises(ValueError):
            self.open().select_trial(0, maintenance_authorized=True)
        with self.assertRaises(ValueError):
            self.open().select_trial(1, maintenance_authorized=False)
        self.open().select_trial(1, maintenance_authorized=True)
        with self.assertRaises(ValueError):
            self.open().complete_trial(2, observed_artifact=self.old, healthy=True,
                                       maintenance_authorized=True)
        self.assertEqual(self.open().inspect()["phase"], "HEALTH_PENDING")

    def test_corrupted_payload_blocks_selection(self):
        self.stage()
        db = sqlite3.connect(self.path)
        try:
            db.execute("UPDATE image SET payload=? WHERE digest=?", (b"tampered", sha256_bytes(self.old)))
            db.commit()
        finally:
            db.close()
        with self.assertRaises(ValueError):
            self.open().select_trial(1, maintenance_authorized=True)
        with self.assertRaises(ValueError):
            self.open().selected_artifact()

if __name__ == "__main__":
    unittest.main()
