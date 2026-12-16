# SPDX-License-Identifier: Apache-2.0
import socket
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.host_domain_observations import (
    NETWORK_FIELDS, _network_snapshot, _network_delta, _energy_snapshot,
    _energy_delta, measure_host_domains)


def measure(work, **kwargs):
    return measure_host_domains(work, workload_id="fixture", source_commit="a"*40,
                                configuration_sha256="b"*64, **kwargs)


class HostDomainTests(unittest.TestCase):
    def test_no_selection_and_failed_workload(self):
        def fail():
            raise RuntimeError("fixture")
        result = measure(fail)
        row = result["record"]
        self.assertEqual(row["workload_result"], "FAILED")
        self.assertEqual(row["acceptance"], "NOT RUN")
        self.assertEqual(row["observations"]["energy"]["reason"], "not allocated")
        self.assertEqual(result["record_sha256"], sha256_object(row))
        with self.assertRaises(ValueError):
            measure(lambda: None, interface="../lo")
        with self.assertRaises(ValueError):
            measure(lambda: None, energy_domain="intel-rapl:0")

    def test_network_counter_reset_and_identity(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            device = root/"test0"
            stats = device/"statistics"
            stats.mkdir(parents=True)
            (device/"ifindex").write_text("1")
            for field in NETWORK_FIELDS:
                (stats/field).write_text("10")
            before = _network_snapshot(root, "test0")
            (stats/"rx_bytes").write_text("42")
            after = _network_snapshot(root, "test0")
            self.assertEqual(_network_delta(before, after)["rx_bytes"], 32)
            (stats/"rx_bytes").write_text("9")
            with self.assertRaisesRegex(ValueError, "decreased"):
                _network_delta(before, _network_snapshot(root, "test0"))
            (device/"ifindex").write_text("2")
            with self.assertRaisesRegex(ValueError, "identity"):
                _network_delta(before, _network_snapshot(root, "test0"))

    @unittest.skipIf(sys.platform == 'win32', 'Linux sysfs path contains colon')
    def test_energy_counter_bounds(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            domain = root/"intel-rapl:0"
            domain.mkdir()
            (domain/"max_energy_range_uj").write_text("1000")
            (domain/"energy_uj").write_text("100")
            before = _energy_snapshot(root, "intel-rapl:0")
            (domain/"energy_uj").write_text("200")
            after = _energy_snapshot(root, "intel-rapl:0")
            before.update(begin_ns=0, end_ns=10)
            after.update(begin_ns=1000000000, end_ns=1000000010)
            result = _energy_delta(before, after, 500)
            self.assertEqual(result["energy_delta_uj"], 100)
            self.assertLessEqual(result["average_power_lower_uw"], 100)
            self.assertGreaterEqual(result["average_power_upper_uw"], 100)
            with self.assertRaisesRegex(ValueError, "ambiguity"):
                _energy_delta(before, after, 1000)
            with self.assertRaisesRegex(ValueError, "exceeds"):
                _energy_delta(before, after, 50)
            after["energy_uj"] = 10
            with self.assertRaisesRegex(ValueError, "decreased"):
                _energy_delta(before, after, 500)

    @unittest.skipUnless(sys.platform == "linux" and Path("/sys/class/net/lo/statistics/rx_bytes").is_file(),
                         "Linux loopback counters unavailable")
    def test_actual_loopback_observation(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 0))
            receiver.settimeout(2)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                def exchange():
                    sender.sendto(b"x"*512, receiver.getsockname())
                    self.assertEqual(receiver.recv(1024), b"x"*512)
                result = measure(exchange, interface="lo")["record"]
        self.assertEqual(result["workload_result"], "COMPLETED")
        row = result["observations"]["network"]
        self.assertEqual(row["status"], "OBSERVED")
        self.assertEqual(row["scope"], "WHOLE_INTERFACE")
        self.assertGreaterEqual(row["delta"]["rx_bytes"], 512)
        self.assertGreaterEqual(row["delta"]["tx_bytes"], 512)
        self.assertGreaterEqual(row["delta"]["rx_packets"], 1)
        self.assertEqual(result["process_attribution"], "NOT AVAILABLE")

if __name__ == "__main__":
    unittest.main()
