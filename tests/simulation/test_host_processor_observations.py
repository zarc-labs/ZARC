# SPDX-License-Identifier: Apache-2.0
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation import host_processor_observations as p


def measure(work, **kwargs):
    return p.measure_host_processors(work, workload_id="fixture", source_commit="a"*40,
                                     configuration_sha256="b"*64, **kwargs)


def burn_cpu():
    # Process CPU clocks are accounted per scheduler tick on some hosts, so a
    # C-level sum can finish between two updates and read back as exactly 0.
    total = 0
    for value in range(4_000_000):
        total = (total + value * value) & 0xFFFFFFFF
    return total


class HostProcessorTests(unittest.TestCase):
    def test_exact_core_accounting_no_guest_double_count(self):
        with TemporaryDirectory() as folder:
            f = Path(folder) / "stat"
            f.write_bytes(b"cpu0 10 2 3 100 1 4 5 6 8 1\ncpu1 10 2 3 100 1 4 5 6 8 1\n")
            with patch.object(p, "PROC_STAT", f):
                a = p._cpu_snapshot((0,))[0]
                f.write_bytes(b"cpu0 12 3 5 104 2 5 6 7 9 2\n")
                b = p._cpu_snapshot((0,))[0]
            self.assertEqual(p._cpu_delta(a,b)["total_ticks"], 13)
            self.assertEqual(p._cpu_delta(a,b)["active_ticks"], 7)
            b["iowait"] = 0
            with self.assertRaisesRegex(ValueError, "decreased"):
                p._cpu_delta(a,b)
            with self.assertRaisesRegex(ValueError, "missing"):
                p._cpu_delta(a,None)

    def test_actual_thread_and_process_clocks(self):
        r = measure(burn_cpu)["record"]
        self.assertGreater(r["process_cpu_ns"], 0)
        if hasattr(time, "thread_time_ns"):
            self.assertGreater(r["calling_thread_cpu_ns"], 0)
        self.assertEqual(r["target_attribution"], "NOT AVAILABLE")
        self.assertEqual(r["acceptance"], "NOT RUN")

    @unittest.skipUnless(sys.platform == "linux" and Path("/proc/stat").is_file(), "Linux counters unavailable")
    def test_actual_selected_core(self):
        # TIMING-DEPENDENT: the kernel accounts CPU time on scheduler ticks, so the
        # workload below must really span accounting ticks; no fake clock can make
        # /proc/stat advance. This is the suite's subject, not an artifact of it.
        # Wait across accounting ticks; a quiet or unavailable core must
        # still remain explicitly unavailable, never be represented as 0%.
        result = measure(lambda: time.sleep(0.06), cores=[0])
        self.assertEqual(result["record_sha256"], sha256_object(result["record"]))
        row = result["record"]["cores"][0]
        if row["status"] == "OBSERVED":
            self.assertGreater(row["delta"]["total_ticks"], 0)
            self.assertLessEqual(row["delta"]["active_ticks"], row["delta"]["total_ticks"])
        else:
            self.assertIsNone(row["delta"])
            self.assertTrue(row["reason"])

    def test_lossless_clock_encoding_and_workload_outcome(self):
        for origin in (0, (1 << 53) - 3, 1 << 53, (1 << 64) - 6):
            with self.subTest(origin=origin):
                clocks = list(range(origin, origin + 6))
                calls = []
                with patch.object(p.time, "monotonic_ns", side_effect=clocks):
                    result = measure(lambda: calls.append("executed"))
                r = result["record"]
                self.assertEqual(calls, ["executed"])
                self.assertEqual(r["schema"], "zarc.host-processor-observations/2")
                self.assertEqual(r["clock_status"], "OBSERVED")
                self.assertIsNone(r["clock_reason"])
                self.assertEqual(r["workload_result"], "COMPLETED")
                self.assertEqual(r["before_window_ns"] + r["workload_window_ns"] + r["after_window_ns"],
                                 list(map(str, clocks)))
                self.assertEqual(result["record_sha256"], sha256_object(r))

    def test_discontinuous_clock_retains_failed_workload(self):
        def fail():
            raise RuntimeError("fixture")
        with patch.object(p.time, "monotonic_ns", side_effect=[10, 11, 12, 9, 14, 15]), \
                patch.object(p, "_cpu_snapshot", return_value={0: dict.fromkeys(p.CPU_FIELDS, 1)}), \
                patch.object(p, "_thermal_snapshot", return_value={"type": "fixture", "temperature_millicelsius": 42}), \
                patch.object(p.sys, "platform", "linux"):
            r = measure(fail, cores=[0], thermal_zones=[0])["record"]
        self.assertEqual(r["workload_result"], "FAILED")
        self.assertEqual(r["workload_error"], "RuntimeError")
        self.assertEqual(r["clock_status"], "UNAVAILABLE")
        self.assertTrue(r["clock_reason"])
        self.assertEqual(r["workload_window_ns"], [None, None])
        self.assertEqual(r["cores"][0]["status"], "UNAVAILABLE")
        self.assertIsNone(r["cores"][0]["delta"])
        self.assertEqual(r["thermal_zones"][0]["status"], "UNAVAILABLE")

    def test_invalid_cpu_duration_retains_completed_workload(self):
        with patch.object(p.time, "process_time_ns", side_effect=[10, 9]):
            r = measure(lambda: None)["record"]
        self.assertEqual(r["workload_result"], "COMPLETED")
        self.assertIsNone(r["process_cpu_ns"])
        self.assertTrue(r["process_cpu_reason"])

    def test_thermal_reading_and_invalid_selection(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            zone = root / "thermal_zone0"
            zone.mkdir()
            (zone / "type").write_text("fixture\n")
            (zone / "temp").write_text("42000\n")
            with patch.object(p, "THERMAL_ROOT", root):
                self.assertEqual(p._thermal_snapshot(0)["temperature_millicelsius"], 42000)
                (zone / "temp").write_text("nan")
                with self.assertRaises(ValueError):
                    p._thermal_snapshot(0)
        for kwargs in ({"cores": [0,0]}, {"cores": [-1]}, {"thermal_zones": [4096]}, {"cores": [True]}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                measure(lambda: None, **kwargs)


if __name__ == "__main__":
    unittest.main()
