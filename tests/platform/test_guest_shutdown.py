# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.guest_shutdown import Guest, GuestShutdown, MAX_TICK


def coordinator(**kwargs):
    config = dict(request=7, host_epoch=2, started=100, timeout=20,
                  fallback="HOLD_FOR_REVIEW", policy_ref="policy-1")
    config.update(kwargs)
    return GuestShutdown((Guest("a", 3, 5), Guest("b", 4, 5)), **config)


def observe(c, identity, **kwargs):
    args = dict(host_epoch=2, request=7, guest_epoch=3 if identity == "a" else 4,
                sequence=1, sampled_at=101, ready=True, received_at=102, trusted=True)
    args.update(kwargs)
    return c.observe(identity, **args)


class GuestShutdownTests(unittest.TestCase):
    def test_all_required_and_revocation(self):
        c = coordinator()
        self.assertEqual(observe(c, "a"), "RECORDED")
        self.assertFalse(c.snapshot()["all_ready"])
        self.assertEqual(observe(c, "b"), "RECORDED")
        self.assertTrue(c.snapshot()["all_ready"])
        self.assertFalse(c.snapshot()["control_authority"])
        self.assertEqual(observe(c, "b", sequence=2, ready=False), "RECORDED")
        self.assertFalse(c.snapshot()["all_ready"])

    def test_freshness_and_timeout(self):
        c = coordinator()
        observe(c, "a")
        observe(c, "b")
        c.advance(107, trusted=True)
        self.assertEqual(c.snapshot()["guests"]["a"], "STALE")
        self.assertFalse(c.snapshot()["all_ready"])
        c.advance(120, trusted=True)
        self.assertEqual(c.snapshot()["state"], "TIMED_OUT")
        self.assertEqual(c.snapshot()["fallback"], "HOLD_FOR_REVIEW")
        self.assertEqual(observe(c, "a", sequence=2, sampled_at=120,
                                 received_at=120), "CLOSED")

    def test_wrong_scope_replay_and_clock(self):
        c = coordinator()
        self.assertEqual(observe(c, "a", request=8), "WRONG_SCOPE")
        self.assertEqual(observe(c, "a", guest_epoch=2), "WRONG_SCOPE")
        self.assertEqual(observe(c, "a", sampled_at=103), "WRONG_CLOCK")
        self.assertEqual(observe(c, "a"), "RECORDED")
        self.assertEqual(observe(c, "a", ready=False), "STALE")
        self.assertEqual(observe(c, "b", sampled_at=100, received_at=106), "EXPIRED")
        with self.assertRaises(ValueError):
            observe(c, "a", received_at=105)
        with self.assertRaises(ValueError):
            observe(c, "a", received_at=106, trusted=False)

    def test_restart_and_policy(self):
        c = coordinator()
        observe(c, "a")
        observe(c, "b")
        self.assertEqual(c.guest_restart("a", host_epoch=2, request=7,
                                        guest_epoch=4, now=103, trusted=True), "INVALIDATED")
        self.assertFalse(c.snapshot()["all_ready"])
        self.assertEqual(c.snapshot()["state"], "GUEST_RESTARTED")
        self.assertEqual(observe(c, "b", received_at=104), "CLOSED")
        with self.assertRaises(ValueError):
            coordinator(started=MAX_TICK)
        with self.assertRaises(ValueError):
            coordinator(fallback="FORCE_POWER_OFF")

if __name__ == "__main__":
    unittest.main()
