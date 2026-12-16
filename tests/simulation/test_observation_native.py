"""Compile the independent C implementation and compare exact host wire bytes."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import os
from pathlib import Path
import random
import shutil
import socket
import subprocess
import tempfile
import unittest
from engineering.simulation import typed_observation as wire
from engineering.simulation import typed_cbor

NATIVE = Path(__file__).resolve().parents[2] / "simulation" / "typed-observation-native"
FIXTURE = dict(version=1, producer="ECU_A", epoch=1, generation=0, tick=0, value=-1, quality=2,
               origin="fixture")
# Payload serialized before the origin field existed; the native peer must
# refuse it instead of treating an absent origin as a live observation.
LEGACY_PROTO = bytes.fromhex("080112054543555f4118012000280030013802")
try:
    HAS_PROTO = importlib.util.find_spec("google.protobuf") is not None
except ModuleNotFoundError:
    HAS_PROTO = False
# The wire bindings are compared over whichever encodings this interpreter can actually load, so a
# host without protobuf reports a stated skip instead of a silent pass. In the job that installs the
# declared runtime that is not good enough: the flag turns a missing dependency into a failure, so
# protobuf coverage cannot disappear because a wheel stopped being delivered.
REQUIRE_PROTO = os.environ.get("ZARC_REQUIRE_PROTOBUF") == "1"


@unittest.skipUnless(shutil.which("cc"), "C compiler unavailable")
class NativeObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if REQUIRE_PROTO and not HAS_PROTO:
            raise AssertionError(
                "ZARC_REQUIRE_PROTOBUF=1 but google.protobuf is not importable; this job is "
                "expected to install .github/dependencies/native-verification-requirements.txt")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.peer = Path(cls.directory.name) / "peer"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                        str(NATIVE / "observation.c"), str(NATIVE / "peer.c"), "-o", str(cls.peer)],
                       check=True, capture_output=True, timeout=30)
        # The framed-stream cases hand the peer a socket as its stdout. That is a
        # capability, not a platform name: measure it once so a host that cannot do it
        # reports a stated skip instead of an OSError that looks like a codec failure.
        probe_tx, probe_rx = socket.socketpair()
        cls.STREAM_ATTACH = False
        try:
            process = subprocess.Popen([str(cls.peer), "cbor", "fixture"],
                                       stdout=probe_tx, stderr=subprocess.DEVNULL)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            cls.STREAM_ATTACH = True
        except OSError:
            pass
        finally:
            probe_tx.close()
            probe_rx.close()

    def run_peer(self, binding, mode, payload=b""):
        return subprocess.run([str(self.peer), binding, mode], input=payload, capture_output=True, timeout=2)

    def assert_roundtrip(self, binding, value):
        expected = wire.encode(value, binding)
        result = self.run_peer(binding, "roundtrip", expected)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, expected)
        self.assertEqual(wire.decode(result.stdout, binding), value)

    def test_native_atomic_failure_and_fixture(self):
        for binding in ("protobuf", "cbor", "json"):
            with self.subTest(binding=binding):
                self.assertEqual(self.run_peer(binding, "selftest").returncode, 0)
        peer = self.run_peer("protobuf", "fixture")
        self.assertEqual(peer.returncode, 0)
        self.assertEqual(peer.stdout, bytes.fromhex("080112054543555f4118012000280030013802420766697874757265"))
        peer = self.run_peer("cbor", "fixture")
        self.assertEqual(peer.returncode, 0)
        self.assertEqual(wire.decode(peer.stdout, "cbor"), FIXTURE)
        self.assertEqual(peer.stdout, wire.encode(FIXTURE, "cbor"))
        peer = self.run_peer("json", "fixture")
        self.assertEqual(peer.returncode, 0)
        self.assertEqual(peer.stdout, wire.encode(FIXTURE, "json"))

    @staticmethod
    def values():
        yield FIXTURE
        # Every declared origin token crosses the language boundary exactly.
        for token in wire.ORIGINS:
            yield {**FIXTURE, "origin": token}
        yield {**FIXTURE, "producer": "x"*32, "epoch": wire.U32, "generation": wire.U32,
               "tick": wire.U32, "value": -2**31, "quality": 0, "origin": "runtime"}
        yield {**FIXTURE, "value": 2**31-1, "quality": 1}
        rng = random.Random(509)
        for i in range(64):
            yield dict(version=1, producer=f"ecu_{i}", epoch=rng.randint(1, wire.U32),
                       generation=rng.randint(0, wire.U32), tick=rng.randint(0, wire.U32),
                       value=rng.randint(-2**31, 2**31-1), quality=rng.randint(0, 2),
                       origin=wire.ORIGINS[i % len(wire.ORIGINS)])

    def test_cbor_cross_language(self):
        for value in self.values():
            self.assert_roundtrip("cbor", value)

    def test_json_cross_language(self):
        for value in self.values():
            self.assert_roundtrip("json", value)

    @unittest.skipUnless(HAS_PROTO, "protobuf runtime absent")
    def test_protobuf_cross_language(self):
        for value in self.values():
            self.assert_roundtrip("protobuf", value)
        peer = self.run_peer("protobuf", "fixture")
        self.assertEqual(wire.decode(peer.stdout, "protobuf"), FIXTURE)

    def test_native_wire_refusals(self):
        cbor = wire.encode(FIXTURE, "cbor")
        json_wire = wire.encode(FIXTURE, "json")
        unlabelled = {key: value for key, value in FIXTURE.items() if key != "origin"}
        protobuf_vector = ()
        if HAS_PROTO:
            proto = wire.encode(FIXTURE, "protobuf")
            protobuf_vector = (("protobuf", proto,
                                (b"\x08\x81\x00"+proto[2:], proto+b"\x40\x01", b"\x08\x02"+proto[2:],
                                 proto[:-1]+b"\x03", b"\x08\xff\xff\xff\xff\x10"+proto[2:],
                                 LEGACY_PROTO, proto[:len(proto)-9]+b"\x42\x04live")),)
        else:
            with self.subTest(binding="protobuf"):
                self.skipTest("Python protobuf runtime absent; refusal vectors not exercised")
        for binding, good, bad in (
            *protobuf_vector,
            ("cbor", cbor, (b"\xbf"+cbor[1:]+b"\xff", b"\xb8\x07"+cbor[1:],
                            typed_cbor.encode({**FIXTURE,"quality":3}), typed_cbor.encode({**FIXTURE,"value":2**31}),
                            typed_cbor.encode({**FIXTURE,"producer":"bad!"}), typed_cbor.encode({**FIXTURE,"extra":1}),
                            typed_cbor.encode({**FIXTURE, "origin": "live"}),
                            typed_cbor.encode({**FIXTURE, "origin": "RUNTIME"}),
                            typed_cbor.encode(unlabelled))),
            ("json", json_wire, (b" " + json_wire, json_wire.replace(b'"epoch":1', b'"epoch":01'),
                                 json_wire.replace(b'"epoch":1', b'"epoch":4294967296'),
                                 json_wire.replace(b'"value":-1', b'"value":-0'),
                                 json_wire.replace(b'"value":-1', b'"value":-2147483649'),
                                 json_wire.replace(b'"value":-1', b'"value":1.0'),
                                 json_wire.replace(b'"quality":2', b'"quality":3'),
                                 json_wire.replace(b'"version":1', b'"version":true'),
                                 json_wire.replace(b'ECU_A', b'ECU!A'),
                                 json_wire.replace(b'ECU_A', b'x'*33),
                                 json_wire.replace(b'"origin":"fixture"', b'"origin":"live"'),
                                 json_wire.replace(b'"origin":"fixture"', b'"origin":"RUNTIME"'),
                                 json_wire.replace(b'"origin":"fixture"', b'"origin":"fixturex"'),
                                 json_wire.replace(b',"origin":"fixture"', b''),
                                 b'{"epoch":1,' + json_wire[1:])),
        ):
            for invalid in (*bad, b"", good[:-1], good+b"\x00", b"x"*513):
                with self.subTest(binding=binding, invalid=invalid):
                    result = self.run_peer(binding, "roundtrip", invalid)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b"")
                    # Both implementations refuse the same provenance defects.
                    with self.assertRaises(wire.ObservationError):
                        wire.decode(invalid, binding)
            self.assertEqual(self.run_peer(binding, "roundtrip", good).stdout, good)

    def test_origin_claim_is_the_admission_boundary(self):
        """Provenance, not shape, decides admission in both implementations.

        Stripping the origin from a valid payload must make the peer refuse it,
        and adding an honest claim back must make the identical remaining bytes
        admissible again. Without the second half a codec that rejected every
        origin would look like a codec that enforced provenance.
        """
        json_wire, cbor = wire.encode(FIXTURE, "json"), wire.encode(FIXTURE, "cbor")
        unlabelled = {key: value for key, value in FIXTURE.items() if key != "origin"}
        vectors = (
            ("cbor", typed_cbor.encode(unlabelled), cbor.replace(b"fixture", b"runtime")),
            ("json", json_wire.replace(b',"origin":"fixture"', b""),
             json_wire.replace(b'"origin":"fixture"', b'"origin":"runtime"')),
        )
        if HAS_PROTO:
            vectors = (("protobuf", LEGACY_PROTO, LEGACY_PROTO + b"\x42\x07runtime"),) + vectors
        else:
            with self.subTest(binding="protobuf"):
                self.skipTest("Python protobuf runtime absent; origin vectors not exercised")
        for binding, legacy, labelled in vectors:
            with self.subTest(binding=binding):
                self.assertEqual(wire.encode({**FIXTURE, "origin": "runtime"}, binding), labelled)
                result = self.run_peer(binding, "roundtrip", legacy)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                with self.assertRaisesRegex(wire.ObservationError, "ORIGIN"):
                    wire.decode(legacy, binding)
                self.assertEqual(self.run_peer(binding, "roundtrip", labelled).stdout, labelled)
                self.assertEqual(wire.decode(labelled, binding), {**FIXTURE, "origin": "runtime"})

    @unittest.skipUnless(shutil.which("c++"), "C++ compiler unavailable")
    def test_cpp_caller_ownership(self):
        root = Path(self.directory.name)
        obj, binary, caller = root / "obs.o", root / "cpp", root / "caller.cpp"
        caller.write_text('#include "observation.h"\nint main(){ zarc_observation v{}; '
                          'v.version=1; v.epoch=1; v.origin=ZARC_OBS_ORIGIN_FIXTURE; v.producer_length=1; v.producer[0]=\'A\'; '
                          'uint8_t b[512]{}; size_t n=0; zarc_observation d{}; '
                          'return zarc_obs_encode(ZARC_OBS_CBOR,&v,b,sizeof b,&n) || '
                          'zarc_obs_decode(ZARC_OBS_CBOR,b,n,&d) || d.epoch!=1 || d.origin!=ZARC_OBS_ORIGIN_FIXTURE; }\n', encoding="utf-8")
        subprocess.run(["cc", "-std=c11", "-c", str(NATIVE / "observation.c"), "-o", str(obj)], check=True, timeout=30)
        subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", str(NATIVE),
                        str(caller), str(obj), "-o", str(binary)], check=True, timeout=30)
        subprocess.run([str(binary)], check=True, timeout=2)

    def test_native_process_receiver_integration(self):
        if not self.STREAM_ATTACH:
            self.skipTest("host cannot attach a socket to a child stdout")
        from engineering.simulation.observation_receiver import Clock, Receiver, Route, receive_frame
        for binding in ("cbor", "protobuf", "json") if HAS_PROTO else ("cbor", "json"):
            with self.subTest(binding=binding):
                receiver = Receiver([Route("a", "ECU_A", "device", binding, 10)])
                receiver.open("a", 1, 1, Clock("device", "host", 1, 0, 0))
                tx, rx = socket.socketpair()
                with tx, rx:
                    with subprocess.Popen([str(self.peer), binding, "framed-fixture"], stdout=tx, stderr=subprocess.PIPE) as process:
                        tx.close()
                        try:
                            self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                            self.assertEqual(receiver.view("a")["value"], -1)
                            self.assertEqual(process.wait(timeout=2), 0)
                        finally:
                            if process.poll() is None:
                                process.kill()
                                process.wait()

    def test_native_gap_recovery_and_restart(self):
        """CON-009/012/015: actual host C frames, controlled receiver lifecycle."""
        if not self.STREAM_ATTACH:
            self.skipTest("host cannot attach a socket to a child stdout")
        from engineering.simulation.observation_receiver import (
            Clock, Receiver, ReceiverError, Route, receive_frame,
        )
        bindings = ("cbor", "protobuf", "json") if HAS_PROTO else ("cbor", "json")
        for binding in bindings:
            with self.subTest(binding=binding):
                receiver = Receiver([Route("a", "ECU_A", "device", binding, 10)])
                receiver.advance(3)
                receiver.open("a", 1, 1, Clock("device", "host", 1, 0, 0))
                tx, rx = socket.socketpair()
                with tx, rx:
                    with subprocess.Popen([str(self.peer), binding, "framed-sequence"],
                                          stdout=tx, stderr=subprocess.PIPE) as process:
                        tx.close()
                        try:
                            self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                            self.assertEqual(receiver.view("a")["value"], -1)
                            self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                            self.assertEqual(receiver.view("a")["value"], 10)
                            self.assertEqual(receive_frame(rx, receiver, "a", 1), "SNAPSHOT_REQUIRED")
                            self.assertIsNone(receiver.view("a")["value"])
                            self.assertEqual(receive_frame(rx, receiver, "a", 1), "ACCEPTED")
                            self.assertEqual(receiver.view("a")["value"], 30)
                            self.assertEqual(receiver.view("a")["generation"], 3)
                            with self.assertRaisesRegex(ReceiverError, "STREAM_FAILURE"):
                                receive_frame(rx, receiver, "a", 1)
                            self.assertEqual(receiver.view("a")["status"], "LINK_DOWN")
                            self.assertIsNone(receiver.view("a")["value"])
                            self.assertEqual(process.wait(timeout=2), 0)
                        finally:
                            if process.poll() is None:
                                process.kill()
                                process.wait()
                receiver.open("a", 5, 2, Clock("device", "host", 2, 0, 0))
                self.assertEqual(receiver.view("a")["status"], "SNAPSHOT_REQUIRED")
                old = wire.encode({**FIXTURE, "quality": 1}, binding)
                with self.assertRaisesRegex(ReceiverError, "SESSION"):
                    receiver.receive("a", 1, "snapshot", old)
                with self.assertRaisesRegex(ReceiverError, "PRODUCER_OR_EPOCH"):
                    receiver.receive("a", 5, "snapshot", old)
                self.assertIsNone(receiver.view("a")["value"])
                tx, rx = socket.socketpair()
                with tx, rx:
                    with subprocess.Popen([str(self.peer), binding, "framed-restart"],
                                          stdout=tx, stderr=subprocess.PIPE) as process:
                        tx.close()
                        try:
                            self.assertEqual(receive_frame(rx, receiver, "a", 5), "ACCEPTED")
                            view = receiver.view("a")
                            self.assertEqual((view["session"], view["epoch"], view["generation"]),
                                             (5, 2, 0))
                            self.assertEqual(view["value"], 7)
                            self.assertEqual(process.wait(timeout=2), 0)
                        finally:
                            if process.poll() is None:
                                process.kill()
                                process.wait()

if __name__ == "__main__":
    unittest.main()
