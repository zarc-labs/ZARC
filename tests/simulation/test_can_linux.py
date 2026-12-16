# SPDX-License-Identifier: Apache-2.0
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engineering.simulation.can_linux import Allocation, Sample, Provider, parse, read


def reply(state='ERROR-ACTIVE', index=4, bitrate=500000, dbitrate=2000000):
    return json.dumps([dict(ifname='can-test', ifindex=index, flags=['UP'], mtu=72,
        linkinfo=dict(info_kind='can', info_data=dict(state=state, ctrlmode=['FD'],
        bittiming=dict(bitrate=bitrate), data_bittiming=dict(bitrate=dbitrate))))])


class CanLinuxTests(unittest.TestCase):
    def test_controller_state_recovery_and_bitrate(self):
        a = Allocation('can-test', 500000, 2000000)
        self.assertEqual(parse(reply(), a), Sample(4, 'ERROR-ACTIVE', True))
        self.assertFalse(parse(reply(dbitrate=1000000), a).compatible)
        self.assertFalse(parse(reply(bitrate=250000), a).compatible)
        self.assertFalse(parse(reply().replace('"FD"', '"FD", "LOOPBACK"'), a).compatible)
        with self.assertRaises(ValueError):
            parse(reply().replace('"can"', '"vcan"'), a)
        p = Provider(a)
        with patch('engineering.simulation.can_linux.read', side_effect=[
                Sample(4, 'ERROR-ACTIVE', True), Sample(4, 'ERROR-ACTIVE', True),
                Sample(4, 'BUS-OFF', True), Sample(4, 'ERROR-ACTIVE', True),
                Sample(5, 'ERROR-ACTIVE', True), Sample(5, 'ERROR-ACTIVE', True),
                OSError('removed')]):
            self.assertFalse(p.poll(0).available)
            self.assertEqual(p.recover(1, approved=True).generation, 1)
            self.assertFalse(p.poll(2).available)
            self.assertEqual(p.recover(3, approved=True).generation, 2)
            self.assertFalse(p.poll(4).available)
            self.assertEqual(p.recover(5, approved=True).generation, 3)
            self.assertFalse(p.poll(6).available)
        with self.assertRaises(ValueError):
            p.poll(6)

    def test_read_only_command(self):
        a = Allocation('can-test', 500000, 2000000)
        with patch('engineering.simulation.can_linux.shutil.which', return_value='/usr/sbin/ip'), patch(
                'engineering.simulation.can_linux.subprocess.run',
                return_value=SimpleNamespace(stdout=reply())) as run:
            self.assertTrue(read(a).compatible)
            self.assertEqual(run.call_args.args[0],
                ['/usr/sbin/ip', '-details', '-json', 'link', 'show', 'dev', 'can-test'])
        with self.assertRaises(ValueError):
            Allocation('../bad', 500000)

if __name__ == "__main__":
    unittest.main()
