# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.platform.campaign_journal import checkpoint_campaign, resume_campaign, write_checkpoint
from engineering.platform.coordinated_update import UpdateNode
from engineering.platform.signed_campaign import run_campaign


# cryptography is declared in .github/dependencies/platform-verification-requirements.txt, not in
# the base install. Importing it at module scope made the discovered suite error on a host without
# it; the two sibling signed suites already state the same boundary as a skip.
@unittest.skipUnless(importlib.util.find_spec("cryptography"), "optional cryptography runtime missing")
class SignedCampaignTests(unittest.TestCase):
    def setUp(self):
        import cryptography
        if cryptography.__version__ != "51.0.1":
            self.skipTest("optional pinned cryptography runtime missing")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        self.nodes = (UpdateNode("a", 1, 2), UpdateNode("b", 1, 2, ("a",)))
        self.order = ("a", "b")
        self.compat = {("a", "b"): frozenset({(1, 1), (2, 1), (2, 2)})}
        self.keys, self.images = {}, {}
        for name in self.order:
            key = Ed25519PrivateKey.generate()
            self.keys[name] = key.public_key().public_bytes_raw()
            payload = name.encode()
            declaration = json.dumps({"target": name, "revision": 2, "sha256": hashlib.sha256(payload).hexdigest()}).encode()
            self.images[name] = (payload, declaration, key.sign(declaration))

    def run_steps(self, *steps):
        return run_campaign(self.nodes, self.order, self.compat, self.images, self.keys,
                            tuple({"node": n, "outcome": o} for n, o in steps))

    def test_signed_rollback_resume_and_completion(self):
        steps = (("a", "healthy"), ("b", "unhealthy"), ("b", "resume"),
                 ("b", "interrupted"), ("b", "resume"), ("b", "offline"),
                 ("b", "resume"), ("b", "healthy"))
        result = self.run_steps(*steps)
        self.assertEqual(result, self.run_steps(*steps))
        report = result["report"]
        self.assertEqual(report["result"]["versions"], {"a": 2, "b": 2})
        self.assertEqual([e["active_revision"] for e in report["result"]["events"]], [2, 1, 1, 1, 2])
        self.assertEqual(report["result"]["state"], "complete")
        self.assertEqual(report["durable_rollback"], "NOT RUN")

    def test_hold_preserves_prior_revision(self):
        report = self.run_steps(("a", "unhealthy"))["report"]
        self.assertEqual(report["result"]["state"], "held")
        self.assertEqual(report["result"]["versions"], {"a": 1, "b": 1})

    def test_invalid_signature_or_payload_refused(self):
        original = self.images["b"]
        for item in ((b"other", *original[1:]), (*original[:2], bytes(64))):
            self.images["b"] = item
            with self.assertRaises(ValueError):
                self.run_steps(("a", "healthy"))

    def test_order_and_resume_refused(self):
        for steps in ((("b", "healthy"),), (("a", "resume"),),
                      (("a", "unhealthy"), ("a", "healthy"))):
            with self.assertRaises(ValueError):
                self.run_steps(*steps)

    def test_key_and_plan_binding(self):
        self.keys["b"] = self.keys["a"]
        with self.assertRaises(ValueError):
            self.run_steps(("a", "healthy"))
        self.keys.pop("b")
        with self.assertRaisesRegex(ValueError, "key allocation"):
            self.run_steps(("a", "healthy"))


    def test_explicit_virtual_recovery_replayed_from_checkpoint(self):
        args = (self.nodes, self.order, self.compat, self.images, self.keys)
        old = ({"node": "a", "outcome": "healthy"}, {"node": "b", "outcome": "unhealthy"})
        recovery = ({"node": "a", "outcome": "virtual recovery"},)
        raw, digest, _ = checkpoint_campaign(*args, old)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            write_checkpoint(path, raw)
            with self.assertRaisesRegex(ValueError, "not authorized"):
                resume_campaign(path, digest, *args, recovery)
            next_raw, next_digest, result = resume_campaign(
                path, digest, *args, recovery, recovery_authorized=True)
            self.assertEqual(result["report"]["result"]["versions"], {"a": 1, "b": 1})
            self.assertEqual(result["report"]["result"]["state"], "held")
            self.assertEqual(result["report"]["durable_rollback"], "NOT RUN")
            write_checkpoint(path, next_raw)
            more = ({"node": "a", "outcome": "resume"}, {"node": "a", "outcome": "healthy"},
                    {"node": "b", "outcome": "healthy"})
            with self.assertRaisesRegex(ValueError, "not authorized"):
                resume_campaign(path, next_digest, *args, more)
            _, _, completed = resume_campaign(path, next_digest, *args, more, recovery_authorized=True)
            self.assertEqual(completed["report"]["result"]["versions"], {"a": 2, "b": 2})
            self.assertEqual(completed, run_campaign(*args, old + recovery + more, recovery_authorized=True))

if __name__ == "__main__":
    unittest.main()
