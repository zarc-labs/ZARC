"""Validate both native vehicle captures from a local lab case."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from engineering.simulation.provider import RenodeArtifactProvider, VARIANTS, compare_replays


def replay(folder, variant):
    provider = RenodeArtifactProvider()
    first = provider.observe(folder / "a", variant)
    second = provider.observe(folder / "b", variant)
    return {
        "schema": "zarc.virtual-lab-vehicle-replay/1",
        "variant": variant,
        "environment": "SIL",
        "acceptance": "NOT RUN",
        "comparison": compare_replays(first, second),
        "captures": {"a": first, "b": second},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("variant", choices=VARIANTS)
    args = parser.parse_args()
    report = replay(args.folder, args.variant)
    (args.folder / "lab-replay.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
