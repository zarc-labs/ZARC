"""Public evidence projection must not publish delivery records or overclaim."""
# SPDX-License-Identifier: MIT
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from tools.website.engineering_evidence import project


class PublicEngineeringEvidenceTests(unittest.TestCase):
    def test_projection_is_allowlisted_and_revision_bound(self):
        record = {"scope": "SYNTHETIC_HOST_LOCAL_LOOPBACK", "acceptance": "NOT RUN",
                  "conformance": "C0", "campaign_sha256": "a" * 64, "repeat_count": 3,
                  "counts_per_trial": {"full_recheck": 6},
                  "recipients": [{"recipient_id": "OEM-A", "checks": [{
                      "check_id": "CHECK-CHARGE", "baseline": "PASS", "revised": "FAIL",
                      "action": "REEXECUTE", "restricted": "private fixture"}]}],
                  "restricted": "private fixture"}
        envelope = {"record": record, "record_sha256": sha256_object(record)}
        with patch("tools.website.engineering_evidence.build_preview",
                   return_value={"overview": envelope, "deliveries": {"internal": "private fixture"}}):
            public = project(SimpleNamespace(checkout="b" * 40))
        self.assertEqual(public["record"]["source_commit"], "b" * 40)
        self.assertEqual(public["record_sha256"], sha256_object(public["record"]))
        self.assertNotIn("private fixture", str(public))
        self.assertEqual(public["record"]["commercial_benefit"], "NOT MEASURED")
        self.assertEqual(public["record"]["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
