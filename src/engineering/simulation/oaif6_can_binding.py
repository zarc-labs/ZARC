# SPDX-License-Identifier: Apache-2.0
"""Selected ZARC OAIF 6 unsigned CAN/CAN FD projection and virtual bus exercise.

The contract candidate is separately admitted by edition6_candidate (#1731).
This module implements a ZARC binding subset, not a normative OAIF wire rule,
full CAN conformance, authorization, physical timing, or runtime cutover.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import socket
from struct import Struct
import sys

from .communication_socketcan import CLASSIC, FD, FD_LENGTHS, CAN_SFF_DATA_MASK, INTERFACE, virtual_interface
from .can_platform import probe_socket, require as can_require

PIN = re.compile(r"sha256:[0-9a-f]{64}")
SELECTOR = re.compile(r"([0-9]{1,4}):([0-9]{1,3}):([0-9]{1,2})")
TYPES = {8: "uint8", 16: "uint16", 32: "uint32", 64: "uint64"}
MAX_FIELDS = 128
MAX_INPUT = 256 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def parse_selector(selector, fd):
    require(type(selector) is str and type(fd) is bool, f"parse_selector selector is {type(selector).__name__} and fd is {type(fd).__name__}: invalid frame selector; expected a str bus:frame:id selector and a bool fd flag")
    match = SELECTOR.fullmatch(selector)
    require(match is not None, f"frame selector {selector!r}: invalid frame selector; expected bus:frame:id as three decimal numbers")
    identifier, start, width = map(int, match.groups())
    require(identifier <= 0x7ff and width in TYPES and start + width <= (512 if fd else 64),
            "unsupported standard-ID unsigned signal layout")
    return identifier, start, width


def pack_fields(fields, *, fd, length):
    """Pack unsigned little-endian bit fields with explicitly zero unused bits."""
    require(type(fd) is bool and type(length) is int
            and length in (FD_LENGTHS if fd else range(9)) and length > 0,
            f"pack_fields length={length!r} with fd={fd!r}: unsupported frame length; expected a positive int from {FD_LENGTHS if fd else range(9)}")
    require(type(fields) in (tuple, list) and 1 <= len(fields) <= MAX_FIELDS, "bounded frame fields required")
    mask = payload = 0
    identifier = None
    for field in fields:
        require(type(field) is dict and set(field) == {"selector", "value"}, f"fields[] entry is {type(field).__name__}: invalid field; expected an object with exactly the keys selector and value")
        frame, start, width = parse_selector(field["selector"], fd)
        if identifier is None:
            identifier = frame
        require(frame == identifier and start + width <= length * 8, "field outside selected frame")
        value = field["value"]
        require(type(value) is int and 0 <= value < 2**width, f"fields[] value {value!r} for the {width}-bit signal at start {start}: unsigned field overflow; expected an int in 0..{2**width - 1}")
        used = ((1 << width) - 1) << start
        require(not mask & used, f"fields[] bits {start}..{start + width - 1} of frame {identifier}: overlapping frame fields; expected the bit ranges of one frame to be disjoint")
        mask |= used
        payload |= value << start
    return identifier, payload.to_bytes(length, "little"), mask.to_bytes(length, "little")


def project(bundle, expected_bundle_sha256, target, edition, readings, length):
    """Only explicit forward mappings; never infer a reverse CAN mapping."""
    require(type(expected_bundle_sha256) is str and PIN.fullmatch(expected_bundle_sha256)
            and bundle.bundle_digest == expected_bundle_sha256, f"expected_bundle_sha256 {expected_bundle_sha256!r} vs bundle.digest {bundle.bundle_digest}: bundle identity mismatch; expected a 64-hex pin equal to the admitted bundle digest")
    require(target in ("CAN", "CAN FD") and type(edition) is str, f"project target {target!r} edition {edition!r}: unsupported transport mapping; expected CAN or CAN FD with a str edition")
    require(type(readings) is list and 1 <= len(readings) <= MAX_FIELDS, f"project readings is {type(readings).__name__} of {len(readings) if type(readings) is list else 0}: bounded readings required; expected a list of 1..{MAX_FIELDS} readings")
    fd = target == "CAN FD"
    fields, evidence = [], []
    for reading in readings:
        require(type(reading) is dict and set(reading) == {"selector", "value", "quality", "acknowledged_losses"},
                f"readings[] is {type(reading).__name__}: invalid reading; expected exactly the keys selector, value, quality and acknowledged_losses")
        selector = reading["selector"]
        _, _, width = parse_selector(selector, fd)
        row = bundle.mapping(target, edition, selector)
        member = bundle.member(row["member"])
        require(row["datatype"] == member["type"] == TYPES[width] and row["unit"] == member["unit"]
                and row["meaning"] == member["meaning"] and member["wire"]["order"] == "little"
                and set(row["mandatory"]) <= {"meaning", "unit"}, "mapping exceeds selected binding profile")
        loss = reading["acknowledged_losses"]
        require(type(loss) is list and len(loss) == 1 and loss == ["identity"]
                and row["loss"] == ["identity"] and "identity" not in row["mandatory"], "explicit identity loss required")
        # No OAIF quality or source identity can be carried in this frame.
        # Refuse stale/invalid/unavailable input rather than transmitting a
        # stale value as fresh. Identity remains in the retained side record.
        require(reading["quality"] == "valid", "only valid observations may be projected")
        purpose = {"property": "read", "event": "payload"}.get(member["kind"])
        require(purpose is not None, f"mapping member {row['member']} kind {member['kind']!r}: unsupported member purpose; expected a property or event member that a frame can carry")
        raw = bundle.encode_scalar(row["member"], reading["value"], purpose=purpose, quality="valid")
        require(len(raw) * 8 == width and type(reading["value"]) is int
                and int.from_bytes(raw, "little") == reading["value"], f"member {row['member']} encoded to {len(raw) * 8} bits for a {width}-bit signal: scalar projection mismatch; expected the little-endian encoding of reading.value {reading['value']!r}")
        fields.append({"selector": selector, "value": reading["value"]})
        evidence.append({"member": row["member"], "selector": row["selector"],
                         "unit": row["unit"], "meaning": row["meaning"], "quality": "valid",
                         "value": reading["value"], "declared_loss": loss.copy()})
    identifier, payload, mask = pack_fields(fields, fd=fd, length=length)
    return {"schema": "zarc.oaif6-can-projection/1", "contract_sha256": bundle.contract_digest,
            "bundle_sha256": bundle.bundle_digest, "target": target, "edition": edition,
            "identifier": identifier, "fd": fd, "payload_hex": payload.hex(),
            "used_bits_hex": mask.hex(), "unused_bits": "ZERO_FILLED_ZARC_PROFILE",
            "members": evidence, "scope": "FORWARD_UNSIGNED_SIGNAL_PROJECTION_ONLY",
            "acceptance": "NOT RUN"}


def abi_frame(identifier, payload, fd):
    require(type(identifier) is int and 0 <= identifier <= 0x7ff and type(payload) is bytes
            and type(fd) is bool and len(payload) in (FD_LENGTHS if fd else range(9)),
            "invalid selected CAN frame")
    return FD.pack(identifier, len(payload), 0, payload) if fd else CLASSIC.pack(identifier, len(payload), payload)


def verify_abi(raw, identifier, payload, fd):
    require(type(raw) is bytes and len(raw) == (FD.size if fd else CLASSIC.size), f"verify_abi raw is {len(raw) if type(raw) is bytes else type(raw).__name__} bytes: incorrect ABI size; expected {FD.size if fd else CLASSIC.size} bytes for fd={fd!r}")
    if fd:
        observed_id, length, flags, data = FD.unpack(raw)
        require(flags in (0, 4), "unexpected FD flags")
    else:
        observed_id, length, data = CLASSIC.unpack(raw)
    require(observed_id == identifier and length == len(payload) and data[:length] == payload,
            "observed CAN frame differs")


def exchange_virtual(bundle, expected_bundle_sha256, target, edition, readings, length):
    """Actual kernel exchange, only on the existing dedicated vcan profile."""
    result = project(bundle, expected_bundle_sha256, target, edition, readings, length)
    identifier, fd, payload = result["identifier"], result["fd"], bytes.fromhex(result["payload_hex"])
    frame = abi_frame(identifier, payload, fd)
    af_can = can_require("AF_CAN", "SocketCAN prerequisites unavailable")
    can_raw = can_require("CAN_RAW", "SocketCAN prerequisites unavailable")
    sol = can_require("SOL_CAN_RAW", "SocketCAN prerequisites unavailable")
    fd_frames = can_require("CAN_RAW_FD_FRAMES", "SocketCAN prerequisites unavailable")
    raw_filter = can_require("CAN_RAW_FILTER", "SocketCAN prerequisites unavailable")
    index = virtual_interface()
    with probe_socket(af_can, socket.SOCK_RAW, can_raw, message="SocketCAN unavailable",
                      factory=socket.socket) as sender, \
            probe_socket(af_can, socket.SOCK_RAW, can_raw, message="SocketCAN unavailable",
                         factory=socket.socket) as receiver:
        for peer in (sender, receiver):
            peer.settimeout(2)
            peer.setsockopt(sol, fd_frames, 1)
            peer.bind((INTERFACE,))
        receiver.setsockopt(sol, raw_filter, Struct("=II").pack(identifier, CAN_SFF_DATA_MASK))
        require(virtual_interface() == index, "virtual interface changed during admission")
        require(sender.send(frame) == len(frame), "incomplete virtual frame send")
        observation = receiver.recv(FD.size + 1)
        verify_abi(observation, identifier, payload, fd)
        require(virtual_interface() == index, "virtual interface changed during exchange")
    result["virtual_exchange"] = {"status": "MATCH", "interface": INTERFACE,
                                  "abi_sha256": hashlib.sha256(observation).hexdigest(),
                                  "observed_abi_hex": observation.hex(),
                                  "scope": "TWO_LOCAL_KERNEL_SOCKETS_NOT_INDEPENDENT_IMPLEMENTATIONS"}
    return result


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON object member {key!r}: duplicate JSON member; expected each key once per object")
        result[key] = value
    return result


def main(environment_factory):
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
    for name in ("specification-dir", "verifier-dir", "interpreter", "bundle", "readings"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--target", choices=("CAN", "CAN FD"), required=True)
    parser.add_argument("--edition", required=True)
    parser.add_argument("--length", type=int, required=True)
    parser.add_argument("--exchange-vcan", action="store_true", help="explicit local virtual-bus exercise")
    args = parser.parse_args()
    try:
        # The composition root supplies the exact candidate admission service.
        # No edition 5 fallback or unverified JSON contract path is offered.
        bundle = environment_factory(args.specification_dir, args.verifier_dir, args.interpreter).admit_file(args.bundle)
        require(args.readings.is_file() and not args.readings.is_symlink(), "regular readings file required")
        with args.readings.open("rb") as stream:
            raw = stream.read(MAX_INPUT + 1)
        require(0 < len(raw) <= MAX_INPUT, "readings size exceeds bound")
        readings = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        action = exchange_virtual if args.exchange_vcan else project
        print(json.dumps(action(bundle, args.bundle_sha256, args.target, args.edition, readings, args.length),
                         sort_keys=True, allow_nan=False))
    except (ValueError, RuntimeError, OSError, ImportError) as error:
        print("OAIF virtual CAN binding refused: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit("Use PYTHONPATH=src python simulation/oaif6_can_binding_cli.py")
