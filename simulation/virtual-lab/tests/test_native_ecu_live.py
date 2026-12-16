"""Host-only checks of WP04 live and Renode admission contracts."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import struct
import tempfile
import unittest

from engineering.simulation.native_ecu import inspect_image
from engineering.simulation.native_ecu_live import LiveECU, LiveECULab, live_profiles, command
from engineering.simulation.native_ecu_renode import RenodeECU, renode_profile


def live_config(name="one", profile="riscv-rv32"):
    p = live_profiles()[profile]
    return {"profile": profile, "cpu": p["cpu"], "board": p["board"], "memory": p["memory"],
            "ram_mib": 256 if p["isa"] == "riscv" else None,
            "functional": {"id": name, "isa": p["isa"], "memory_bytes": 4096,
                           "peripherals": {"gpio": "gpio"}}}


class LiveAdmission(unittest.TestCase):
    def test_isolation_and_ram(self):
        first, second = live_config(), live_config("two", "arm-m4")
        lab = LiveECULab([first, second])
        self.assertEqual(lab.ecu("two").observe()["state"], "CONFIGURED")
        first["ram_mib"] = 64
        with self.assertRaises(ValueError):
            LiveECU(first)
        first["memory"]["ram"][1] = 64 * 1024**2
        ecu = LiveECU(first)
        argv = command("qemu-system-riscv32", "image.elf", ecu.profile, 64, "/tmp/qmp")
        self.assertIn("64", argv)
        self.assertEqual(argv[argv.index("-nic") + 1], "none")
        with self.assertRaises(ValueError):
            ecu.resume()
        with self.assertRaises(ValueError):
            ecu.sample_ram(0, 1)
        with self.assertRaises(ValueError):
            LiveECULab([first, first])

    def test_elf64_target(self):
        p = live_profiles()["riscv-rv64"]
        base = p["memory"]["ram"][0]
        hdr = bytearray(64)
        hdr[:7] = b"\x7fELF\x02\x01\x01"
        struct.pack_into("<HHI", hdr, 16, 2, 243, 1)
        struct.pack_into("<QQ", hdr, 24, base, 64)
        struct.pack_into("<HHH", hdr, 52, 64, 56, 1)
        ph = struct.pack("<II6Q", 1, 5, 120, base, base, 4, 4, 4)
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "image.elf"
            image.write_bytes(hdr + ph + b"test")
            self.assertEqual(inspect_image(image, p, p["memory"])["entry"], base)
            with self.assertRaises(ValueError):
                inspect_image(image, live_profiles()["riscv-rv32"], p["memory"])

    def test_renode_capability_mapping(self):
        p = renode_profile()
        c = {"cpu": p["cpu"], "board": p["board"], "case": "gpio", "memory": p["memory"],
             "functional": {"id": "node", "isa": "arm", "memory_bytes": 4096,
                            "peripherals": {"button": "gpio", "dac": "dac"}},
             "port_map": {"button": "button", "dac": None}}
        self.assertEqual(RenodeECU(c).observe()["state"], "CONFIGURED")
        c["port_map"]["dac"] = "led"
        with self.assertRaises(ValueError):
            RenodeECU(c)


if __name__ == "__main__":
    unittest.main()
