"""Compare the native restricted codec against real upstream Protobuf."""
# SPDX-License-Identifier: Apache-2.0
import ctypes as c
from hashlib import sha256
from importlib.metadata import version as distribution_version
import json
import os
from pathlib import Path
import random
import re
import sys
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory


class Observation(c.Structure):
    _fields_ = [("version", c.c_uint32), ("epoch", c.c_uint32),
                ("generation", c.c_uint32), ("tick", c.c_uint32),
                ("value", c.c_int32), ("quality", c.c_uint32),
                ("producer", c.c_char * 33), ("origin", c.c_uint32)]


def run(path):
    file = descriptor_pb2.FileDescriptorProto(name="zarc_fixture_observation.proto", package="zarc.fixture", syntax="proto2")
    msg = file.message_type.add(name="Observation")
    for i, (name, kind) in enumerate((("version", 13), ("producer", 9), ("epoch", 13),
                                       ("generation", 13), ("tick", 13), ("value", 17),
                                       ("quality", 13), ("origin", 13)), 1):
        msg.field.add(name=name, number=i, label=2, type=kind)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    peer = message_factory.GetMessageClass(pool.FindMessageTypeByName("zarc.fixture.Observation"))
    lib = c.CDLL(path)
    encode = lib.zarc_native_observation_encode
    encode.argtypes = [c.POINTER(Observation), c.c_void_p, c.c_size_t, c.POINTER(c.c_size_t)]
    encode.restype = c.c_int
    decode = lib.zarc_native_observation_decode
    decode.argtypes = [c.c_void_p, c.c_size_t, c.POINTER(Observation)]
    decode.restype = c.c_int
    upstream_version = distribution_version("protobuf")
    if upstream_version != "7.37.0":
        raise RuntimeError("Pinned upstream peer version required")
    rng = random.Random(3905)
    for i in range(5000):
        name = "ecu_" + "x" * (i % 29)
        epoch = rng.randrange(1, 2**32)
        generation, tick = rng.getrandbits(32), rng.getrandbits(32)
        value = [-2**31, 2**31-1, 0, -1, 1][i] if i < 5 else rng.randrange(-2**31, 2**31)
        quality = i % 3
        # Every declared origin is exercised; the peer must agree byte for byte.
        origin = i % 4
        o = Observation(1, epoch, generation, tick, value, quality, name.encode(), origin)
        expected = peer(version=1, producer=name, epoch=epoch, generation=generation,
                        tick=tick, value=value, quality=quality,
                        origin=origin).SerializeToString(deterministic=True)
        buf, written = c.create_string_buffer(512), c.c_size_t(0)
        assert encode(c.byref(o), buf, len(buf), c.byref(written)) == 0
        native_wire = buf.raw[:written.value]
        assert native_wire == expected
        parsed = peer()
        assert parsed.ParseFromString(native_wire) == len(native_wire)
        assert parsed.IsInitialized()
        assert (parsed.version, parsed.producer, parsed.epoch, parsed.generation,
                parsed.tick, parsed.value, parsed.quality, parsed.origin) == (
                    1, name, epoch, generation, tick, value, quality, origin)
        out = Observation()
        assert decode(expected, len(expected), c.byref(out)) == 0
        assert (out.version, out.epoch, out.generation, out.tick, out.value, out.quality,
                out.producer, out.origin) == (1, epoch, generation, tick, value, quality,
                                              name.encode(), origin)
        assert decode(expected + b"\x00", len(expected)+1, c.byref(out)) != 0
    # Generate unsupported versions with the actual peer, not the native
    # encoder (which would refuse them before they reach the decoder).
    fixture = dict(producer="ecu", epoch=1, generation=1, tick=0, value=42, quality=1,
                   origin=1)
    good = peer(version=1, **fixture).SerializeToString(deterministic=True)
    out = Observation()
    assert decode(good, len(good), c.byref(out)) == 0
    original = bytes(out)
    for version in (0, 2, 2**32-1):
        bad = peer(version=version, **fixture).SerializeToString(deterministic=True)
        assert decode(bad, len(bad), c.byref(out)) == 2  # ZARC_INCOMPATIBLE
        assert bytes(out) == original
        assert decode(good, len(good), c.byref(out)) == 0
        assert bytes(out) == original
    oversized = b"x" * 513
    assert decode(oversized, len(oversized), c.byref(out)) == 1  # ZARC_INVALID
    assert bytes(out) == original
    # Upstream accepts standard Protobuf features excluded from the selected
    # native profile. Exercise the difference rather than claiming support.
    # Field 8 (origin) is part of the profile now, so the unknown-field case
    # uses field 9.
    for extra in (good + b"\x48\x01", good[2:] + good[:2]):
        parsed = peer()
        assert parsed.ParseFromString(extra) == len(extra) and parsed.IsInitialized()
        assert decode(extra, len(extra), c.byref(out)) == 1
        assert bytes(out) == original
        assert decode(good, len(good), c.byref(out)) == 0
    # A record that omits the origin field parses upstream and is refused
    # natively: silence is never read as a measurement claim. Origin is declared
    # required in this profile, so the omit case is carved out of the same
    # deterministic serialisation instead of an unset peer (which upstream
    # would refuse before it ever reached the native decoder).
    assert good.endswith(b"\x40\x01")  # tag 8/varint, origin = 1, last field
    omitted = good[:-2]
    parsed = peer()
    assert parsed.ParseFromString(omitted) == len(omitted)
    assert not parsed.IsInitialized()
    assert decode(omitted, len(omitted), c.byref(out)) == 1
    assert bytes(out) == original
    source_commit = os.environ.get("ZARC_PEER_SOURCE_COMMIT")
    if source_commit is not None and re.fullmatch(r"[0-9a-f]{40}", source_commit) is None:
        raise ValueError("Invalid source revision")
    report = {
        "schema": "zarc.native-peer-comparison/1",
        "requirements": ["ZARC-INT-001", "ZARC-ENG-034"],
        "binding": "Agent03 observation, exact proto2 scalar fields 1 through 8",
        "binding_version": 1,
        "source_commit": source_commit,
        "native_library_sha256": sha256(Path(path).read_bytes()).hexdigest(),
        "external_implementation": "upstream google.protobuf",
        "external_version": upstream_version,
        "descriptor_sha256": sha256(file.SerializeToString(deterministic=True)).hexdigest(),
        "configuration": "host shared library and pinned upstream Python Protobuf runtime",
        "scope": "codec comparison only; locally maintained harness",
        "directions": {
            "native_to_upstream": {"verdict": "PASS", "cases": 5000},
            "upstream_to_native": {"verdict": "PASS", "cases": 5000},
        },
        "semantics": {
            "version": "exactly 1",
            "producer": "1 to 32 ASCII identifier characters",
            "epoch": "nonzero uint32",
            "generation_and_tick": "uint32",
            "value": "signed int32",
            "quality": "0 through 2",
            "origin": "0 through 3 declared provenance; an omitted field is refused",
            "encoded_max_bytes": 512,
            "wire_capacity_bytes": 72,
        },
        "profile_difference": [
            {"case": "unknown field", "upstream": "ACCEPTED", "native": "REFUSED"},
            {"case": "omitted origin field", "upstream": "ACCEPTED", "native": "REFUSED"},
            {"case": "reordered fields", "upstream": "ACCEPTED", "native": "REFUSED"},
            {"case": "unsupported version", "native": "REFUSED", "cases": 3},
            {"case": "oversized input", "native": "REFUSED"},
        ],
        "recovery_after_refusal": "PASS",
        "authorization": "NOT RUN",
        "network_version_negotiation": "NOT RUN",
        "link_loss": "NOT RUN",
        "link_recovery": "NOT RUN",
        "independent_external_endpoint": "NOT RUN",
        "target_behavior": "NOT RUN",
        "acceptance": "NOT RUN",
    }
    destination = os.environ.get("ZARC_NATIVE_PEER_REPORT")
    if destination:
        if source_commit is None:
            raise ValueError("Source revision required for evidence report")
        Path(destination).write_text(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
    print("ZARC NATIVE PROTOBUF VERSION REFUSAL AND RECOVERY PASS 3")
    print("ZARC NATIVE PROTOBUF PEER PASS 5000")


if __name__ == "__main__":
    run(sys.argv[1])
