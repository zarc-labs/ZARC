# SPDX-License-Identifier: Apache-2.0
"""Write the fictional reference lab JSON bundle to standard output."""
import argparse
import json
import sys

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.virtual_engineering_lab import export_lab_bundle, reference_lab


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-revision", required=True, help="Caller-supplied ZARC revision label")
    args = parser.parse_args()
    schemas = {key: json.loads(SCHEMA_BYTES[key]) for key in
               ("measurement-document", "semantic-library", "timing")}
    sys.stdout.buffer.write(export_lab_bundle(reference_lab(args.source_revision, schemas), schemas) + b"\n")


if __name__ == "__main__":
    main()
