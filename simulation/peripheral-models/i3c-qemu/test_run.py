# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from run import MARKERS, VECTORS, command, guest_command, verify


class HostTests(unittest.TestCase):
    def test_isolation(self):
        args = command(Path('/qemu'), Path('/image'))
        self.assertIn('-snapshot', args)
        self.assertEqual(args[args.index('-nic') + 1], 'none')
        self.assertEqual(args[args.index('-net') + 1], 'none')
        self.assertIn('mock-i3c-target,bus=dw.i3c.5,pid=0xab9078563412', args)
        with self.assertRaises(ValueError):
            command(Path('/qemu'), Path('/image,other'))

    def test_oracle(self):
        good = ('\r\n'.join(MARKERS) + '\r\n').encode()
        verify(good)
        for bad in (b'', good[:-1], good + b'ZARC-I3C FAIL\n', good + b'ZARC-I3C PASS\n',
                    ('\n'.join(reversed(MARKERS)) + '\n').encode(), guest_command().encode() + b'\n'):
            with self.assertRaises(ValueError):
                verify(bad)

    def test_guest_command(self):
        cmd = guest_command()
        for vector in VECTORS:
            self.assertIn(','.join('0x' + x for x in vector.split()), cmd)
        self.assertIn('! i3ctransfer', cmd)
        self.assertNotIn('ZARC-I3C PASS', cmd)


if __name__ == '__main__':
    unittest.main()
