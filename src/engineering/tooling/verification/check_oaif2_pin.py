# SPDX-License-Identifier: Apache-2.0
"""Report the reachability and self-consistency of the OAIF 2.0.0 candidate pin.

Answers one question: can ZARC obtain content that hashes to the pinned digests,
and does the pin still describe a non-authorised candidate? A missing source is
reported as UNRESOLVED with the attempted sources, never as an empty pass. The
optional cache write only stores bytes that already verified.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Support the documented direct script invocation and the canonical module route.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from engineering.oaif2.authority import load_pin  # late import: the path is prepared above
from engineering.oaif2.crosscheck import PASS, authority_report  # late import: the path is prepared above


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pin", help="alternative pin record to self-validate")
    parser.add_argument("--root", help="candidate checkout to read pinned content from")
    parser.add_argument("--cache", help="revision-keyed authority cache directory")
    parser.add_argument("--fetch", action="store_true",
                        help="fetch the pinned revision with git when no local source verifies")
    parser.add_argument("--materialize", action="store_true",
                        help="write every verified artifact into the revision-keyed cache")
    args = parser.parse_args(argv)
    pin = load_pin(args.pin) if args.pin else None
    report = authority_report(pin=pin, root=args.root, cache=args.cache, fetch=args.fetch,
                              materialize=args.materialize)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
