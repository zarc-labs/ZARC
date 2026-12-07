"""Compare the native restricted codec against real upstream Protobuf."""
# SPDX-License-Identifier: MIT
import ctypes as c
import random
import sys
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory


class Observation(c.Structure):
    _fields_ = [("version", c.c_uint32), ("epoch", c.c_uint32),
                ("generation", c.c_uint32), ("tick", c.c_uint32),
                ("value", c.c_int32), ("quality", c.c_uint32),
                ("producer", c.c_char * 33)]


def run(path):
    file = descriptor_pb2.FileDescriptorProto(name="zarc_fixture_observation.proto", package="zarc.fixture", syntax="proto2")
    msg = file.message_type.add(name="Observation")
    for i, (name, kind) in enumerate((("version", 13), ("producer", 9), ("epoch", 13),
                                       ("generation", 13), ("tick", 13), ("value", 17), ("quality", 13)), 1):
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
    rng = random.Random(3905)
    for i in range(5000):
        name = "ecu_" + "x" * (i % 29)
        epoch = rng.randrange(1, 2**32)
        generation, tick = rng.getrandbits(32), rng.getrandbits(32)
        value = [-2**31, 2**31-1, 0, -1, 1][i] if i < 5 else rng.randrange(-2**31, 2**31)
        quality = i % 3
        o = Observation(1, epoch, generation, tick, value, quality, name.encode())
        expected = peer(version=1, producer=name, epoch=epoch, generation=generation,
                        tick=tick, value=value, quality=quality).SerializeToString(deterministic=True)
        buf, written = c.create_string_buffer(512), c.c_size_t(0)
        assert encode(c.byref(o), buf, len(buf), c.byref(written)) == 0
        assert buf.raw[:written.value] == expected
        out = Observation()
        assert decode(expected, len(expected), c.byref(out)) == 0
        assert (out.version, out.epoch, out.generation, out.tick, out.value, out.quality, out.producer) == (1, epoch, generation, tick, value, quality, name.encode())
        assert decode(expected + b"\x00", len(expected)+1, c.byref(out)) != 0
    # Generate unsupported versions with the actual peer, not the native
    # encoder (which would refuse them before they reach the decoder).
    fixture = dict(producer="ecu", epoch=1, generation=1, tick=0, value=42, quality=1)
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
    print("ZARC NATIVE PROTOBUF VERSION REFUSAL AND RECOVERY PASS 3")
    print("ZARC NATIVE PROTOBUF PEER PASS 5000")


if __name__ == "__main__":
    run(sys.argv[1])
