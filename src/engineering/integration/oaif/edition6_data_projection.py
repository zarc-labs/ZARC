# SPDX-License-Identifier: Apache-2.0
"""Selected read-only ZARC projections for Genesis VSS, KUKSA and uProtocol.

The exported JSON is a ZARC interchange artifact, not a KUKSA RPC, VISS
message, uProtocol envelope, provider authentication or native transport.
Only the pinned candidate consumer owns upstream declaration admission.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

PIN = re.compile(r"[0-9a-f]{64}")
OAIF_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
MAX_INPUT = 256 * 1024
SPEED_TARGETS = {"VSS": "4.0", "KUKSA": "VAL v1"}
UPROTOCOL = "//example/1/1/8001"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def is_pin(value):
    return type(value) is str and PIN.fullmatch(value) is not None


def source_stamp(stamp):
    require(type(stamp) is dict and set(stamp) == {"source", "epoch", "sequence", "timestamp_ns", "clock"},
            "explicit source stamp required")
    require(all(type(stamp[key]) is str and IDENTIFIER.fullmatch(stamp[key])
                for key in ("source", "epoch", "clock")), "invalid source stamp identity")
    for key in ("sequence", "timestamp_ns"):
        require(type(stamp[key]) is str and re.fullmatch(r"0|[1-9][0-9]{0,18}", stamp[key])
                and int(stamp[key]) < 2**63, "invalid source sequence or timestamp")
    require(int(stamp["sequence"]) > 0, "source sequence must be positive")
    return dict(stamp)


def exact_float32(value):
    """Refuse extra rounding when a caller hands us a non-representable value."""
    require(type(value) in (int, float) and not isinstance(value, bool)
            and (value.bit_length() <= 128 if type(value) is int else math.isfinite(value)),
            "finite binary32 value required")
    try:
        packed = struct.pack("<f", value)
    except (OverflowError, struct.error) as error:
        raise ValueError("outside binary32 storage") from error
    actual, = struct.unpack("<f", packed)
    require(math.isfinite(actual) and actual == value, "conversion would lose precision")
    return actual


def project(bundle, expected_bundle_sha256, target, edition, selector, reading):
    require(type(expected_bundle_sha256) is str and OAIF_DIGEST.fullmatch(expected_bundle_sha256)
            and bundle.bundle_digest == expected_bundle_sha256,
            f"expected_bundle_sha256 {expected_bundle_sha256!r} vs bundle.digest {bundle.bundle_digest}: "
            "bundle identity mismatch; expected a sha256:-prefixed digest equal to the admitted bundle digest")
    require(type(reading) is dict and set(reading) == {"value", "quality", "source_stamp", "acknowledged_losses"},
            f"reading keys {sorted(reading) if type(reading) is dict else type(reading).__name__}: invalid observation fields; expected exactly value, quality, source_stamp and acknowledged_losses")
    stamp = source_stamp(reading["source_stamp"])
    require(reading["quality"] == "valid", "stale, invalid or unavailable data cannot be exported as a valid value")
    row = bundle.mapping(target, edition, selector)
    member = bundle.member(row["member"])
    require(row["unit"] == member["unit"] and row["meaning"] == member["meaning"]
            and set(row["mandatory"]) <= {"meaning", "unit"}, "mapping exceeds selected data profile")
    loss = reading["acknowledged_losses"]
    require(type(loss) is list and loss == row["loss"] and not set(loss) & set(row["mandatory"]),
            "explicit declared loss acknowledgment required")
    if target in SPEED_TARGETS:
        require(edition == SPEED_TARGETS[target] and selector == "Vehicle.Speed"
                and row["member"] == "speed" and row["datatype"] == "float"
                and member["type"] == "float32" and member["kind"] == "property"
                and member["access"] == "read" and member["unit"] == "km/h"
                and member["meaning"] == "vehicle-ground-speed" and loss == ["authorization"],
                f"target {target!r} edition {edition!r} selector {selector!r} row.member {row['member']!r}: unsupported signal projection; expected a SPEED_TARGETS edition, Vehicle.Speed, member speed as a read float32 property in km/h with the declared authorization loss")
        actual = exact_float32(reading["value"])
        raw = bundle.encode_scalar(row["member"], actual, purpose="read", quality="valid")
        require(raw == struct.pack("<f", actual), "nonmatching scalar wire profile")
        data = {"path": "Vehicle.Speed", "datatype": "float", "value": actual}
        wire_scope = "VSS_KUKSA_VALUE_PROJECTION_NOT_RPC"
    elif target == "uProtocol":
        require(edition == "1.0" and selector == UPROTOCOL and row["member"] == "warning"
                and row["datatype"] == member["type"] == "bool" and member["kind"] == "event"
                and member["unit"] == "1" and member["meaning"] == "simulated-obstacle-warning"
                and loss == ["delivery"] and type(reading["value"]) is bool, f"selector {selector!r} edition {edition!r} reading.value {reading.get('value')!r}: unsupported event projection; expected edition 1.0 on the uProtocol selector as a bool warning event with the declared delivery loss")
        actual = reading["value"]
        raw = bundle.encode_scalar(row["member"], actual, purpose="payload", quality="valid")
        require(raw == bytes([int(actual)]), f"encoded event payload {raw!r}: nonmatching event payload; expected the single byte {bytes([int(actual)])!r} of the bool warning value")
        data = {"uri": UPROTOCOL, "datatype": "bool", "value": actual, "payload_hex": raw.hex()}
        wire_scope = "UPROTOCOL_SELECTOR_AND_PAYLOAD_PROJECTION_NOT_ENVELOPE"
    else:
        raise ValueError("unsupported data projection target")
    return {"schema": "zarc.oaif6-data-projection/1", "bundle_sha256": bundle.bundle_digest,
            "contract_sha256": bundle.contract_digest, "target": target, "edition": edition,
            "selector": selector, "source_member": row["member"], "unit": row["unit"],
            "meaning": row["meaning"], "quality": "valid", "source_stamp": stamp,
            "declared_loss": loss.copy(), "data": data, "source_scalar_sha256": sha(raw),
            "scope": wire_scope, "source_authenticity": "NOT_ESTABLISHED",
            "delivery": "NOT RUN", "acceptance": "NOT RUN"}


def reverse_lookup(bundle, expected_bundle_sha256, target, edition, selector):
    """Metadata lookup only; no external value may become a write or authority."""
    require(type(expected_bundle_sha256) is str and OAIF_DIGEST.fullmatch(expected_bundle_sha256)
            and bundle.bundle_digest == expected_bundle_sha256,
            f"expected_bundle_sha256 {expected_bundle_sha256!r} vs bundle.digest {bundle.bundle_digest}: "
            "bundle identity mismatch; expected a sha256:-prefixed digest equal to the admitted bundle digest")
    require(target in SPEED_TARGETS and edition == SPEED_TARGETS[target] and selector == "Vehicle.Speed",
            f"target {target!r} edition {edition!r} selector {selector!r}: inverse lookup unsupported; expected a SPEED_TARGETS target with its pinned edition and the Vehicle.Speed selector")
    row = bundle.mapping(target, edition, selector, inverse=True)
    require(row["member"] == "speed" and row["unit"] == "km/h"
            and row["meaning"] == "vehicle-ground-speed" and row["loss"] == ["authorization"],
            f"inverse row member {row['member']} unit {row['unit']} meaning {row['meaning']} loss {row['loss']}: unrecognized inverse metadata; expected speed, km/h, vehicle-ground-speed and the authorization loss")
    return {"schema": "zarc.oaif6-reverse-metadata/1", "bundle_sha256": expected_bundle_sha256,
            "target": target, "edition": edition, "selector": selector, "member": row["member"],
            "unit": row["unit"], "meaning": row["meaning"], "write_authority": "NONE",
            "acceptance": "NOT RUN"}


def compare_peer(projection, expected_projection_sha256, peer_bytes, peer_sha256):
    """Compare supplied peer observation to projected value; no authority promotion.

    The caller must pass the exact encoded projection bytes, not a reconstructed
    object, and an independently retained peer observation identity.
    """
    require(type(projection) is bytes and 0 < len(projection) <= MAX_INPUT
            and is_pin(expected_projection_sha256) and sha(projection) == expected_projection_sha256,
            f"projection is {len(projection) if type(projection) is bytes else type(projection).__name__} bytes against pin {expected_projection_sha256!r}: projection identity mismatch; expected bytes of 1..{MAX_INPUT} whose sha256 equals the pin")
    require(type(peer_bytes) is bytes and 0 < len(peer_bytes) <= MAX_INPUT
            and is_pin(peer_sha256) and sha(peer_bytes) == peer_sha256, "peer observation identity mismatch")
    expected = json.loads(projection.decode("utf-8"), object_pairs_hook=unique)
    peer = json.loads(peer_bytes.decode("utf-8"), object_pairs_hook=unique)
    require(type(expected) is dict and expected.get("schema") == "zarc.oaif6-data-projection/1"
            and expected.get("acceptance") == "NOT RUN" and expected.get("delivery") == "NOT RUN",
            f"projection.schema {expected.get('schema')!r} acceptance {expected.get('acceptance')!r} delivery {expected.get('delivery')!r}: unsupported projection; expected zarc.oaif6-data-projection/1 with acceptance and delivery NOT RUN")
    require(type(peer) is dict and set(peer) == {"target", "edition", "selector", "value"}
            and all(peer[k] == expected[k] for k in ("target", "edition", "selector")), f"peer keys {sorted(peer) if type(peer) is dict else type(peer).__name__} against the projection target/edition/selector: peer scope mismatch; expected target, edition, selector and value describing the same projection")
    actual, wanted = peer["value"], expected["data"]["value"]
    if expected["target"] in SPEED_TARGETS:
        actual = exact_float32(actual)
        wanted = exact_float32(wanted)
    else:
        require(expected["target"] == "uProtocol" and type(actual) is bool and type(wanted) is bool,
                "unexpected peer datatype")
    return {"schema": "zarc.oaif6-peer-value-comparison/1", "projection_sha256": expected_projection_sha256,
            "peer_sha256": peer_sha256, "verdict": "MATCH" if type(actual) is type(wanted) and actual == wanted else "MISMATCH",
            "observed": actual, "expected": wanted, "scope": "SUPPLIED_PEER_VALUE_COMPARISON_ONLY",
            "independent_peer": "NOT_ESTABLISHED", "acceptance": "NOT RUN"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON object member {key!r}: duplicate JSON member; expected each key once per object")
        result[key] = value
    return result


def read(path, pin):
    require(path.is_file() and not path.is_symlink() and is_pin(pin), "regular pinned input required")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT + 1)
    require(0 < len(raw) <= MAX_INPUT and sha(raw) == pin, f"file bytes {len(raw)} against pin {pin!r}: input identity mismatch; expected 1..{MAX_INPUT} bytes whose sha256 equals the 64-hex pin")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("specification-dir", "verifier-dir", "interpreter", "bundle", "reading"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("bundle-sha256", "reading-sha256", "target", "edition", "selector"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
        bundle = CandidateEnvironment(args.specification_dir, args.verifier_dir, args.interpreter).admit_file(args.bundle)
        raw = read(args.reading, args.reading_sha256)
        reading = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        result = project(bundle, args.bundle_sha256, args.target, args.edition, args.selector, reading)
        result["reading_sha256"] = args.reading_sha256
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, ImportError) as error:
        print("OAIF data projection refused: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
