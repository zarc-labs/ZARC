# SPDX-License-Identifier: Apache-2.0
"""Simulated update lifecycle campaign (ZARC-ADOPT-028, ZARC-TEC-004, ZARC-ASR-007).

Part one drives the virtual coordinated-update model through interruption at
every position, reverse-order recovery, policy-refused rollback, restart with a
re-planned remainder and the event budget. Part two persists digest-pinned
synthetic campaign checkpoints and refuses every corrupted-artifact fixture.
Everything is an in-memory or local-fixture simulation: no device I/O, no
firmware execution, no production authority and no durable rollback claim.
"""
import hashlib
import importlib.util
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.platform.coordinated_update import CoordinatedUpdate, UpdateNode

CRYPTOGRAPHY_AVAILABLE = importlib.util.find_spec("cryptography") is not None


class CoordinatedUpdateLifecycleCampaignTests(unittest.TestCase):
    def plan(self, b_c_pairs=frozenset({(1, 1), (2, 1), (2, 2)})):
        return CoordinatedUpdate(
            (UpdateNode("a", 1, 2), UpdateNode("b", 1, 2, ("a",)),
             UpdateNode("c", 1, 2, ("b",))),
            ("a", "b", "c"),
            {("a", "b"): frozenset({(1, 1), (2, 1), (2, 2)}), ("b", "c"): b_c_pairs})

    def test_full_lifecycle_installs_every_node_in_order(self):
        model = self.plan()
        for identity in ("a", "b", "c"):
            report = model.advance(identity, available=True, healthy=True)
        self.assertEqual(report["state"], "complete")
        self.assertEqual(report["versions"], {"a": 2, "b": 2, "c": 2})
        self.assertEqual([event["outcome"] for event in report["events"]],
                         ["installed", "installed", "installed"])
        self.assertFalse(report["production_authority"])
        self.assertEqual(report["durable_recovery"], "NOT RUN")

    def test_interruption_at_every_position_holds_and_recovers(self):
        failures = {"offline": ({"available": False, "healthy": True}, "offline"),
                    "interrupted": ({"available": True, "healthy": True, "interrupted": True},
                                    "interrupted"),
                    "unhealthy": ({"available": True, "healthy": False}, "rolled back")}
        for position, identity in enumerate(("a", "b", "c")):
            for name, (values, recorded) in failures.items():
                with self.subTest(position=identity, outcome=name):
                    model = self.plan()
                    for predecessor in ("a", "b", "c")[:position]:
                        model.advance(predecessor, available=True, healthy=True)
                    before = model.observe()["versions"]
                    report = model.advance(identity, **values)
                    self.assertEqual(report["state"], "held")
                    self.assertEqual(report["events"][-1]["outcome"], recorded)
                    self.assertEqual(report["versions"][identity],
                                         model.nodes[identity].current)
                    # A held campaign refuses further activation until resumed.
                    with self.assertRaises(ValueError):
                        model.advance(identity, available=True, healthy=True)
                    model.resume()
                    for follower in ("a", "b", "c")[position:]:
                        model.advance(follower, available=True, healthy=True)
                    self.assertEqual(model.observe()["state"], "complete")
                    self.assertNotEqual(before, model.observe()["versions"])

    def test_recovery_requires_authorization_and_reverse_order(self):
        model = self.plan()
        model.advance("a", available=True, healthy=True)
        model.advance("b", available=True, healthy=False)
        frozen = model.observe()
        for authority in (False, 1, "yes"):
            with self.assertRaises(ValueError):
                model.rollback_last("a", recovery_authorized=authority)
        # The uninstalled node is not the last accepted node.
        with self.assertRaises(ValueError):
            model.rollback_last("b", recovery_authorized=True)
        self.assertEqual(model.observe(), frozen)
        recovered = model.rollback_last("a", recovery_authorized=True)
        self.assertEqual(recovered["versions"], {"a": 1, "b": 1, "c": 1})
        self.assertEqual(recovered["next_node"], "a")
        model.resume()
        for identity in ("a", "b", "c"):
            model.advance(identity, available=True, healthy=True)
        self.assertEqual(model.observe()["versions"], {"a": 2, "b": 2, "c": 2})

    def test_unapproved_windows_block_activation_and_recovery_alike(self):
        # A mixed fleet outside the approved windows can never start a
        # campaign, so neither activation nor recovery can cross one.
        with self.assertRaises(ValueError):
            self.plan(b_c_pairs=frozenset({(1, 1), (2, 2)}))
        # With approved windows, every recovery step re-verifies compatibility
        # and returns the fleet to the originally admitted revisions.
        model = self.plan()
        for identity in ("a", "b", "c"):
            model.advance(identity, available=True, healthy=True)
        for identity in ("c", "b", "a"):
            report = model.rollback_last(identity, recovery_authorized=True)
        self.assertEqual(report["versions"], {"a": 1, "b": 1, "c": 1})
        self.assertEqual(report["state"], "held")
        self.assertEqual(report["next_node"], "a")
        self.assertEqual([event["outcome"] for event in report["events"]][-3:],
                         ["virtual recovery"] * 3)

    def test_restart_replans_the_remaining_nodes(self):
        """An interrupted fleet restarts from the admitted revisions (ASR-007)."""
        model = self.plan()
        model.advance("a", available=True, healthy=True)
        model.advance("b", available=True, healthy=False)
        held = model.observe()
        # The interrupted plan stays frozen; no node activates through it.
        with self.assertRaises(ValueError):
            model.advance("b", available=True, healthy=True)
        # Restart: a fresh plan covers only the not-yet-updated nodes and the
        # compatibility windows of the mixed fleet that was already admitted.
        restarted = CoordinatedUpdate(
            (UpdateNode("b", 1, 2), UpdateNode("c", 1, 2, ("b",))),
            ("b", "c"),
            {("b", "c"): frozenset({(1, 1), (2, 1), (2, 2)})})
        restarted.advance("b", available=True, healthy=True)
        report = restarted.advance("c", available=True, healthy=True)
        self.assertEqual(report["state"], "complete")
        self.assertEqual(report["versions"], {"b": 2, "c": 2})
        self.assertEqual(held["versions"], {"a": 2, "b": 1, "c": 1})

    def test_event_budget_is_bounded(self):
        model = self.plan()
        operations = 0
        with self.assertRaisesRegex(ValueError, "event budget"):
            while operations < 300:
                model.advance("a", available=True, healthy=False)
                model.resume()
                operations += 1
        self.assertEqual(len(model.observe()["events"]), 256)


@unittest.skipUnless(CRYPTOGRAPHY_AVAILABLE,
                     "probed importlib.util.find_spec('cryptography'): not installed")
class CampaignCheckpointRefusalTests(unittest.TestCase):
    def setUp(self):
        import cryptography
        # The literal stays inline on purpose: this site is one of the guard files
        # tests/test_dependency_campaign_pins.py compares against the cryptography pin
        # in .github/dependencies/platform-verification-requirements.txt, and
        # engineering.platform.signed_update_review raises
        # "unsupported cryptography runtime version" for anything else.
        if cryptography.__version__ != "51.0.1":
            # The library is present, so this is not an absent-toolchain skip: the
            # campaign cannot run in this environment, and
            # engineering.platform.signed_update_review rejects the runtime outright
            # with "unsupported cryptography runtime version". A skip here previously
            # reported six refused-corruption checks as "not applicable".
            self.fail("cryptography %s is installed but the checkpoint campaign is admitted on "
                      "51.0.1 (pinned in .github/dependencies/platform-verification-requirements.txt "
                      "and required by engineering.platform.signed_update_review); a present "
                      "runtime the campaign refuses is a failure, not a skip"
                      % cryptography.__version__)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        payload = b"synthetic"
        declaration = json.dumps({"target": "a", "revision": 2,
                                  "sha256": hashlib.sha256(payload).hexdigest()}).encode()
        self.args = ((UpdateNode("a", 1, 2),), ("a",), {},
                     {"a": (payload, declaration, key.sign(declaration))},
                     {"a": key.public_key().public_bytes_raw()})
        self.interrupted = ({"node": "a", "outcome": "interrupted"},)
        self.continuation = ({"node": "a", "outcome": "resume"},
                             {"node": "a", "outcome": "healthy"})
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "checkpoint.json"
        from engineering.platform.campaign_journal import checkpoint_campaign, write_checkpoint
        self.raw, self.digest, self.result = checkpoint_campaign(*self.args, self.interrupted)
        write_checkpoint(self.path, self.raw)
        self.initial_raw = self.raw

    _UNSET = object()

    def resume(self, more_steps=None, digest=_UNSET, args=None, path=None):
        from engineering.platform.campaign_journal import resume_campaign
        return resume_campaign(path if path is not None else self.path,
                               self.digest if digest is self._UNSET else digest,
                               *(args if args is not None else self.args),
                               more_steps if more_steps is not None else self.continuation)

    def test_restart_replays_from_the_pinned_checkpoint(self):
        from engineering.platform.signed_campaign import run_campaign
        _, _, report = self.resume()
        self.assertEqual(report, run_campaign(*self.args, self.interrupted + self.continuation))
        self.assertEqual(report["report"]["result"]["versions"], {"a": 2})
        self.assertEqual(report["report"]["durable_rollback"], "NOT RUN")
        # A second restart over the same artifact replays identically.
        _, _, again = self.resume()
        self.assertEqual(again["sha256"], report["sha256"])
        # The retained checkpoint artifact itself is never rewritten by a resume.
        self.assertEqual(self.path.read_bytes(), self.initial_raw)

    def test_corrupt_checkpoint_artifact_matrix_is_refused(self):
        mutations = {
            "truncated": self.raw[:-1],
            "mid-file byte flip": self.raw[:len(self.raw) // 2] + bytes([self.raw[len(self.raw) // 2] ^ 0x01]) + self.raw[len(self.raw) // 2 + 1:],
            "schema tampered": json.dumps({**json.loads(self.raw), "schema": "other"}).encode(),
            "extra field": json.dumps({**json.loads(self.raw), "extra": 1}).encode(),
            "missing steps": json.dumps({k: v for k, v in json.loads(self.raw).items()
                                         if k != "steps"}).encode(),
            "report digest tampered": json.dumps({**json.loads(self.raw),
                                                  "report_sha256": "0" * 64}).encode(),
            "plan digest tampered": json.dumps({**json.loads(self.raw),
                                                "plan_sha256": "0" * 64}).encode(),
            "empty": b"",
        }
        for name, raw in mutations.items():
            with self.subTest(corruption=name):
                self.path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    self.resume()

    def test_missing_replaced_and_non_regular_artifacts_refused(self):
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.resume()
        self.path.mkdir()
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.resume()
        self.path.rmdir()
        if os.name == "posix":
            target = self.path.parent / "elsewhere.json"
            target.write_bytes(self.raw)
            self.path.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "unavailable"):
                self.resume()
            self.path.unlink()
        self.path.write_bytes(self.raw)

    def test_wrong_trusted_fingerprint_and_oversized_artifact_refused(self):
        for fingerprint in ("0" * 64, "x" * 64, self.digest.upper(), "", None, 7):
            with self.subTest(fingerprint=repr(fingerprint)):
                with self.assertRaises(ValueError):
                    self.resume(digest=fingerprint)
        from engineering.platform.campaign_journal import MAX_CHECKPOINT, write_checkpoint
        with self.assertRaises(ValueError):
            write_checkpoint(self.path, b"x" * (MAX_CHECKPOINT + 1))

    def test_changed_plan_keys_or_images_refused_on_restart(self):
        changed_nodes = (UpdateNode("a", 0, 2),)
        with self.assertRaisesRegex(ValueError, "plan mismatch"):
            self.resume(args=(changed_nodes,) + self.args[1:])
        with self.assertRaises(ValueError):
            self.resume(args=self.args[:-1] + ({"a": bytes(32)},))
        changed_images = {"a": (b"other", self.args[3]["a"][1], self.args[3]["a"][2])}
        with self.assertRaises(ValueError):
            self.resume(args=(self.args[0], self.args[1], self.args[2],
                              changed_images, self.args[4]))

    def test_authorized_virtual_recovery_across_checkpoint(self):
        from engineering.platform.campaign_journal import checkpoint_campaign, resume_campaign
        # The node was installed before the checkpoint, so the reverse
        # recovery has an accepted revision to restore.
        installed = ({"node": "a", "outcome": "healthy"},)
        recovery_steps = ({"node": "a", "outcome": "virtual recovery"},
                          {"node": "a", "outcome": "resume"},
                          {"node": "a", "outcome": "healthy"})
        raw, digest, result = checkpoint_campaign(*self.args, installed,
                                                  recovery_authorized=True)
        self.assertEqual(result["report"]["result"]["versions"], {"a": 2})
        self.path.write_bytes(raw)
        # Replay of the authorized recovery step requires the same declaration.
        with self.assertRaises(ValueError):
            resume_campaign(self.path, digest, *self.args, recovery_steps)
        report = resume_campaign(self.path, digest, *self.args, recovery_steps,
                                 recovery_authorized=True)[2]
        self.assertEqual(report["report"]["result"]["versions"], {"a": 2})
        self.assertEqual(report["report"]["result"]["events"][-1]["outcome"], "installed")
        # Without the declared authorization the recovery step is refused.
        with self.assertRaises(ValueError):
            checkpoint_campaign(*self.args, installed + recovery_steps[:1])


if __name__ == "__main__":
    unittest.main()