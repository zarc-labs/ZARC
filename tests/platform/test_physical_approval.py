# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.local_exchange.serialization import sha256_bytes, sha256_object
from engineering.platform.physical_approval import REQUIREMENTS, verify_plan_decision
from engineering.services.trust import openssl, sign_development


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL provider required")
class PhysicalApprovalTests(unittest.TestCase):
    def test_authentication_and_binding(self):
        plan = {"target": "fixture", "configuration_sha256": "a"*64}
        decision = {"schema": "zarc.g1-plan-approval/1", "decision": "APPROVED",
                    "authority": "fixture-owner", "plan_sha256": sha256_object(plan),
                    "configuration_sha256": plan["configuration_sha256"],
                    "target": "fixture", "requirements": list(REQUIREMENTS)}
        data = json.dumps(decision).encode()
        with TemporaryDirectory() as folder:
            key = Path(folder)/"key.pem"
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
            public = openssl("pkey", "-in", key, "-pubout")
            signature = sign_development(data, key)
            trusted = sha256_bytes(public)
            result = verify_plan_decision(plan, data, signature, public, trusted_key_sha256=trusted)
            self.assertEqual(result["physical_acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                verify_plan_decision({**plan, "target": "other"}, data, signature, public,
                                     trusted_key_sha256=trusted)
            with self.assertRaises(ValueError):
                verify_plan_decision(plan, data+b" ", signature, public, trusted_key_sha256=trusted)
            with self.assertRaises(ValueError):
                verify_plan_decision(plan, data, signature, public, trusted_key_sha256="0"*64)

if __name__ == "__main__":
    unittest.main()
