# SPDX-License-Identifier: MIT
import hashlib
import unittest
from engineering.platform.reset_admission import assess_reset


class ResetAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.args = dict(previous_epoch=3,current_epoch=4,cause="software",
                         allowed_retention_causes=["software"],expected_schema=1,
                         retained={"epoch":3,"schema":1,"payload":b"fixture",
                                   "sha256":hashlib.sha256(b"fixture").hexdigest()},
                         snapshot={"epoch":4,"generation":1,"complete":True,"valid":True})
    def check(self): return assess_reset(**self.args)
    def test_new_epoch_and_valid_retention(self):
        result=self.check()
        self.assertEqual(result["prior_sessions"],"INVALIDATION_REQUIRED")
        self.assertEqual(result["reuse_payload"],b"fixture")
        self.assertEqual(result["acceptance"],"NOT RUN")
    def test_cause_refused(self):
        for cause in ("unknown","brownout","power_on","watchdog"):
            self.args["cause"]=cause
            result=self.check()
            self.assertEqual(result["retention"],"CAUSE_REFUSED")
            self.assertIsNone(result["reuse_payload"])
    def test_integrity_schema_and_epoch(self):
        record=self.args["retained"]
        record["payload"]=b"altered"
        self.assertEqual(self.check()["retention"],"INTEGRITY_FAILURE")
        record["schema"]=2
        self.assertEqual(self.check()["retention"],"SCHEMA_MISMATCH")
        record["epoch"]=2
        self.assertEqual(self.check()["retention"],"STALE_EPOCH")
    def test_fresh_snapshot_required(self):
        for snapshot in (None,{"epoch":3,"generation":1,"complete":True,"valid":True},
                         {"epoch":4,"generation":1,"complete":False,"valid":True}):
            self.args["snapshot"]=snapshot
            result=self.check()
            self.assertEqual(result["candidate_recovery"],"HOLD")
            self.assertIsNone(result["reuse_payload"])
    def test_initial_snapshot_generation(self):
        self.args["snapshot"]["generation"]=0
        self.assertEqual(self.check()["reuse_payload"],b"fixture")
        self.args["snapshot"]["generation"]=True
        with self.assertRaises(ValueError): self.check()

    def test_invalid_epoch_and_policy(self):
        self.args["current_epoch"]=3
        with self.assertRaises(ValueError): self.check()
        self.args["current_epoch"]=4
        self.args["allowed_retention_causes"]=["unknown"]
        with self.assertRaises(ValueError): self.check()

if __name__ == "__main__":
    unittest.main()
