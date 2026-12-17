# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import unittest
from pathlib import Path


def _load_local(name):
    """Import the sibling module next to this test, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and the
    sys.modules cache, so under a repository-wide pytest collection it can
    pick up a different simulation directory's ``run.py``. Deriving the path
    from ``__file__`` keeps the import deterministic whether this file is run
    as a script, discovered by unittest, or collected from the repository root.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_linux_virt_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
command, initial_disk, verify, pattern, MARKERS = (
    run.command, run.initial_disk, run.verify, run.pattern, run.MARKERS)


class RunnerTests(unittest.TestCase):
    def test_isolated_command(self):
        scratch, usb = Path('/scratch,raw'), Path('/usb,raw')
        argv = command(Path('/qemu'), Path('/Image'), Path('/initramfs'), scratch, usb)
        self.assertEqual(argv[argv.index('-nic') + 1], 'none')
        self.assertEqual(argv[argv.index('-machine') + 1], 'virt-9.2')
        # The two -blockdev arguments must carry exactly the disk paths handed
        # in. command() renders them with str(), which uses the host separator,
        # so compare against the same Path objects instead of a POSIX spelling
        # that Windows reparses to '\\scratch,raw'. On Linux str(Path(s)) == s,
        # so this stays the original literal-equality check there.
        filenames = [json.loads(argv[i+1])['file']['filename'] for i, a in enumerate(argv) if a == '-blockdev']
        self.assertEqual(filenames, [str(scratch), str(usb)])
        self.assertEqual([Path(name) for name in filenames], [scratch, usb])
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
