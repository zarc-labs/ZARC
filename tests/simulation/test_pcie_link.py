# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.simulation.pcie_link import (
    MAX_BUFFER_BYTES, MAX_BUFFERS, Admission, BufferContract, Link, sample)


class BufferOwnershipTests(unittest.TestCase):
    """ZARC-NET-006: bounded buffer ownership and restart, peer-verifiable."""

    def contract(self, **kwargs):
        return BufferContract(owner='host', peer='accel', **kwargs)

    def test_declared_contract_ownership_and_peer_view(self):
        contract = self.contract(buffers=2, buffer_bytes=1024)
        self.assertEqual(contract.claim(0, owner='host', size=512)['decision'], 'CLAIMED')
        with self.assertRaisesRegex(ValueError, 'BUFFER_NOT_FREE'):
            contract.claim(0, owner='host', size=512)
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_PARTY'):
            contract.claim(1, owner='third-party', size=512)
        with self.assertRaisesRegex(ValueError, 'BUFFER_SIZE'):
            contract.claim(1, owner='host', size=1025)
        with self.assertRaisesRegex(ValueError, 'BUFFER_SIZE'):
            contract.claim(1, owner='host', size=0)
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_BUFFER'):
            contract.claim(2, owner='host', size=512)
        self.assertEqual(contract.transfer(0, from_owner='host', to_owner='accel')['holder'], 'accel')
        self.assertEqual(contract.transfers, 1)
        with self.assertRaisesRegex(ValueError, 'NOT_OWNER'):
            contract.transfer(0, from_owner='host', to_owner='accel')
        self.assertEqual(contract.release(0, owner='accel')['bytes'], 512)
        with self.assertRaisesRegex(ValueError, 'NOT_OWNER'):
            contract.release(0, owner='accel')
        view = contract.peer_view()
        self.assertEqual(view['schema'], 'zarc.pcie-buffer-contract/1')
        self.assertEqual((view['owner'], view['peer'], view['epoch'], view['restarts']),
                         ('host', 'accel', 0, 0))
        self.assertEqual(view['ledger'][0], {'state': 'FREE', 'holder': None, 'bytes': 0,
                                             'since_epoch': 0})
        self.assertEqual(view['authority'], 'CALLER_DECLARED_NOT_AUTHENTICATED')
        self.assertFalse(view['execution_authority'])
        self.assertEqual(view['acceptance'], 'NOT RUN')
        self.assertEqual(len(view['limitations']), 2)
        view['ledger'][0]['state'] = 'HELD'
        self.assertEqual(contract.peer_view()['ledger'][0]['state'], 'FREE')

    def test_restart_invalidates_ownership_and_refuses_stale_epoch(self):
        contract = self.contract()
        contract.claim(0, owner='host', size=64)
        contract.claim(1, owner='accel', size=64)
        with self.assertRaisesRegex(ValueError, 'restart refused'):
            contract.restart(approved=False)
        self.assertEqual(contract.epoch, 0)
        result = contract.restart(approved=True)
        self.assertEqual((result['decision'], result['epoch'], result['restarts'],
                          result['released_buffers']), ('RESTARTED', 1, 1, 2))
        self.assertFalse(result['execution_authority'])
        self.assertEqual(result['acceptance'], 'NOT RUN')
        self.assertTrue(all(slot['state'] == 'FREE' and slot['holder'] is None
                            for slot in contract.peer_view()['ledger'].values()))
        with self.assertRaisesRegex(ValueError, 'STALE_EPOCH'):
            contract.claim(0, owner='host', size=64, epoch=0)
        self.assertEqual(contract.claim(0, owner='host', size=64, epoch=1)['decision'], 'CLAIMED')
        self.assertEqual(contract.peer_view()['epoch'], 1)

    def test_contract_bounds_and_independent_peer_required(self):
        base = {'owner': 'host', 'peer': 'accel'}
        for changes in ({'peer': 'host'}, {'owner': ''}, {'owner': 'a' * 33}, {'owner': None},
                        {'buffers': 0}, {'buffers': MAX_BUFFERS + 1}, {'buffers': True},
                        {'buffer_bytes': 0}, {'buffer_bytes': MAX_BUFFER_BYTES + 1},
                        {'buffer_bytes': 1.5}):
            kwargs = {**base, **changes}
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                BufferContract(**kwargs)
        minimal = BufferContract(owner='host', peer='accel', buffers=1, buffer_bytes=1)
        with self.assertRaisesRegex(ValueError, 'BUFFER_SIZE'):
            minimal.claim(0, owner='host', size=2)
        self.assertEqual(minimal.claim(0, owner='accel', size=1)['decision'], 'CLAIMED')
        with self.assertRaisesRegex(ValueError, 'BUFFER_NOT_FREE'):
            minimal.claim(0, owner='accel', size=1)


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
