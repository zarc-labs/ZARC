# SPDX-License-Identifier: Apache-2.0
"""CLI over `engineering.integration.oaif.authority` for the pinned OAIF release.

Answers one question and answers it from installed package data: which OAIF is this build
against, and do the bytes agree? Prints the record identity, the per-path verification state,
the read-dialect ceilings and the authorization dispositions, and exits nonzero unless every
pinned path verified and the authorization block agrees with the pinned upstream gate text.

`--json` emits the whole report. This is the consumer-side counterpart to
`oaif6_vendor.py --check`, which re-derives the record from the upstream commit; this tool reads
the committed record and re-hashes what it describes.

It replaces `check_oaif2_pin`, which resolved a 2.0.0 candidate pin through a sibling checkout,
an optional `git fetch` and a revision-keyed cache. None of those exist here: there is one record
and the corpus beside it.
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

from engineering.integration.oaif.crosscheck import PASS, authority_report, render_authority


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)
    report = authority_report()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(render_authority(report))
    return 0 if report["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
