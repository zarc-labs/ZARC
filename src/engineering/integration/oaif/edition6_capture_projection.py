# SPDX-License-Identifier: Apache-2.0
"""Project retained Genesis warning reports into the OAIF 6 candidate contract."""
import argparse
import json
from pathlib import Path
import re
import sys

from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
from engineering.simulation.genesis_capture import inspect, need


def project_warning(raw, capture_sha256, bundle, contract_sha256):
    """Project complete central warning reports into the admitted Genesis event.

    The caller must obtain the bundle through CandidateEnvironment.admit_genesis.
    Capture integrity does not authenticate the producer or establish a common clock.
    No event is emitted for incomplete rounds.
    """
    need(isinstance(contract_sha256, str)
         and re.fullmatch(r"sha256:[0-9a-f]{64}", contract_sha256)
         and bundle.contract_digest == contract_sha256, "Genesis contract pin mismatch")
    member = bundle.member("warning")
    need(member.get("kind") == "event" and member.get("type") == "bool"
         and member.get("unit") == "1"
         and member.get("meaning") == "simulated-obstacle-warning",
         "Genesis warning contract mismatch")
    capture = inspect(raw, capture_sha256)
    events, refused = [], []
    for row in capture["rounds"]:
        if not row["all_zones_observed"]:
            refused.append({"sequence": row["sequence"], "reason": "INCOMPLETE_ROUND"})
            continue
        value = row["warning"]
        bundle.validate_member_value("warning", value, purpose="payload", quality="valid")
        events.append({"member": "warning", "sequence": row["sequence"],
                       "value": value, "quality": "valid"})
    return {"schema": "zarc.genesis-warning-projection/1",
            "contract_sha256": contract_sha256, "capture_sha256": capture_sha256,
            "events": events, "refused": refused,
            "producer_authenticity": "NOT_ESTABLISHED",
            "clock": "CAPTURE_SEQUENCE_ONLY", "acceptance": "NOT RUN"}



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--contract-sha256", required=True)
    parser.add_argument("--specification-dir", type=Path, required=True)
    parser.add_argument("--verifier-dir", type=Path, required=True)
    parser.add_argument("--interpreter", type=Path, required=True)
    args = parser.parse_args()
    try:
        from engineering.simulation.genesis_capture import MAX_CAPTURE
        need(args.capture.is_file() and not args.capture.is_symlink(),
             "regular capture file required")
        with args.capture.open("rb") as stream:
            raw = stream.read(MAX_CAPTURE + 1)
        bundle = CandidateEnvironment(args.specification_dir, args.verifier_dir,
                                      args.interpreter).admit_genesis()
        result = project_warning(raw, args.sha256, bundle, args.contract_sha256)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, OSError) as exc:
        print("Genesis warning projection refused: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
