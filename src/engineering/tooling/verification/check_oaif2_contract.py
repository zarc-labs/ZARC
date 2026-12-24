# SPDX-License-Identifier: Apache-2.0
"""Recompute the pinned OAIF 2.0.0 candidate digests with ZARC's own semantic core.

Read-only against the pinned authority: refuses on any digest divergence, on any
artifact that cannot be hash-verified, and on an absent pin, so an unreachable
candidate never reports as a passing run. No network, no install, no admission.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Support the documented direct script invocation and the canonical module route.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from engineering.oaif2.crosscheck import PASS, crosscheck, render  # late import: the path is prepared above


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", help="candidate checkout to read pinned content from")
    parser.add_argument("--cache", help="revision-keyed authority cache directory")
    parser.add_argument("--fetch", action="store_true",
                        help="fetch the pinned revision with git when no local source verifies")
    parser.add_argument("--text", action="store_true", help="render the report instead of JSON")
    args = parser.parse_args(argv)
    report = crosscheck(root=args.root, cache=args.cache, fetch=args.fetch)
    print(render(report) if args.text else json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
