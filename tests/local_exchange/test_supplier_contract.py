# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.local_exchange.supplier_contract import verify_build_acceptance, verify_contract
from engineering.services.trust import openssl, sign_development


class ContractTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.keys = [Path(tmp.name)/name for name in ("supplier.pem", "customer.pem")]
        for key in self.keys:
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        self.pems = [openssl("pkey", "-in", k, "-pubout") for k in self.keys]
        self.artifacts = {"contract_sha256": b"synthetic contract",
                          "ip_schedule_sha256": b"synthetic IP schedule",
                          "build_policy_sha256": b"synthetic build policy"}
        fields = {"supplier": "supplier", "customer": "customer", "scope": "bench",
                  **{k: sha256_bytes(v) for k,v in self.artifacts.items()}}
        self.policy = {**fields, "supplier_key_sha256": sha256_bytes(self.pems[0]),
                       "customer_key_sha256": sha256_bytes(self.pems[1])}
        self.record = dict(fields, schema="zarc.supplier-contract/1", contract_id="contract-1")

    def args(self):
        data = canonical_bytes(self.record)
        return (data, sign_development(data, self.keys[0]), self.pems[0],
                sign_development(data, self.keys[1]), self.pems[1], self.policy, self.artifacts)

    def verify(self):
        return verify_contract(*self.args(), expected_policy_sha256=sha256_object(self.policy))

    def test_contract_and_build_decision(self):
        contract = self.verify()
        self.assertEqual(contract["mutual_signature_verification"], "PASS")
        self.assertEqual(contract["legal_review"], "NOT RUN")
        evidence = {k: ("synthetic " + k).encode() for k in
                    ("binary_sha256", "build_log_sha256", "ip_review_sha256", "test_report_sha256")}
        decision = {k: contract[k] for k in ("contract_id", "contract_record_sha256",
                    "policy_sha256", "customer", "scope", "build_policy_sha256")}
        decision.update({k: sha256_bytes(v) for k,v in evidence.items()},
                        schema="zarc.customer-build-decision/1", decision="ACCEPT_SCOPE")
        raw = canonical_bytes(decision)
        def review():
            return verify_build_acceptance(*self.args(), raw, sign_development(raw, self.keys[1]),
                    evidence, expected_policy_sha256=sha256_object(self.policy))
        self.assertEqual(review()["customer_decision"], "ACCEPT_SCOPE")
        self.assertEqual(review()["product_acceptance"], "NOT RUN")
        evidence["binary_sha256"] = b"changed binary"
        with self.assertRaises(ValueError):
            review()

    def test_scope_and_artifact_rejection(self):
        self.record["scope"] = "different"
        with self.assertRaises(ValueError):
            self.verify()
        self.record["scope"] = "bench"
        self.artifacts["ip_schedule_sha256"] = b"changed"
        with self.assertRaises(ValueError):
            self.verify()

    def test_reject_wrong_signer(self):
        args = list(self.args())
        args[3] = args[1]
        with self.assertRaises(ValueError):
            verify_contract(*args, expected_policy_sha256=sha256_object(self.policy))

if __name__ == "__main__":
    unittest.main()
