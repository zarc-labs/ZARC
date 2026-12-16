# SPDX-License-Identifier: Apache-2.0
import unittest
from io import BytesIO
from zipfile import ZipFile
from engineering.local_exchange.serialization import sha256_bytes, sha256_object
from engineering.local_exchange.customer_builds import build_customer_package, verify_customer_builds


class CustomerBuildTests(unittest.TestCase):
    def setUp(self):
        self.core = {"core.bin": b"common core"}
        self.variants = {"a": {"a.bin": b"customer A secret"}, "b": {"b.bin": b"customer B secret"}}
        def component(data, owner):
            return {"sha256": sha256_bytes(data), "ip_owner": owner, "license": "MIT",
                    "rights_review_sha256": "a"*64}
        self.policy = {"schema": "zarc.customer-build-policy/1",
                       "common": {"core.bin": component(self.core["core.bin"], "core")},
                       "customers": {c: {k: component(v, c) for k, v in items.items()}
                                     for c, items in self.variants.items()}}
        self.pin = sha256_object(self.policy)

    def test_two_isolated_reproducible_builds(self):
        result = verify_customer_builds(self.policy, self.core, self.variants,
                                        expected_policy_sha256=self.pin)
        self.assertEqual(result, verify_customer_builds(self.policy, self.core, self.variants,
                                                       expected_policy_sha256=self.pin))
        for customer, raw in result["packages"].items():
            other = "b" if customer == "a" else "a"
            with ZipFile(BytesIO(raw)) as archive:
                self.assertEqual(set(archive.namelist()), {"manifest.json", "core/core.bin", "private/"+customer+".bin"})
                self.assertEqual(archive.read("core/core.bin"), self.core["core.bin"])
            self.assertNotIn(self.variants[other][other+".bin"], raw)
        self.assertNotEqual(result["builds"][0]["package_sha256"], result["builds"][1]["package_sha256"])

    def test_disclosure_and_common_core_refused(self):
        for common, private in ((self.core, {**self.variants["a"], **self.variants["b"]}),
                                ({"core.bin": b"fork"}, self.variants["a"])):
            with self.assertRaises(ValueError):
                build_customer_package(self.policy, common, private, "a", expected_policy_sha256=self.pin)
        with self.assertRaises(ValueError):
            build_customer_package(self.policy, self.core, self.variants["a"], "a",
                                   expected_policy_sha256="0"*64)

if __name__ == "__main__":
    unittest.main()
