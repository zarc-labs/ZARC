"""Exercise two simultaneously open native QEMU sessions using existing campaign ELFs."""
# SPDX-License-Identifier: Apache-2.0
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import time

from engineering.simulation.native_ecu_live import LiveECULab, live_profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("campaign", "output", "arm-qemu", "riscv-qemu"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    campaign = json.loads((args.campaign / "campaign.json").read_text())
    configurations = []
    for name, profile in (("arm", "arm-m3"), ("rv", "riscv-rv32")):
        p = live_profiles()[profile]
        configurations.append({"profile": profile, "cpu": p["cpu"], "board": p["board"],
                               "memory": p["memory"], "ram_mib": 256 if name == "rv" else None,
                               "functional": {"id": name, "isa": p["isa"], "memory_bytes": 4096,
                                              "peripherals": {"gpio": "gpio"}}})
    lab = LiveECULab(configurations)
    args.output.mkdir(parents=True, exist_ok=False)
    with ExitStack() as stack:
        arm, rv = (stack.enter_context(lab.ecu(name)) for name in ("arm", "rv"))
        for name, ecu, binary in (("arm", arm, args.arm_qemu), ("rv", rv, args.riscv_qemu)):
            board = ecu.configuration["board"]
            record = next(row for row in campaign["runs"] if row["board"] == board)
            metadata = {"source_commit": campaign["source_commit"], "image_sha256": record["elf_sha256"],
                        "emulator_sha256": campaign["tools"][board]["sha256"], "board": board,
                        "cpu": ecu.configuration["cpu"], "toolchain": "Zephyr SDK 0.17.2"}
            ecu.assign(args.campaign / record["id"] / "build/zephyr/zephyr.elf", binary, metadata)
            ecu.open(args.output / name)
        arm.resume()
        rv.resume()
        time.sleep(.1)
        arm.pause()
        if rv.observe()["provider_status"]["running"] is not True:
            raise RuntimeError("independent native CPU did not remain running")
        for ecu in (arm, rv):
            if ecu is rv:
                ecu.pause()
            base = ecu.windows["ram"][0]
            ecu.sample_ram(base, 64)
            ecu.reset()
            ecu.sample_ram(base, 64)
        arm.resume()
        time.sleep(.1)
        arm.pause()
    if any(ecu.observe()["state"] != "CLOSED" for ecu in (arm, rv)):
        raise RuntimeError("native session cleanup or artifact verification failed")
    (args.output / "integration.json").write_text(json.dumps({
        "result": "PASS", "scope": "native QMP lifecycle and RAM sampling",
        "source_commit": campaign["source_commit"], "acceptance": "NOT RUN"}) + "\n")


if __name__ == "__main__":
    main()
