# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.derivative_lifecycle import project_lifecycle
from engineering.local_exchange.serialization import sha256_object

A, B, ORIGINAL = "a"*64, "b"*64, "c"*64


def event(action, package, tick, *, previous=None, target=None, expires=20, actor="reviewer"):
    return dict(schema="zarc.derivative-lifecycle/1", event=action, package=package,
                original=ORIGINAL, actor=actor, tick=tick, expires=expires,
                previous=previous, target=target, rationale="scope decision")


def project(rows, now=10, head=None):
    return project_lifecycle(rows, now=now,
                             expected_head=head or sha256_object(rows[-1]),
                             authorized_actors=frozenset({"reviewer"}))


class DerivativeLifecycleTests(unittest.TestCase):
    def test_supersession_and_withdrawal(self):
        first = event("APPROVE", A, 1)
        second = event("SUPERSEDE", B, 2, previous=sha256_object(first), target=A)
        report = project([first, second])
        self.assertEqual(report["current"], {ORIGINAL: B})
        self.assertFalse(report["packages"][A]["admissible"])
        self.assertEqual(report["packages"][A]["successor"], B)
        self.assertTrue(report["packages"][B]["admissible"])
        third = event("WITHDRAW", B, 3, previous=sha256_object(second), expires=None)
        report = project([first, second, third])
        self.assertFalse(report["packages"][B]["admissible"])
        self.assertEqual(report["packages"][B]["disposition_actor"], "reviewer")
        self.assertEqual(report["current"], {})

    def test_expiry_at_decision_tick(self):
        first = event("APPROVE", A, 1, expires=5)
        fresh = event("APPROVE", B, 5, previous=sha256_object(first))
        report = project([first, fresh])
        self.assertEqual(report["packages"][A]["state"], "EXPIRED")
        self.assertEqual(report["current"], {ORIGINAL: B})
        with self.assertRaises(ValueError):
            project([first, event("SUPERSEDE", B, 5,
                                  previous=sha256_object(first), target=A)])
        with self.assertRaises(ValueError):
            project([first, event("WITHDRAW", A, 5,
                                  previous=sha256_object(first), expires=None)])

    def test_expiry(self):
        first = event("APPROVE", A, 1)
        self.assertTrue(project([first], now=19)["packages"][A]["admissible"])
        report = project([first], now=20)
        self.assertEqual(report["packages"][A]["state"], "EXPIRED")
        self.assertFalse(report["packages"][A]["admissible"])

    def test_tamper_truncation_and_unauthorized(self):
        first = event("APPROVE", A, 1)
        second = event("SUPERSEDE", B, 2, previous=sha256_object(first), target=A)
        with self.assertRaises(ValueError):
            project([first], head=sha256_object(second))
        with self.assertRaises(ValueError):
            project([dict(first, rationale="changed"), second])
        with self.assertRaises(ValueError):
            project([dict(first, actor="unknown")])
        with self.assertRaises(ValueError):
            project([first, dict(second, target=B)])

    def test_no_reapproval(self):
        first = event("APPROVE", A, 1)
        second = event("WITHDRAW", A, 2, previous=sha256_object(first), expires=None)
        third = event("APPROVE", A, 3, previous=sha256_object(second))
        with self.assertRaises(ValueError):
            project([first, second, third])

if __name__ == "__main__":
    unittest.main()
