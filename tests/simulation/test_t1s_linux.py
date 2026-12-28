# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from engineering.simulation.t1s_linux import Allocation, Config, parse_config, parse_status, poll, read


def reply(interface, node, count='2', status='on'):
    role = 'coordinator' if node == 0 else 'follower'
    cfg = (f'PLCA settings for {interface}:\n\tEnabled: Yes\n'
           f'\tlocal node ID: {node} ({role})\n\tNode count: {count}\n'
           '\tTO timer: 32 BT\n\tBurst count: 0 (disabled)\n\tBurst timer: 0 BT\n')
    return cfg, f'PLCA status of {interface}:\n\tStatus: {status}\n'


class LinuxPlcaTests(unittest.TestCase):
    def test_selected_configuration_and_fixed_management_reads(self):
        cfg, status = reply('eth-test', 0)
        self.assertEqual(parse_config(cfg, 'eth-test'), Config(0, True, 2, 32, 0))
        self.assertTrue(parse_status(status, 'eth-test'))
        follower, _ = reply('eth-test', 1, '255 (ignored)')
        self.assertIsNone(parse_config(follower, 'eth-test').count)
        with self.assertRaises(ValueError):
            parse_config(cfg.replace('Enabled: Yes', 'Enabled: not supported'), 'eth-test')
        with self.assertRaises(ValueError):
            parse_status(status, 'other')
        with patch('engineering.simulation.t1s_linux.shutil.which', return_value='/usr/sbin/ethtool'), patch(
                'engineering.simulation.t1s_linux.subprocess.run',
                side_effect=[SimpleNamespace(stdout=s) for s in (cfg, status, cfg)]) as run:
            self.assertEqual(read('eth-test'), (Config(0, True, 2, 32, 0), True))
            self.assertEqual([x.args[0][1] for x in run.call_args_list],
                             ['--get-plca-cfg', '--get-plca-status', '--get-plca-cfg'])

    def test_segment_refusal(self):
        allocation = (Allocation('eth-a', 0), Allocation('eth-b', 1))
        coordinator = Config(0, True, 2, 32, 0)
        follower = Config(1, True, None, 32, 0)
        with patch('engineering.simulation.t1s_linux.read',
                   side_effect=[(coordinator, True), (follower, True), (coordinator, True)]):
            self.assertEqual(poll(allocation, to_timer=32), {0: 'AVAILABLE', 1: 'AVAILABLE'})
        with patch('engineering.simulation.t1s_linux.read',
                   side_effect=[(coordinator, True), (follower, False), (coordinator, True)]):
            self.assertEqual(poll(allocation, to_timer=32), {0: 'AVAILABLE', 1: 'UNAVAILABLE'})
        with patch('engineering.simulation.t1s_linux.read',
                   side_effect=[(Config(0, True, 3, 32, 0), True), (follower, True)]):
            self.assertEqual(poll(allocation, to_timer=32), {0: 'UNAVAILABLE', 1: 'UNAVAILABLE'})
        with patch('engineering.simulation.t1s_linux.read',
                   side_effect=[(coordinator, True), (follower, True), (coordinator, False)]):
            self.assertEqual(poll(allocation, to_timer=32), {0: 'UNAVAILABLE', 1: 'UNAVAILABLE'})
        with self.assertRaises(ValueError):
            poll((allocation[0], allocation[0]), to_timer=32)

if __name__ == "__main__":
    unittest.main()
