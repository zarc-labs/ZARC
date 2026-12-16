# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.simulation.ethernet_linux import Provider, sample


class EthernetLinuxTests(unittest.TestCase):
    def test_interface_loss_replacement_and_recovery(self):
        with TemporaryDirectory() as root:
            directory = Path(root) / 'eth-test'
            directory.mkdir()
            def put(key, value):
                (directory / key).write_text(value + '\n', encoding='ascii')
            for key, value in (('ifindex', '4'), ('carrier', '1'), ('speed', '1000'), ('duplex', 'full')):
                put(key, value)
            p = Provider('eth-test', '1000BASE-T1', root=root)
            self.assertFalse(p.poll())
            self.assertEqual(p.recover(approved=True), 1)
            self.assertTrue(p.poll())
            put('ifindex', '5')
            self.assertFalse(p.poll())
            self.assertEqual(p.recover(approved=True), 2)
            put('carrier', '0')
            self.assertFalse(p.poll())
            with self.assertRaises(ValueError):
                p.recover(approved=True)
            put('carrier', '1')
            put('speed', '100')
            self.assertFalse(p.poll())
            put('speed', '1000')
            self.assertEqual(p.recover(approved=True), 3)
            (directory / 'ifindex').unlink()
            self.assertFalse(p.poll())
            with self.assertRaises(ValueError):
                p.recover(approved=True)
            with self.assertRaises(ValueError):
                sample('../other', '1000BASE-T1', root=root)

if __name__ == "__main__":
    unittest.main()
