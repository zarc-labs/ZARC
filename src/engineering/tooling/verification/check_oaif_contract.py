# SPDX-License-Identifier: Apache-2.0
"""CLI over `engineering.integration.oaif.crosscheck` for the pinned OAIF release.

Runs the three independent legs — re-hashed corpus bytes, structural validation of every
vendored example against the schema that ships beside it, and the interface semantics
`model.py` restates — and exits nonzero unless the report says PASS. `--json` prints the whole
report for a machine reader.

This replaces the two era-named entry points `check_oaif2_contract` and `check_oaif4_contract`,
which crosschecked a 2.0.0 pin read out of a sibling checkout and a 4.0.0 dialect directory
that the pinned release no longer contains. There is one authority now and one entry point.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
# Script route only: inside an installed wheel `REPO / "src"` names a directory that does not
# exist, and mutating the importer's sys.path at import time is forbidden by
# tests/test_tooling_catalog_reachability.py.
if not __package__ and str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif.crosscheck import PASS, crosscheck, render  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)
    report = crosscheck()
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else render(report))
    return 0 if report["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
