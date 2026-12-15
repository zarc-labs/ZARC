"""Exercise the Renode ECU adapter using a previously built exact case image."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from engineering.simulation.native_ecu_scenario import validate_scenario

from engineering.simulation.native_ecu_renode import RenodeECU, renode_profile
from engineering.simulation.qemu_native_evidence import file_identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "image", "runner", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--case", choices=renode_profile()["cases"], required=True)
    parser.add_argument("--toolchain", required=True)
    parser.add_argument("--scenario", type=Path, help="JSON step array, io-control only")
    args = parser.parse_args()
    p = renode_profile()
    channels = p["cases"][args.case]
    c = {"cpu": p["cpu"], "board": p["board"], "case": args.case, "memory": p["memory"],
         "functional": {"id": "renode-" + args.case, "isa": "arm", "memory_bytes": 4096,
                        "peripherals": channels},
         "port_map": {name: name for name in channels}}
    if args.scenario is not None:
        file_identity(args.scenario, 65536)
        c["scenario"] = validate_scenario(json.loads(args.scenario.read_text(encoding="utf-8")))
    ecu = RenodeECU(c)
    runner = args.runner.resolve()
    models = {path: file_identity(runner.parent / path, 128 * 1024**2)[0]
              for path in ("platforms/cpus/stm32h743.repl", "platforms/cpus/stm32h7.repl")}
    metadata = {"source_commit": args.commit, "image_sha256": file_identity(args.image, 128 * 1024**2)[0],
                "runner_sha256": file_identity(runner, 128 * 1024**2)[0],
                "models": models, "toolchain": args.toolchain, "board": p["board"], "cpu": p["cpu"],
                "case": args.case}
    ecu.assign(args.image, args.source, runner, metadata)
    if ecu.run(args.output)["state"] != "COMPLETED":
        raise RuntimeError("Renode native ECU did not complete")


if __name__ == "__main__":
    main()
