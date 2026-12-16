# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.services.deployment import State, stage, activate, health
from engineering.services.deployment_journal import DeploymentJournal


class DeploymentJournalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "deployment.db"
        self.initial = State("a"*64, 1)
        self.open().initialize(self.initial)

    def open(self):
        return DeploymentJournal(self.path, unit="bench", configuration_sha256="c"*64)

    def test_restart_at_each_boundary(self):
        staged = stage(self.initial, "b"*64, 2, signature_verified=True,
                       compatible=True, maintenance_authorized=True)
        self.open().commit(0, staged)
        self.assertEqual(self.open().load(), (1, staged))
        self.assertEqual(self.open().reconcile_restart("a"*64)["disposition"], "STAGED_RECOVERABLE")
        pending = activate(staged, "b"*64)
        self.open().commit(1, pending)
        self.assertEqual(self.open().reconcile_restart("b"*64)["disposition"], "TRIAL_HEALTH_PENDING")
        accepted = health(pending, healthy=True, observed_digest="b"*64)
        self.open().commit(2, accepted)
        self.assertEqual(self.open().reconcile_restart("b"*64)["disposition"], "ACCEPTED_IDENTITY_OBSERVED")
        self.assertEqual(self.open().reconcile_restart(None)["disposition"], "UNAVAILABLE")

    def test_stale_transition_and_blocked_recovery(self):
        staged = stage(self.initial, "b"*64, 2, signature_verified=True,
                       compatible=True, maintenance_authorized=True)
        self.open().commit(0, staged)
        with self.assertRaises(ValueError):
            self.open().commit(0, staged)
        pending = activate(staged, "b"*64)
        self.open().commit(1, pending)
        blocked = health(pending, healthy=False, observed_digest="b"*64)
        self.open().commit(2, blocked)
        self.assertEqual(self.open().load(), (3, blocked))
        self.assertEqual(self.open().reconcile_restart("b"*64)["disposition"], "UNAVAILABLE")
        self.assertEqual(self.open().reconcile_restart("a"*64)["disposition"],
                         "RECOVERY_IDENTITY_OBSERVED_REVIEW_REQUIRED")
        self.open().commit(3, self.initial)
        self.assertEqual(self.open().load(), (4, self.initial))

if __name__ == "__main__":
    unittest.main()
