"""Inspect retained Genesis central guest UART without inventing native observations."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROLES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")
MAX_CAPTURE = 32 * 1024 * 1024
MAX_LINE = 4096
MAX_ROUNDS = 3600
PREFIX = "ZARC-GENESIS-HPC "
READY = PREFIX + "READY zones=5"
SAMPLE = re.compile(PREFIX + r"SAMPLE seq=([1-9][0-9]{0,9}) zone=([1-5]) value=([01])")
UNAVAILABLE = re.compile(PREFIX + r"UNAVAILABLE seq=([1-9][0-9]{0,9}) zone=([1-5])")
ACK = re.compile(PREFIX + r"(ACK|NO_ACK) seq=([1-9][0-9]{0,9}) zone=([1-5]) led=([01])")
ROUND = re.compile(PREFIX + r"ROUND seq=([1-9][0-9]{0,9}) complete=([01]) warning=([01])")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def inspect(raw, expected_sha256):
    """Check capture integrity and round completeness, not producer authenticity."""
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_CAPTURE, f"capture is {len(raw) if isinstance(raw, bytes) else type(raw).__name__} bytes against the {MAX_CAPTURE} bound: capture size; expected bytes of 1..{MAX_CAPTURE}")
    need(isinstance(expected_sha256, str) and re.fullmatch(r"[a-f0-9]{64}", expected_sha256)
         and hashlib.sha256(raw).hexdigest() == expected_sha256, f"capture pin {expected_sha256!r}: capture digest mismatch; expected the 64-hex sha256 of exactly these capture bytes")
    ready = False
    samples, acknowledgements, rounds = {}, {}, []
    next_sequence = 1
    for line in raw.splitlines():
        need(len(line) <= MAX_LINE, "capture line exceeds bound")
        if not line.startswith(PREFIX.encode("ascii")):
            continue
        text = line.decode("ascii")
        if text == READY:
            need(not ready and not rounds, "duplicate central boot marker")
            ready = True
            continue
        need(ready, "observation before central boot marker")
        match = SAMPLE.fullmatch(text)
        unavailable = UNAVAILABLE.fullmatch(text) if match is None else None
        if match is not None or unavailable is not None:
            row = match or unavailable
            sequence, zone = int(row[1]), int(row[2])
            need(sequence == next_sequence and not acknowledgements and zone not in samples,
                 "out-of-order or duplicate zone sample")
            samples[zone] = int(match[3]) if match is not None else None
            continue
        match = ACK.fullmatch(text)
        if match is not None:
            sequence, zone, command = int(match[2]), int(match[3]), int(match[4])
            need(sequence == next_sequence and len(samples) == 5
                 and zone in samples and samples[zone] is not None and zone not in acknowledgements,
                 "unexpected or duplicate acknowledgement")
            complete = all(value is not None for value in samples.values())
            warning = complete and bool(samples[1] or samples[2])
            expected = int(warning) if zone == 5 else samples[zone]
            need(command == (expected if complete else 0), "command contradicted declared bench logic")
            acknowledgements[zone] = {"command": command, "acknowledged": match[1] == "ACK"}
            continue
        match = ROUND.fullmatch(text)
        need(match is not None, f"capture line {line[:80]!r}: unrecognized Genesis observation; expected a READY, zone sample, acknowledgement or round-summary record the producer emits")
        sequence, complete, warning = map(int, match.groups())
        need(sequence == next_sequence and len(samples) == 5, f"round sequence {sequence} observed {len(samples)} of 5 zone samples: incomplete round; expected sequence {next_sequence} with a sample for every zone")
        need(set(acknowledgements) == {zone for zone, value in samples.items() if value is not None},
             f"round {sequence} acknowledged zones {sorted(acknowledgements)} against the zones holding a sample: missing acknowledgement disposition; expected one LED acknowledgement per zone that reported a button value")
        actual_complete = all(value is not None for value in samples.values())
        need(complete == int(actual_complete)
             and warning == int(actual_complete and bool(samples[1] or samples[2])),
             "round summary contradicted samples")
        need(len(rounds) < MAX_ROUNDS, "capture round limit exceeded")
        rounds.append({
            "sequence": sequence, "all_zones_observed": bool(complete), "warning": bool(warning),
            "zones": [
                {"id": role, "button": samples[zone], "quality": "valid" if samples[zone] is not None else "unavailable",
                 "led": acknowledgements.get(zone)}
                for zone, role in enumerate(ROLES, 1)
            ],
        })
        next_sequence += 1
        samples, acknowledgements = {}, {}
    need(ready, "central boot marker absent")
    return {
        "schema": "zarc.genesis-native-capture/1", "capture_sha256": expected_sha256,
        "rounds": rounds, "completed_rounds": len(rounds),
        "trailing_round_incomplete": bool(samples or acknowledgements),
        "observed_scope": "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK",
        "producer_authenticity": "NOT_ESTABLISHED",
        "clock_order": "SEQUENCE_ONLY", "acceptance": "NOT RUN",
    }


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
    parser.add_argument("--warning-contract-sha256")
    parser.add_argument("--specification-dir", type=Path)
    parser.add_argument("--verifier-dir", type=Path)
    parser.add_argument("--interpreter", type=Path)
    args = parser.parse_args()
    projection = (args.warning_contract_sha256, args.specification_dir,
                  args.verifier_dir, args.interpreter)
    if any(projection) and not all(projection):
        parser.error("warning projection requires contract pin and all verifier paths")
    try:
        need(args.capture.is_file() and not args.capture.is_symlink(), f"capture path {args.capture}: regular capture required; expected an existing regular file that is not a symlink")
        with args.capture.open("rb") as stream:
            raw = stream.read(MAX_CAPTURE+1)
        if args.warning_contract_sha256:
            from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
            environment = CandidateEnvironment(args.specification_dir, args.verifier_dir,
                                               args.interpreter)
            result = project_warning(raw, args.sha256, environment.admit_genesis(),
                                     args.warning_contract_sha256)
        else:
            result = inspect(raw, args.sha256)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, OSError) as exc:
        print("Genesis native capture refused: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
