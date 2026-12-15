# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest
from engineering.platform.reset_admission import MAX_EPOCH, MAX_PAYLOAD, assess_reset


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

    def test_retention_payload_boundaries(self):
        for size in (0, 1, MAX_PAYLOAD):
            with self.subTest(size=size):
                payload = b"x" * size
                self.args["retained"].update(payload=payload,
                                             sha256=hashlib.sha256(payload).hexdigest())
                result = self.check()
                self.assertEqual(result["retention"], "CANDIDATE_VALID")
                self.assertEqual(result["reuse_payload"], payload)
        payload = b"x" * (MAX_PAYLOAD + 1)
        self.args["retained"].update(payload=payload,
                                     sha256=hashlib.sha256(payload).hexdigest())
        with self.assertRaisesRegex(ValueError, "invalid retained payload"):
            self.check()
        self.args["retained"] = None
        result = self.check()
        self.assertEqual(result["retention"], "ABSENT")
        self.assertIsNone(result["reuse_payload"])

    def test_epoch_upper_boundary_and_nonwrapping(self):
        self.args.update(previous_epoch=MAX_EPOCH - 1, current_epoch=MAX_EPOCH)
        self.args["retained"]["epoch"] = MAX_EPOCH - 1
        self.args["snapshot"].update(epoch=MAX_EPOCH, generation=MAX_EPOCH)
        result = self.check()
        self.assertEqual(result["epoch"], MAX_EPOCH)
        self.assertEqual(result["reuse_payload"], b"fixture")
        for epoch in (0, 1, MAX_EPOCH - 1, MAX_EPOCH + 1, True):
            with self.subTest(epoch=epoch):
                self.args.update(previous_epoch=MAX_EPOCH, current_epoch=epoch)
                with self.assertRaises(ValueError):
                    self.check()

    def test_recovery_requires_both_snapshot_flags(self):
        for complete in (False, True):
            for valid in (False, True):
                with self.subTest(complete=complete, valid=valid):
                    self.args["snapshot"].update(complete=complete, valid=valid)
                    result = self.check()
                    fresh = complete and valid
                    self.assertEqual(result["reuse_payload"], b"fixture" if fresh else None)
                    self.assertEqual(result["candidate_recovery"], "REVIEW_READY" if fresh else "HOLD")
                    self.assertEqual(result["prior_sessions"], "INVALIDATION_REQUIRED")
                    self.assertEqual(result["metadata_authenticity"], "NOT ASSESSED")
                    self.assertEqual(result["native_reset_execution"], "NOT RUN")
                    self.assertEqual(result["acceptance"], "NOT RUN")

if __name__ == "__main__":
    unittest.main()
