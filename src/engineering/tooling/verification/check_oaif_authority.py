# SPDX-License-Identifier: Apache-2.0
"""Verify the frozen OAIF release authority and exact packaged schemas."""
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

from engineering.integration.oaif_admission import OAIF_RELEASE, load_pinned_schemas, SCHEMA_DIGESTS
from engineering.integration.oaif_native import ContractValueError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)
    try:
        schemas = load_pinned_schemas()
    except (OSError, ContractValueError) as error:
        parser.exit(1, f"Native authority verification failed: {error}\n")
    report = {"status": "PASS", "release": OAIF_RELEASE.version, "commit": OAIF_RELEASE.commit,
              "tree": OAIF_RELEASE.tree,
              "schemas": {name: {"format": schema["properties"]["format"]["const"],
                                 "sha256": SCHEMA_DIGESTS[name]} for name, schema in schemas.items()},
              "scope": "exact frozen schema authority only; no product acceptance"}
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else
          f"PASS: OAIF {OAIF_RELEASE.version} at {OAIF_RELEASE.commit}, {len(schemas)} verified schemas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
