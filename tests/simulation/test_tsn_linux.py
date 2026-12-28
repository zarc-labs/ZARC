# SPDX-License-Identifier: Apache-2.0
import json
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from engineering.simulation.tsn_gate import Entry, GateSchedule
from engineering.simulation.tsn_linux import verify, observe


def fixture():
    schedule = GateSchedule((Entry(1, 1000000), Entry(2, 1000000)),
                            classes=2, base_ns=0, rate_bps=10**9)
    priority = (0, 1) + (0,) * 14
    queues = ((0, 1), (1, 1))
    return schedule, priority, queues


class LinuxTsnTests(unittest.TestCase):
    def test_exact_schedule_and_read_only_command(self):
        schedule, priority, queues = fixture()
        options = dict(tc=2, map=list(priority), queues=[dict(offset=0, count=1), dict(offset=1, count=1)],
                       clockid='TAI', flags='0x0', base_time=0, cycle_time=2000000,
                       schedule=[dict(index=0, cmd='S', gatemask='0x1', interval=1000000),
                                 dict(index=1, cmd='S', gatemask='0x2', interval=1000000)])
        raw = json.dumps([dict(kind='taprio', root=True, options=options)])
        self.assertTrue(verify(raw, schedule, priority, queues))
        with patch('engineering.simulation.tsn_linux.shutil.which', return_value='/usr/sbin/tc'), patch(
                'engineering.simulation.tsn_linux.subprocess.run',
                return_value=SimpleNamespace(stdout=raw)) as run:
            self.assertTrue(observe('zarc-tsn0', schedule, priority, queues))
            self.assertEqual(run.call_args.args[0],
                             ['/usr/sbin/tc', '-j', '-d', 'qdisc', 'show', 'dev', 'zarc-tsn0'])
        for change in (dict(clockid='MONOTONIC'), dict(cycle_time=1), dict(admin={}),
                       dict(flags='0x2'), dict(map=[0] * 16)):
            self.assertFalse(verify(json.dumps([dict(kind='taprio', root=True, options=options | change)]),
                                    schedule, priority, queues))
        self.assertFalse(verify('[]', schedule, priority, queues))
        with self.assertRaises(ValueError):
            verify(raw.replace('"tc": 2', '"tc": 1, "tc": 2'), schedule, priority, queues)

    def test_native_taprio_readback(self):
        if os.environ.get('ZARC_REQUIRE_TAPRIO') != '1':
            self.skipTest('dedicated isolated TAPRIO fixture required')
        schedule, priority, queues = fixture()
        self.assertTrue(observe('zarc-tsn0', schedule, priority, queues))
        self.assertFalse(observe('zarc-tsn-miss', schedule, priority, queues))

if __name__ == "__main__":
    unittest.main()
