"""Record actual candidate execution artifacts after the Robot suite passes."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import shutil
from pathlib import Path
from engineering.local_exchange.serialization import sha256_file, write_json
from engineering.simulation.provider import ROLES, VARIANTS

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("commit")
    parser.add_argument("renode", type=Path)
    args = parser.parse_args()
    root = Path("build/vehicle-evidence")
    model = args.renode / "platforms/cpus"
    # Renode 1.17.1 aggregates the native Robot report at the working
    # directory root (confirmed by the CI Output: line).
    result = Path("robot_output.xml")
    if result.is_symlink() or not result.is_file():
        raise ValueError("native Robot report missing at repository root")
    shutil.copyfile(result, root / "robot.xml")
    (root / "elfs").mkdir()
    (root / "models").mkdir()
    for role in ROLES:
        shutil.copyfile(Path("build/vehicle") / role / "zephyr/zephyr.elf",
                        root / "elfs" / f"{role}.elf")
    for name, path in {"board":Path("simulation/renode/nucleo_h743zi.repl"),
                       "soc":model/"stm32h743.repl", "common":model/"stm32h7.repl"}.items():
        shutil.copyfile(path, root / "models" / f"{name}.repl")
    write_json(root / "provenance.json", {
        "source_commit": args.commit, "variant": args.variant,
        "renode_version": "1.17.1", "zephyr_version": "4.2.0", "sdk_version": "0.17.2",
        "models": {"board": sha256_file(Path("simulation/renode/nucleo_h743zi.repl")),
                   "soc": sha256_file(model / "stm32h743.repl"),
                   "common": sha256_file(model / "stm32h7.repl")},
        "elfs": {r: sha256_file(Path("build/vehicle") / r / "zephyr/zephyr.elf") for r in ROLES},
        "scenario_sha256": sha256_file(Path("simulation/vehicle/scenario.json")),
        "workspace_sha256": sha256_file(root / "west-checkouts.tsv"),
        "robot_sha256": sha256_file(root / "robot.xml"),
    })

if __name__ == "__main__":
    main()
