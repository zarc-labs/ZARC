# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest
from engineering.platform.update_review import VirtualUpdate, review_image


class UpdateReviewTests(unittest.TestCase):
    def setUp(self):
        self.payload = b"virtual fixture"
        self.digest = hashlib.sha256(self.payload).hexdigest()
        self.declaration = {"sha256": self.digest, "target": "virtual", "revision": 2}

    def test_integrity_scope(self):
        report = review_image(self.payload, self.declaration, self.digest, "virtual", 1)
        self.assertEqual(report["integrity"], "PASS")
        self.assertFalse(report["activation_authority"])
        self.assertEqual(report["authenticity"], "NOT RUN")

    def test_refusals(self):
        for data, target, revision in ((b"other", "virtual", 1), (self.payload, "other", 1),
                                       (self.payload, "virtual", 2)):
            with self.assertRaises(ValueError):
                review_image(data, self.declaration, self.digest, target, revision)

    def test_trial_and_rollback(self):
        fixture = VirtualUpdate("virtual", 1)
        fixture.stage(self.payload, self.declaration, self.digest)
        fixture.trial()
        self.assertEqual(fixture.finish(False)["active_revision"], 1)
        fixture.stage(self.payload, self.declaration, self.digest)
        fixture.trial()
        self.assertEqual(fixture.finish(True)["active_revision"], 2)
        with self.assertRaises(ValueError):
            fixture.stage(self.payload, self.declaration, self.digest)

    def test_interruption_and_order(self):
        fixture = VirtualUpdate("virtual", 1)
        with self.assertRaises(ValueError):
            fixture.trial()
        fixture.stage(self.payload, self.declaration, self.digest)
        with self.assertRaises(ValueError):
            fixture.finish(True)
        self.assertEqual(fixture.interrupt()["active_revision"], 1)
        self.assertEqual(fixture.state, "idle")

if __name__ == "__main__":
    unittest.main()
