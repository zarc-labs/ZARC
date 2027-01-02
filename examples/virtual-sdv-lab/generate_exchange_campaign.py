# SPDX-License-Identifier: Apache-2.0
"""Write a local offline reference exchange campaign report as JSON."""
import argparse
import json
import sys

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import canonical_bytes
from engineering.local_exchange.virtual_engineering_exchange_campaign import run_reference_exchange_campaign


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-revision", required=True, help="Caller-supplied ZARC revision label")
    args = parser.parse_args()
    schemas = {key: json.loads(SCHEMA_BYTES[key]) for key in
               ("measurement-document", "semantic-library", "timing")}
    report, _ = run_reference_exchange_campaign(args.source_revision, schemas)
    sys.stdout.buffer.write(canonical_bytes(report) + b"\n")
    return 1 if report["counts"]["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
