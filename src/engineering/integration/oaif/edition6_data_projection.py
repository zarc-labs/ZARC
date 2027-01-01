# SPDX-License-Identifier: Apache-2.0
"""Selected read-only ZARC projections for Genesis VSS, KUKSA and uProtocol.

The exported JSON is a ZARC interchange artifact, not a KUKSA RPC, VISS
message, uProtocol envelope, provider authentication or native transport.
Only the pinned candidate consumer owns upstream declaration admission.

``identity`` is the Z-WP08 addition: every projection names its run, source, sequence, clock, epoch,
unit, meaning, quality and provenance state, or says plainly that nobody declared one. A caller that
supplies no identity gets ``NOT_DECLARED`` printed in the record rather than a missing key, because an
absent field reads as "not applicable" to a consumer and an undeclared provenance is an unmet
obligation, not an inapplicable one.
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

#: The four provenance states Z-WP08 requires to stay distinct. They are **not** the contract's
#: ``quality`` axis: a recorded frame can carry an unavailable value, and a synthetic one is not made
#: true by ``valid``. This is deliberately a separate spelling from the peer, stream and capture routes,
#: each of which validates its own vocabulary; ``simulation/typed_observation.py`` ORIGINS
#: (``runtime``/``simulated``/``fixture``/``demo``) belongs to a different profile and is never accepted
#: here, and no token of one is honored where another is named.
PROVENANCE_STATES = ("live", "recorded", "synthetic", "unavailable")

#: Printed instead of a missing key, so an unmet obligation cannot be read as a not-applicable field.
NOT_DECLARED = "NOT_DECLARED"

#: A provenance row names a layer in the repository's own dotted-module spelling, bounded so a caller
#: cannot park a sentence in an identity field.
LAYER = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,7}")

#: The only value ``observed_on`` may take for a synthetic input. Naming a target at all would be the
#: real-hardware inference Z-WP08 rules out; this token is a refusal with a name.
NO_OBSERVED_TARGET = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"

#: The nine attributes Z-WP08 requires on a Studio-facing observation, spelled here so the projection
#: can be checked against the list it is obliged to satisfy rather than against a smaller one.
NINE = ("unit", "meaning", "quality", "source_id", "run_id", "sequence", "clock", "epoch",
        "provenance")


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


def observed_identity(stamp, member, *, run_id, provenance, source_layer, observed_on):
    """Build the nine-attribute identity block a projection must carry, or refuse to build one.

    ``stamp`` is the caller's already-validated source stamp and ``member`` is the admitted declaration
    the value was just checked against, so the identity reads its source, unit and meaning out of the
    same bytes the projection publishes instead of accepting a second, disagreeing copy. Nothing is
    defaulted: an incomplete identity is a refusal, and the only way this returns is with all nine
    attributes naming something.

    The load-bearing rule is the synthetic one. ``provenance == "synthetic"`` means the value was
    authored, so ``observed_on`` is *required* to be :data:`NO_OBSERVED_TARGET`: a synthetic value cannot
    occupy an observed slot, and no good quality code can make one read as hardware. The converse branch
    is just as load-bearing -- only a synthetic record may declare no observed target, so a caller cannot
    duck the question by passing the refusal token alongside ``live``.
    """
    require(type(run_id) is str and IDENTIFIER.fullmatch(run_id) and run_id != stamp["source"],
            f"identity.run_id {run_id!r} against the stamp source {stamp['source']!r}: invalid or"
            " duplicated identity; a run is not a source and a record must name both separately")
    require(type(provenance) is str and provenance in PROVENANCE_STATES,
            f"identity.provenance {provenance!r}: unknown provenance state; expected one of"
            f" {PROVENANCE_STATES}, never a default")
    require(provenance != "unavailable",
            "an unavailable reading cannot be projected: project() admits quality 'valid' only, so an"
            " unavailable identity would be an empty slot wearing an observation's name")
    require(type(source_layer) is str and LAYER.fullmatch(source_layer),
            f"identity.source_layer {source_layer!r}: expected a dotted module name, not a description")
    require(type(observed_on) is str and IDENTIFIER.fullmatch(observed_on),
            f"identity.observed_on {observed_on!r}: invalid observed target identity")
    if provenance == "synthetic":
        require(observed_on == NO_OBSERVED_TARGET,
                f"identity.observed_on {observed_on!r} on a synthetic provenance record: a value"
                " authored in a test names no target it was observed on, and inventing one is the"
                " real-hardware inference this mandate rules out")
    else:
        require(observed_on != NO_OBSERVED_TARGET,
                f"identity.observed_on {NO_OBSERVED_TARGET!r} against provenance {provenance!r}: only a"
                " synthetic record may declare that nothing was observed")
    block = {"unit": member["unit"], "meaning": member["meaning"], "quality": member["quality"],
             "source_id": stamp["source"], "run_id": run_id, "sequence": int(stamp["sequence"]),
             "clock": stamp["clock"], "epoch": stamp["epoch"], "provenance": provenance,
             "observed_on": observed_on, "timestamp_ns": int(stamp["timestamp_ns"])}
    for field in NINE:
        require(block.get(field) is not None,
                f"identity carries no {field}: an observation that cannot say what it is does not ship")
    return {"state": provenance,
            "configuration_axis": "DECLARED_BY_ADMITTED_CONTRACT",
            "observation_axis": ("SYNTHETIC_INPUT_NOT_AN_OBSERVED_TARGET_VALUE"
                                 if provenance == "synthetic"
                                 else "OBSERVED_EXECUTION_NOT_DECLARED_CONFIGURATION"),
            "run_id": run_id, "source_id": stamp["source"], "sequence": int(stamp["sequence"]),
            "clock": stamp["clock"], "epoch": stamp["epoch"], "unit": member["unit"],
            "meaning": member["meaning"], "quality": member["quality"],
            "provenance": provenance, "observed_on": observed_on, "source_layer": source_layer,
            "sequence_held_as_exact_integer": True,
            # Two different hedges, and neither is a permission. `synthetic` may never become hardware;
            # `live`/`recorded` are not evidenced as hardware by this repository either.
            "hardware_inference": ("NOT_PERMITTED" if provenance == "synthetic"
                                   else "NOT_SUPPORTED_BY_THIS_EVIDENCE"),
            "producer_authenticity": "NOT_ESTABLISHED"}


def undeclared_identity():
    """The fail-closed identity: a stated absence in the shape a consumer can branch on."""
    return {"state": NOT_DECLARED,
            "configuration_axis": "DECLARED_BY_ADMITTED_CONTRACT",
            "observation_axis": "PROVENANCE_NOT_DECLARED_BY_CALLER",
            "reason": "the caller supplied no identity block; this projection publishes the value it"
                      " checked and names the gap rather than inventing a run or a source",
            "attributes_missing": list(NINE),
            "hardware_inference": "NOT_PERMITTED",
            "producer_authenticity": "NOT_ESTABLISHED"}


def project(bundle, expected_bundle_sha256, target, edition, selector, reading, *, identity=None):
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
    if identity is None:
        stamp_block = undeclared_identity()
    else:
        require(type(identity) is dict
                and set(identity) == {"run_id", "provenance", "source_layer", "observed_on"},
                f"identity keys {sorted(identity) if type(identity) is dict else type(identity).__name__}:"
                " an observation identity names exactly run_id, provenance, source_layer and observed_on")
        # `member["quality"]` upstream is the declared *vocabulary*, not this reading's state, so the
        # block is handed the unit and meaning the mapping was just checked against alongside the
        # quality the reading actually carries. Passing the member record through would put a list in an
        # observation slot.
        declaration = {"unit": row["unit"], "meaning": row["meaning"],
                       "quality": reading["quality"]}
        stamp_block = observed_identity(stamp, declaration, **identity)
        require(stamp_block["unit"] == member["unit"] and stamp_block["meaning"] == member["meaning"],
                "identity unit/meaning disagrees with the admitted member declaration")
    return {"schema": "zarc.oaif6-data-projection/1", "bundle_sha256": bundle.bundle_digest,
            "contract_sha256": bundle.contract_digest, "target": target, "edition": edition,
            "selector": selector, "source_member": row["member"], "unit": row["unit"],
            "meaning": row["meaning"], "quality": "valid", "source_stamp": stamp,
            "declared_loss": loss.copy(), "data": data, "source_scalar_sha256": sha(raw),
            "scope": wire_scope, "source_authenticity": "NOT_ESTABLISHED",
            "identity": stamp_block,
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
            "unit": row["unit"], "meaning": row["meaning"], "declared_loss": list(row["loss"]),
            "write_authority": "NONE", "acceptance": "NOT RUN"}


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
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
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
