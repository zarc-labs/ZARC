# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.simulation.pcie_link import Admission, Link, sample


class PCIEtests(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'Linux sysfs path contains colon')
    def test_read_only_and_loss(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            device = root / '0000:01:00.0'
            device.mkdir()
            (device / 'current_link_speed').write_text('8.0 GT/s PCIe\n')
            (device / 'current_link_width').write_text('4\n')
            self.assertEqual(sample(device.name, root=root), Link(3, 4))
            a = Admission(3, 4)
            self.assertFalse(a.observe(sample(device.name, root=root)))
            self.assertEqual(a.recover(approved=True), 1)
            (device / 'current_link_width').unlink()
            self.assertFalse(a.observe(sample(device.name, root=root)))
            with self.assertRaises(ValueError):
                a.recover(approved=True)
            self.assertFalse(a.observe(Link(4, 4)))
            self.assertEqual(a.recover(approved=True), 2)
            with self.assertRaises(ValueError):
                sample('../other', root=root)

if __name__ == "__main__":
    unittest.main()
