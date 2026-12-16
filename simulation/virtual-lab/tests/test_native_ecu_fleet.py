"""Host-only mixed native fleet and peripheral observation mapping tests."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from engineering.simulation.native_ecu_fleet import NativeECUFleet, provider_profiles
from engineering.simulation.native_ecu_renode import _case_samples


def functional(name, isa, ports):
    return {"id": name, "isa": isa, "memory_bytes": 4096, "peripherals": ports}


class MixedFleet(unittest.TestCase):
    def test_inventory(self):
        profiles = provider_profiles()
        q = profiles["qemu-live"]["riscv-rv32"]
        r = profiles["renode-case"]["stm32h743"]
        first = {"provider": "qemu-live", "configuration": {"profile": "riscv-rv32",
                 "cpu": q["cpu"], "board": q["board"], "memory": q["memory"], "ram_mib": 256,
                 "functional": functional("rv", "riscv", {"adc": "adc"})}}
        second = {"provider": "renode-case", "configuration": {"cpu": r["cpu"], "board": r["board"],
                  "memory": r["memory"], "case": "dac",
                  "functional": functional("m7", "arm", {"voltage": "dac"}),
                  "port_map": {"voltage": "dac1"}}}
        with NativeECUFleet([first, second]) as fleet:
            result = fleet.observe()
            self.assertEqual(result["ecus"]["m7"]["state"], "CONFIGURED")
            self.assertEqual(result["ecus"]["rv"]["ports"]["adc"]["status"], "UNAVAILABLE")
            with self.assertRaises(ValueError):
                fleet.run_batches(["rv"], "/unused")
        with self.assertRaises(ValueError):
            NativeECUFleet([first, first])

    def test_dac_and_gpio_native_sample_mapping(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "build/matrix-evidence"
            folder.mkdir(parents=True)
            file = folder / "dac-observed.tsv"
            file.write_text("0\t0\n1\t2048\n2\t4095\n")
            row = _case_samples("dac", root)["dac1"]
            self.assertEqual(row["raw_codes"], [0, 2048, 4095])
            self.assertEqual(row["samples"], [0, 32776, 65535])
            file.write_text("0\t0\n1\t2048\n2\t4000\n")
            with self.assertRaises(ValueError):
                _case_samples("dac", root)
            (folder / "gpio-observed.tsv").write_text("0\t0\t0\n1\t1\t1\n2\t0\t0\n")
            self.assertEqual(_case_samples("gpio", root)["led"]["samples"], [0, 1, 0])
            report = root / "robot_output.xml"
            report.write_text("<robot><suite><test status='PASS'/></suite></robot>\n")
            robot = ("robot_output.xml", sha256(report.read_bytes()).hexdigest())
            self.assertIsNone(_case_samples("pwm-duty", root, robot)["pwm-led"]["samples"])
            with self.assertRaises(ValueError):
                _case_samples("pwm-duty", root)
            with self.assertRaises(ValueError):
                _case_samples("adc-voltage", root)
            (folder / "adc-observed.tsv").write_text("0\t0\n1\t32768\n2\t65535\n")
            self.assertEqual(_case_samples("adc-voltage", root)["adc15"]["samples"],
                             [0, 32768, 65535])
            (folder / "adc-observed.tsv").write_text("0\t0\n1\t32768\n2\t65000\n")
            with self.assertRaises(ValueError):
                _case_samples("adc-voltage", root)


if __name__ == "__main__":
    unittest.main()
