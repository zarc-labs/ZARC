# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.communication_session import CommunicationSession, Link, LIMITS


class CommunicationSessionTests(unittest.TestCase):
    def session(self):
        session = CommunicationSession((Link("a", "canfd", ("sensor", "body"), 2, 2),
                                        Link("b", "lin", ("body", "lamp"))))
        session.start()
        return session

    def test_profile_bounds(self):
        for protocol, size in LIMITS.items():
            with self.subTest(protocol=protocol):
                session = CommunicationSession((Link("bus", protocol, ("a", "b")),))
                session.start()
                session.send("bus", "a", "b", bytes(size))
                with self.assertRaises(ValueError):
                    session.send("bus", "a", "b", bytes(size + 1))
                self.assertEqual(len(session.step()), 1)

    def test_order_and_backpressure(self):
        session = self.session()
        session.send("b", "body", "lamp", b"1")
        session.send("a", "sensor", "body", b"2")
        session.send("a", "sensor", "body", b"3")
        with self.assertRaises(ValueError):
            session.send("a", "sensor", "body", b"4")
        self.assertEqual([x["sequence"] for x in session.step()], [1, 2, 3])
        self.assertEqual(session.observe()["links"]["a"]["rejected_full"], 1)

    def test_link_loss_is_local(self):
        session = self.session()
        session.send("a", "sensor", "body", b"1")
        session.step()
        session.send("a", "sensor", "body", b"2")
        session.send("b", "body", "lamp", b"3")
        session.set_link("a", False)
        self.assertEqual(session.observe()["links"]["a"]["latest"], [])
        with self.assertRaises(ValueError):
            session.send("a", "sensor", "body", b"4")
        self.assertEqual([x["link"] for x in session.step()], ["b"])
        session.set_link("a", True)
        session.send("a", "sensor", "body", b"5")
        self.assertEqual(session.step()[0]["epoch"], 2)
        self.assertEqual(session.observe()["links"]["a"]["invalidated"], 1)

    def test_expiry(self):
        session = self.session()
        session.send("a", "sensor", "body", b"1")
        self.assertEqual(session.step(3), [])
        self.assertEqual(session.observe()["links"]["a"]["expired"], 1)
        session.send("a", "sensor", "body", b"2")
        self.assertEqual(len(session.step(2)), 1)
        session.step()
        self.assertEqual(session.observe()["links"]["a"]["latest"], [])

    def test_invalid_configuration_and_authority(self):
        for link in (Link("x", "unsupported", ("a", "b")), Link("x", "can", ("a", "a")),
                     Link("x", "can", ("a", "b"), True)):
            with self.assertRaises(ValueError):
                CommunicationSession((link,))
        session = self.session()
        for sender, receiver, payload in (("unknown", "body", b"1"), ("body", "body", b"1"),
                                          ("sensor", "body", b""), ("sensor", "body", "1")):
            with self.assertRaises(ValueError):
                session.send("a", sender, receiver, payload)
        with self.assertRaises(ValueError):
            session.step(True)

    def test_stop_and_snapshot_isolation(self):
        session = self.session()
        session.send("a", "sensor", "body", b"1")
        session.step()
        snapshot = session.observe()
        snapshot["links"]["a"]["latest"].clear()
        self.assertEqual(len(session.observe()["links"]["a"]["latest"]), 1)
        session.stop()
        with self.assertRaises(ValueError):
            session.step()
        session.start()
        self.assertEqual(session.observe()["links"]["a"]["latest"], [])
        self.assertEqual(session.observe()["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
