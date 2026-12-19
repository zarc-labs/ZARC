# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import json
import unittest
from engineering.platform.signed_update_review import verify_signed_update


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "optional cryptography runtime missing")
class SignedUpdateReviewTests(unittest.TestCase):
    def setUp(self):
        import cryptography
        if cryptography.__version__ != "51.0.1":
            self.skipTest("optional pinned cryptography runtime missing")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw()
        self.other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        self.payload = b"local fixture only"
        self.declaration = json.dumps({"sha256": hashlib.sha256(self.payload).hexdigest(),
                                       "target": "fixture", "revision": 2}).encode()
        self.signature = self.key.sign(self.declaration)

    def verify(self, payload=None, declaration=None, signature=None, public=None, revision=1):
        return verify_signed_update(self.payload if payload is None else payload,
                                    self.declaration if declaration is None else declaration,
                                    self.signature if signature is None else signature,
                                    self.public if public is None else public,
                                    target="fixture", current_revision=revision)

    def test_signed_declaration_and_payload(self):
        report = self.verify()
        self.assertEqual(report["authenticity"], "PASS for supplied trusted key")
        self.assertEqual(report["integrity"], "PASS")
        self.assertFalse(report["activation_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_wrong_trust_signature_or_declaration(self):
        for arguments in ({"public": self.other}, {"signature": b"0" * 64},
                          {"declaration": self.declaration + b" "}):
            with self.assertRaises(ValueError):
                self.verify(**arguments)

    def test_wrong_payload_and_old_revision(self):
        for arguments in ({"payload": b"other"}, {"revision": 2}):
            with self.assertRaises(ValueError):
                self.verify(**arguments)

if __name__ == "__main__":
    unittest.main()
