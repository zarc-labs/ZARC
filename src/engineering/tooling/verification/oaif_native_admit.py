# SPDX-License-Identifier: Apache-2.0
"""ZARC native OAIF document admission command; no execution or approval."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from engineering.integration.oaif_admission import admit_bytes, OAIF_RELEASE, ContractValueError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--contract-directory", type=Path, help="override with exact frozen schema bytes")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--timing", type=Path)
    options = parser.parse_args()
    try:
        raw = options.document.read_bytes()
        result = admit_bytes(raw, options.contract_directory,
                             library_bytes=options.library.read_bytes() if options.library else None,
                             timing_bytes=options.timing.read_bytes() if options.timing else None)
    except (OSError, ContractValueError) as error:
        parser.exit(2, f"Native admission unavailable: {error}\n")
    print(json.dumps({"release": OAIF_RELEASE.version, "commit": OAIF_RELEASE.commit,
                      "sourceSha256": sha256(raw).hexdigest(), "outcome": result,
                      "scope": "document admission only; no product acceptance"}, sort_keys=True))
    return 0 if result == "ADMIT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
