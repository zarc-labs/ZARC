# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.mailbox_transport import Mailbox, Message


class MailboxTests(unittest.TestCase):
    def test_ownership_capacity_and_restart(self):
        m = Mailbox(capacity=1, max_bytes=4)
        epoch, p, c = m.handles()
        self.assertEqual(m.send(p, epoch, b'ab'), 'QUEUED')
        self.assertEqual(m.send(p, epoch, b'cd'), 'BUSY')
        with self.assertRaises(ValueError):
            m.receive(p, epoch)
        self.assertEqual(m.receive(c, epoch), Message(1, 1, b'ab'))
        self.assertEqual(m.send(p, epoch, b'cd'), 'QUEUED')
        self.assertEqual(m.restart(), 2)
        with self.assertRaises(ValueError):
            m.receive(c, epoch)
        epoch, p2, c2 = m.handles()
        self.assertIsNone(m.receive(c2, epoch))
        with self.assertRaises(ValueError):
            m.send(p, epoch, b'x')
        self.assertEqual(m.send(p2, epoch, b'x'), 'QUEUED')
        self.assertEqual(m.receive(c2, epoch), Message(2, 1, b'x'))
        with self.assertRaises(ValueError):
            m.send(p2, epoch, b'12345')

if __name__ == "__main__":
    unittest.main()
