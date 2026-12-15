# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engineering.simulation.gptp_quality import ClockQuality
from engineering.simulation.linuxptp_provider import parse, poll, read_status


REPLY = """sending: GET PORT_DATA_SET
  001122.3344.556677-1 seq 0 RESPONSE MANAGEMENT PORT_DATA_SET
    portState SLAVE
sending: GET TIME_STATUS_NP
  001122.3344.556677-0 seq 1 RESPONSE MANAGEMENT TIME_STATUS_NP
    master_offset -10
    ingress_time 100
    gmPresent true
    gmIdentity 010203.0405.060708
"""


class LinuxPTPTests(unittest.TestCase):
    def test_parser(self):
        sample = parse(REPLY)
        self.assertEqual((sample.grandmaster, sample.offset_ns, sample.ingress_time,
                          sample.follower), ('0102030405060708', -10, 100, True))
        self.assertFalse(parse(REPLY.replace('SLAVE', 'MASTER')).follower)
        self.assertFalse(parse(REPLY.replace('gmPresent true', 'gmPresent false')).follower)
        for text in (REPLY + REPLY, REPLY.replace('ingress_time 100', ''),
                     REPLY.replace('master_offset -10', 'master_offset NaN')):
            with self.assertRaises(ValueError):
                parse(text)

    def test_measurement_age_and_loss(self):
        clock = ClockQuality(100, 50)
        args = dict(socket_path='/fixture/pmc', domain=0, transport_specific=1,
                    uncertainty_ns=5, measurement_age_ns=80)
        with patch('engineering.simulation.linuxptp_provider.read_status', return_value=parse(REPLY)):
            self.assertEqual(poll(clock, tick=100, **args).state, 'SYNCHRONIZED')
            self.assertEqual(clock.status(119).state, 'SYNCHRONIZED')
            self.assertEqual(clock.status(120).state, 'UNAVAILABLE')
            self.assertEqual(poll(clock, tick=121, **args).epoch, 2)
        with patch('engineering.simulation.linuxptp_provider.read_status', side_effect=TimeoutError()):
            self.assertEqual(poll(clock, tick=122, **args).state, 'UNAVAILABLE')
        self.assertEqual(poll(clock, tick=123, **(args | {'uncertainty_ns': None})).state, 'UNAVAILABLE')

    @unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'Unix socket required')
    def test_fixed_read_only_management_command(self):
        with TemporaryDirectory() as root, socket.socket(socket.AF_UNIX) as daemon:
            path = str(Path(root) / 'ptp')
            daemon.bind(path)
            with patch('engineering.simulation.linuxptp_provider.shutil.which', return_value='/usr/bin/pmc'), patch(
                    'engineering.simulation.linuxptp_provider.subprocess.run',
                    return_value=SimpleNamespace(stdout=REPLY)) as run:
                self.assertTrue(read_status(path, domain=0, transport_specific=1).follower)
                command = run.call_args.args[0]
                self.assertEqual(command[-2:], ['GET PORT_DATA_SET', 'GET TIME_STATUS_NP'])
                self.assertIn(path, command)
                self.assertEqual(run.call_args.kwargs['timeout'], 3)

if __name__ == "__main__":
    unittest.main()
