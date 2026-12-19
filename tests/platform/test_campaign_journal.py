# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from engineering.platform.campaign_journal import checkpoint_campaign, resume_campaign, write_checkpoint
from engineering.platform.coordinated_update import UpdateNode
from engineering.platform.signed_campaign import run_campaign


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "optional cryptography unavailable")
class CampaignJournalTests(unittest.TestCase):
    def setUp(self):
        import cryptography
        if cryptography.__version__ != "51.0.1":
            self.skipTest("required cryptography version unavailable")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        payload = b"synthetic"
        declaration = json.dumps({"target": "a", "revision": 2, "sha256": hashlib.sha256(payload).hexdigest()}).encode()
        self.args = ((UpdateNode("a", 1, 2),), ("a",), {}, {"a": (payload, declaration, key.sign(declaration))},
                     {"a": key.public_key().public_bytes_raw()})
        self.old = ({"node": "a", "outcome": "interrupted"},)
        self.new = ({"node": "a", "outcome": "resume"}, {"node": "a", "outcome": "healthy"})
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "checkpoint.json"
        self.raw, self.digest, self.result = checkpoint_campaign(*self.args, self.old)
        self.assertEqual(write_checkpoint(self.path, self.raw), self.digest)

    def test_persist_reload_replay_and_commit(self):
        self.assertEqual(self.result["report"]["result"]["versions"], {"a": 1})
        raw, digest, result = resume_campaign(self.path, self.digest, *self.args, self.new)
        self.assertEqual(result, run_campaign(*self.args, self.old + self.new))
        self.assertEqual(result["report"]["result"]["versions"], {"a": 2})
        self.assertEqual(write_checkpoint(self.path, raw), digest)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(result["report"]["durable_rollback"], "NOT RUN")

    def test_truncated_or_changed_checkpoint_refused(self):
        self.path.write_bytes(self.raw[:-1])
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            resume_campaign(self.path, self.digest, *self.args, self.new)
        self.path.write_bytes(self.raw)
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            resume_campaign(self.path, "0" * 64, *self.args, self.new)

    def test_changed_plan_or_key_refused(self):
        with self.assertRaisesRegex(ValueError, "plan mismatch"):
            resume_campaign(self.path, self.digest, (UpdateNode("a", 0, 2),), *self.args[1:], self.new)
        with self.assertRaises(ValueError):
            resume_campaign(self.path, self.digest, *self.args[:-1], {"a": bytes(32)}, self.new)

    def test_no_implicit_resume_and_bad_report_refused(self):
        with self.assertRaises(ValueError):
            resume_campaign(self.path, self.digest, *self.args, self.new[1:])
        saved = json.loads(self.raw)
        saved["report_sha256"] = "0" * 64
        changed = json.dumps(saved).encode()
        digest = write_checkpoint(self.path, changed)
        with self.assertRaisesRegex(ValueError, "replay mismatch"):
            resume_campaign(self.path, digest, *self.args, self.new)

if __name__ == "__main__":
    unittest.main()
