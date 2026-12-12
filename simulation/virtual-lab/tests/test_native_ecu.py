"""WP04 host regression tests; synthetic ELF does not establish native execution."""
# SPDX-License-Identifier: MIT
import copy
from pathlib import Path
import struct
import tempfile
import unittest

from engineering.simulation.native_ecu import NativeECULab, NativeECU, profiles, inspect_image, _runtime_stack


def configuration(name="arm", profile="arm-m3"):
    p = profiles()[profile]
    return {"profile": profile, "cpu": p["cpu"], "board": p["board"],
            "memory": p["memory"], "functional": {"id": name, "isa": p["isa"],
            "memory_bytes": 4096, "peripherals": {"input": "gpio", "output": "pwm",
                                                  "voltage": "adc"}},
            "port_map": {"input": "button", "output": "duty", "voltage": None}}


class NativeECUTests(unittest.TestCase):
    def test_inventory_and_mapping(self):
        arm, rv = configuration(), configuration("rv", "riscv-rv32")
        lab = NativeECULab([arm, rv])
        self.assertEqual(lab.ecu("arm").observe()["state"], "CONFIGURED")
        snapshot = lab.observe()
        snapshot["rv"]["configuration"]["cpu"] = "changed"
        self.assertEqual(lab.ecu("rv").observe()["configuration"]["cpu"], "rv32")
        with self.assertRaises(ValueError):
            NativeECULab([arm, arm])
        with self.assertRaises(ValueError):
            lab.ecu("arm").reset()

    def test_bad_configuration(self):
        for key, value in (("cpu", "cortex-m7"), ("board", "qemu_riscv32"),
                           ("memory", {"ram": [0, 10]}),
                           ("port_map", {"input": "duty", "output": None, "voltage": None})):
            c = configuration()
            c[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                NativeECU(c)

    def test_memory_and_elf(self):
        for profile in ("arm-m3", "riscv-rv32"):
            p = profiles()[profile]
            base = next(iter(p["memory"].values()))[0]
            hdr = bytearray(52)
            hdr[:7] = b"\x7fELF\x01\x01\x01"
            struct.pack_into("<HHI", hdr, 16, 2, p["elf_machine"], 1)
            struct.pack_into("<II", hdr, 24, base, 52)
            struct.pack_into("<HHH", hdr, 40, 52, 32, 1)
            with tempfile.TemporaryDirectory() as temp:
                image = Path(temp) / "fixture.elf"
                segment = struct.pack("<8I", 1, 84, base, base, 4, 4, 5, 4)
                image.write_bytes(hdr + segment + b"test")
                self.assertEqual(inspect_image(image, p, p["memory"])["runtime_usage"], "NOT MEASURED")
                image.write_bytes(hdr + struct.pack("<8I", 1, 84, base, base, 4,
                                  0xffffffff, 5, 4) + b"test")
                with self.assertRaises(ValueError):
                    inspect_image(image, p, p["memory"])

    def test_runtime_observation(self):
        self.assertEqual(_runtime_stack(b"ZARC-QEMU STACK UNUSED 200\n")["value_bytes"], 200)
        unavailable = _runtime_stack(b"ZARC-QEMU STACK UNAVAILABLE -22\n")
        self.assertIsNone(unavailable["value_bytes"])
        self.assertEqual(unavailable["status"], "UNAVAILABLE")

    def test_failed_assignment_does_not_load(self):
        ecu = NativeECU(configuration())
        with self.assertRaises(ValueError):
            ecu.assign("/nonexistent", "a" * 40, "b" * 64, "/nonexistent")
        self.assertEqual(ecu.observe()["state"], "CONFIGURED")
        with self.assertRaises(ValueError):
            ecu.run("/nonexistent")


if __name__ == "__main__":
    unittest.main()
