# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from pathlib import Path
from run import command, initial_disk, verify, pattern, MARKERS


class RunnerTests(unittest.TestCase):
    def test_isolated_command(self):
        argv = command(Path('/qemu'), Path('/Image'), Path('/initramfs'), Path('/scratch,raw'), Path('/usb,raw'))
        self.assertEqual(argv[argv.index('-nic') + 1], 'none')
        self.assertEqual(argv[argv.index('-machine') + 1], 'virt-9.2')
        self.assertEqual([json.loads(argv[i+1])['file']['filename'] for i, a in enumerate(argv) if a == '-blockdev'], ['/scratch,raw', '/usb,raw'])
        self.assertIn('virtio-blk-pci,drive=scratch', argv)
        self.assertIn('usb-storage,bus=xhci.0,drive=usb-scratch', argv)
        self.assertIn('virtio-gpu-pci', argv)
        self.assertEqual(argv[argv.index('-accel')+1], 'tcg')
        kvm=command(Path('/qemu'),Path('/Image'),Path('/initramfs'),Path('/scratch'),Path('/usb'),'kvm')
        self.assertEqual(kvm[kvm.index('-accel')+1],'kvm')
        self.assertEqual(kvm[kvm.index('-cpu')+1],'host')
        with self.assertRaises(ValueError):
            command(Path('/qemu'),Path('/Image'),Path('/initramfs'),Path('/scratch'),Path('/usb'),'auto')

    def test_oracle(self):
        disk = bytearray(initial_disk(0x5a))
        usb = bytearray(initial_disk(0x33))
        disk[4096:4608] = pattern(0xa5)
        usb[4096:4608] = pattern(0xcc)
        log = b'\n'.join(MARKERS)
        verify(log, disk, usb)
        for bad in (b'', log + b'\nZARC-LINUX FAIL', log + b'\nZARC-LINUX PASS', b'\n'.join(reversed(MARKERS))):
            with self.assertRaises(ValueError):
                verify(bad, disk, usb)
        for bad_disk, bad_usb in ((initial_disk(0x5a), usb), (disk, initial_disk(0x33)), (usb, disk)):
            with self.assertRaises(ValueError):
                verify(log, bad_disk, bad_usb)
        disk[1024] = 1
        with self.assertRaises(ValueError):
            verify(log, disk, usb)


if __name__ == '__main__':
    unittest.main()
