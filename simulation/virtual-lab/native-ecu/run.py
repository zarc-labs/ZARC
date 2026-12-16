"""Run two independently assigned QEMU ECU fixtures and repeat one after reset."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

from engineering.simulation.native_ecu import NativeECULab, profiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("campaign", "output", "arm-qemu", "riscv-qemu"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    campaign = json.loads((args.campaign / "campaign.json").read_text())
    configurations = []
    for name, profile in (("arm", "arm-m3"), ("rv", "riscv-rv32")):
        p = profiles()[profile]
        configurations.append({"profile": profile, "cpu": p["cpu"], "board": p["board"],
                               "memory": p["memory"], "functional": {
                                   "id": name, "isa": p["isa"], "memory_bytes": 4096,
                                   "peripherals": {"button": "gpio", "duty": "pwm", "adc": "adc"}},
                               "port_map": {"button": "button", "duty": "duty", "adc": None}})
    lab = NativeECULab(configurations)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, binary in (("arm", args.arm_qemu), ("rv", args.riscv_qemu)):
        ecu = lab.ecu(name)
        board = ecu.observe()["configuration"]["board"]
        record = next(row for row in campaign["runs"] if row["board"] == board)
        ecu.assign(args.campaign / record["id"], campaign["source_commit"],
                   record["record_sha256"], binary)
    arm, rv = lab.ecu("arm"), lab.ecu("rv")
    first = arm.run(args.output / "arm-first")["report"]
    if rv.observe()["state"] != "LOADED":
        raise RuntimeError("other ECU state changed")
    second = rv.run(args.output / "rv-first")["report"]
    arm.reset()
    repeated = arm.run(args.output / "arm-repeat")["report"]
    if (first["mapped_ports"] != second["mapped_ports"] or
            first["mapped_ports"] != repeated["mapped_ports"] or
            first["image"]["sha256"] != repeated["image"]["sha256"] or
            repeated["generation"] != 1 or rv.observe()["report"] != second):
        raise RuntimeError("independent ECU or reset regression")
    result = {"scope": "native fixture batch", "source_commit": campaign["source_commit"],
              "result": "PASS", "acceptance": "NOT RUN", "runs": {
                  path: hashlib.sha256((args.output / path / "native-ecu.json").read_bytes()).hexdigest()
                  for path in ("arm-first", "rv-first", "arm-repeat")}}
    (args.output / "integration.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
