# SPDX-License-Identifier: Apache-2.0
"""Execute the full frozen portable corpus through the native consumer."""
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

from engineering.integration.oaif_corpus import native_contract_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print each case result")
    args = parser.parse_args(argv)
    try:
        report = native_contract_report()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Native contract verification failed: {error}\n")
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else
          f"{report['status']}: {report['passed']}/{report['total']} portable cases; {report['scope']}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
