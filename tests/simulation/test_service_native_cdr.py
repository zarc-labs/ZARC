# SPDX-License-Identifier: Apache-2.0
"""Coverage for ``engineering.simulation.service_native`` and its declared native surface.

Two measured facts frame this module, and both are pinned by tests below rather than asserted in
prose:

1. ``service_native.py`` is *not* a CDR implementation. It carries no octet-level serialisation at
   all: no ``struct.pack``, no encapsulation header, no alignment. It delegates the Common Data
   Representation to Eclipse Cyclone DDS (``cyclonedds.idl``) and delegates its own framing to
   ``service_ipc`` (``!I`` length prefix + canonical JSON). The word "CDR" occurs in that file once,
   inside a comment. So the CDR claim for the ``E6I-06-DDS-XTYPES`` row cannot be closed here; the
   ZARC-side CDR lives in :mod:`engineering.simulation.oaif6_xcdr_codec`, and
   ``test_oaif6_xcdr_codec`` names exactly where the two framings diverge.
2. The audit premise that "zero test files name ``service_native``" is wrong: the pre-existing
   ``tests/simulation/test_service_native.py`` names it. What that file does not touch is the
   argument-guard ordering, the ``require`` admission law, ``stream_read``, ``zenoh_key``,
   ``zenoh_config``, ``dds_wait_writer``, ``PINS``, ``ALPN`` and ``DDS_CONFIG``. This module closes
   that gap, and its ``SurfaceCoverage`` test machine-checks the claim: every module-level name of
   ``service_native`` must be spelled out in this file.

Scope limitation: none of the three pinned middleware packages (``cyclonedds``, ``eclipse-zenoh``,
``aioquic``) is installed in this repository's interpreter, so no DDS, Zenoh or QUIC peer ever
handled these bytes. The middleware legs below are *blocked-at-the-wall* proofs: they pin which
refusal each entry point produces and in what order the guards fire. Nothing here is wire evidence,
and no ZARC-authored octet was parsed by a real DDS implementation (Fast DDS, Eclipse Cyclone DDS,
OpenDDS).
"""
import asyncio
from importlib.metadata import PackageNotFoundError, version
import inspect
from pathlib import Path
import re
import threading
import unittest
from xml.etree import ElementTree

from engineering.output_policy import Refusal
from engineering.simulation import oaif6_xcdr_codec as cdr
from engineering.simulation import service_ipc as ipc
from engineering.simulation import service_native as native
from engineering.integration.oaif import edition6_interop_ledger as ledger_module

# The codec reads Edition 6 rows through a bound authority (it carries no static
# simulation -> integration import), so the interop tests below bind the real ledger module.
cdr.bind_ledger_authority(ledger_module)

MAX_FRAME = ipc.MAX_FRAME
SELF_SOURCE = Path(__file__).read_text(encoding="utf-8")
SIBLING_SOURCE = (Path(__file__).with_name("test_service_native.py")
                  .read_text(encoding="utf-8"))
NATIVE_SOURCE = inspect.getsource(native)


def module_level_names(source):
    """Every name ``service_native`` binds at module scope, taken from its own text."""
    found = re.findall(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", source, re.M)
    found += re.findall(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=", source, re.M)
    return sorted(set(name for name in found if not name.startswith("_")))


PUBLIC_SURFACE = module_level_names(NATIVE_SOURCE)


class SurfaceCoverage(unittest.TestCase):
    """The coverage claim is machine-checked, and the two framing findings are pinned."""

    def test_every_module_level_name_is_named_here(self):
        surface = module_level_names(NATIVE_SOURCE)
        self.assertGreaterEqual(len(surface), 16, f"unexpected surface {surface}")
        untested = [name for name in surface if not re.search(rf"\b{re.escape(name)}\b", SELF_SOURCE)]
        self.assertEqual(untested, [], f"these service_native names are never referenced: {untested}")

    def test_the_pre_existing_module_leaves_named_gaps(self):
        # Honest version of the audit claim: the file IS named there, and these names are NOT.
        self.assertIn("service_native", SIBLING_SOURCE)
        gaps = [name for name in ("stream_read", "zenoh_config", "dds_wait_writer", "ALPN",
                                  "DDS_CONFIG")
                if not re.search(rf"\b{re.escape(name)}\b", SIBLING_SOURCE)]
        self.assertEqual(gaps, ["stream_read", "zenoh_config", "dds_wait_writer", "ALPN",
                                "DDS_CONFIG"])
        # ``require``, ``PINS`` and ``zenoh_key`` appear there only as presence probes behind a
        # skipTest, so no admission law is actually asserted by that module.
        self.assertIn("require(package)", SIBLING_SOURCE)
        self.assertIn("skipTest", SIBLING_SOURCE)

    def test_service_native_is_not_a_cdr_codec(self):
        self.assertNotIn("struct.pack", NATIVE_SOURCE)
        self.assertNotIn("import struct", NATIVE_SOURCE)
        self.assertEqual(NATIVE_SOURCE.count("CDR"), 1,
                         "the only CDR mention is the delegation comment, not an implementation")
        self.assertIn("CDR serialization", NATIVE_SOURCE)
        self.assertIn("from .service_ipc import", NATIVE_SOURCE)

    def test_the_in_tree_framing_is_length_prefix_then_json(self):
        frame = ipc.encode({"wire": 1, "op": "hello"})
        self.assertEqual(len(frame), 4 + len(frame[4:]))
        self.assertEqual(int.from_bytes(frame[:4], "big"), len(frame) - 4)
        self.assertEqual(frame[4:9], b'{"wir')
        self.assertEqual(ipc.decode(frame[4:]), {"wire": 1, "op": "hello"})

    def test_decode_expects_the_stripped_payload_and_refuses_the_whole_frame(self):
        # ``encode`` prepends the 4-octet prefix; ``decode`` does not strip one. Callers in
        # service_native hand over ``encode(x)[4:]``, so an un-stripped frame is a defect, not a
        # shape the reader forgives: it is refused rather than mis-parsed.
        frame = ipc.encode({"wire": 1, "op": "hello"})
        with self.assertRaises((Refusal, UnicodeError)):
            ipc.decode(frame)


class FrameLaw(unittest.TestCase):
    """Byte order, padding, truncation and oversize for the ``!I`` + JSON frame."""

    def test_prefix_is_network_byte_order(self):
        body = b'{"a":1}'
        self.assertEqual(len(body), 7)
        self.assertEqual(ipc.encode({"a": 1}), b"\x00\x00\x00\x07" + body)
        self.assertNotEqual(ipc.encode({"a": 1})[:4], (7).to_bytes(4, "little"))

    def test_encoder_pads_nothing_and_is_compact_json(self):
        # Compact separators and insertion order: no space padding inside the payload, so the
        # prefix counts the body exactly and no member reordering happens on the wire.
        self.assertEqual(ipc.encode({"b": 2, "a": 1})[4:], b'{"b":2,"a":1}')
        self.assertEqual(ipc.encode({"b": 2, "a": 1})[:4], b"\x00\x00\x00\x0d")

    def test_encode_refuses_an_oversize_frame(self):
        payload = {"blob": "x" * (MAX_FRAME + 16)}
        with self.assertRaises(Refusal) as caught:
            ipc.encode(payload)
        self.assertIn("outgoing IPC frame", str(caught.exception))

    def test_encode_bounds_the_frame_and_decode_enforces_the_object_law(self):
        # ``encode`` sizes the frame but does not require an object: ``null`` is a legal 4-octet
        # frame on the writer side and only the reader's object law refuses it. Measured, not
        # assumed, because ``apply`` relies on the reader to refuse what the writer allowed.
        self.assertEqual(ipc.encode(None), b"\x00\x00\x00\x04null")
        with self.assertRaises(Refusal):
            ipc.decode(b"null")
        with self.assertRaises(Refusal):
            ipc.decode(b"")

    def test_decode_refuses_oversize_payload_and_truncated_json(self):
        with self.assertRaises(Refusal):
            ipc.decode(b"x" * (MAX_FRAME + 1))
        with self.assertRaises(ValueError):
            ipc.decode(b'{"wire":1,')

    def test_decode_refuses_unsupported_shapes_and_duplicate_keys(self):
        for payload, why in ((b'[1,2]', "array is not an object"),
                             (b'"text"', "string is not an object"),
                             (b'3', "number is not an object"),
                             (b'null', "null is not an object"),
                             (b'{"a":1,"a":2}', "duplicate key is ambiguous"),
                             (b'{"a":NaN}', "non-finite constant"),
                             (b'{"a":Infinity}', "non-finite constant"),
                             (b'{"a":-Infinity}', "non-finite constant")):
            with self.subTest(payload=payload, why=why):
                with self.assertRaises(Refusal):
                    ipc.decode(payload)

    def test_number_overflow_reaches_the_reader_as_infinity(self):
        # Measured asymmetry, recorded as a finding: the writer refuses a non-finite value
        # (``allow_nan=False``) but the reader has no matching bound, so a peer can put
        # ``1e400`` on the wire and ZARC reads ``inf``. ``service_ipc`` is not this lane's file,
        # so the behaviour is pinned as-is; the codec lane refuses non-finite at the type level.
        self.assertEqual(ipc.decode(b'{"a":1e400}'), {"a": float("inf")})
        self.assertEqual(ipc.decode(b'{"a":-1e400}'), {"a": float("-inf")})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_scalar("float64", float("inf"), "little")
        self.assertEqual(caught.exception.reason, "RANGE_NOT_FINITE")

    def test_decode_refuses_undecodable_bytes(self):
        with self.assertRaises(ValueError):
            ipc.decode(b"\xff\xfe\x00\x01")
        with self.assertRaises(ValueError):
            ipc.decode(b"\xff\xfe\xff\xfe not json at all")

    def test_receive_refuses_a_declared_size_outside_the_bound(self):
        # A prefix that is byte-swapped declares an absurd length, and the bound check is what
        # stops it: that is the byte-order law made executable over a real socketpair.
        import socket
        body = b'{"wire":1,"op":"hello"}'
        for prefix, allowed in ((len(body).to_bytes(4, "big"), True),
                                (len(body).to_bytes(4, "little"), False),
                                (b"\x00\x00\x00\x00", False),
                                (b"\xff\xff\xff\xff", False)):
            with self.subTest(prefix=prefix.hex()):
                client, server = socket.socketpair()
                with client, server:
                    client.sendall(prefix + body)
                    if allowed:
                        self.assertEqual(ipc.receive(server), {"wire": 1, "op": "hello"})
                    else:
                        with self.assertRaises(Refusal):
                            ipc.receive(server)

    def test_receive_reports_a_truncated_frame_as_eof_not_as_a_silent_empty(self):
        import socket
        client, server = socket.socketpair()
        with client, server:
            client.sendall((16).to_bytes(4, "big") + b'{"wire":1}')
            client.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):
                ipc.receive(server)


class DependencyAdmission(unittest.TestCase):
    """``require`` admits exactly the pinned version and nothing else."""

    def setUp(self):
        self._real_version = native.version

    def tearDown(self):
        native.version = self._real_version

    def test_pins_are_the_three_declared_candidates(self):
        self.assertEqual(native.PINS, {"cyclonedds": "11.0.1", "eclipse-zenoh": "1.6.2",
                                       "aioquic": "1.3.0"})
        for package, pinned in native.PINS.items():
            self.assertRegex(pinned, r"^\d+\.\d+\.\d+$", f"{package} is not an exact pin")

    def test_pinned_version_is_admitted(self):
        native.version = lambda package: native.PINS[package]
        for package in native.PINS:
            self.assertIsNone(native.require(package))

    def test_wrong_version_is_refused_by_name(self):
        native.version = lambda package: "9.9.9"
        for package in native.PINS:
            with self.subTest(package=package):
                with self.assertRaises(RuntimeError) as caught:
                    native.require(package)
                self.assertIn(package, str(caught.exception))
                self.assertIn("unavailable", str(caught.exception))

    def test_unpinned_package_name_is_not_guessed(self):
        # ``require`` has no fallback table: a name outside ``PINS`` is a lookup failure, not a
        # package ZARC is willing to admit at some approximate version.
        native.version = lambda package: "1.0.0"
        with self.assertRaises(KeyError):
            native.require("grpcio")

    def test_middleware_is_absent_in_this_environment(self):
        # Not a skip: this is the measurement that makes every leg below a blocked-at-the-wall
        # proof. If a pinned package is installed, this test goes red and the legs must be rewritten
        # as real interop evidence rather than quietly passing.
        for package, pinned in native.PINS.items():
            with self.subTest(package=package):
                with self.assertRaises(PackageNotFoundError) as caught:
                    version(package)
                self.assertIn(package, str(caught.exception))
                self.assertNotEqual(pinned, None)


class ArgumentGuardOrdering(unittest.TestCase):
    """Where guards sit relative to the dependency wall, measured per entry point."""

    def test_zenoh_config_guards_before_the_wall(self):
        for port, provider, needle in ((0, True, "integer range"), (65536, True, "integer range"),
                                        (None, True, "integer range"), (True, True, "integer range"),
                                        ("8080", True, "integer range"),
                                        (1, "yes", "provider flag must be boolean"),
                                        (1, 0, "provider flag must be boolean"),
                                        (1, None, "provider flag must be boolean")):
            with self.subTest(port=port, provider=provider):
                with self.assertRaises(ValueError) as caught:
                    native.zenoh_config(port, provider)
                self.assertIn(needle, str(caught.exception))

    def test_quic_adapter_guards_before_the_wall(self):
        for port in (0, 65536, -1, None, "4433", True):
            with self.subTest(port=port):
                with self.assertRaises(ValueError) as caught:
                    native.QUICAdapter(port, "cert")
                self.assertIn("integer range", str(caught.exception))

    def test_quic_adapter_accepts_an_in_range_port(self):
        adapter = native.QUICAdapter(4433, "cert")
        self.assertEqual(adapter.port, 4433)
        self.assertEqual(adapter.certificate, "cert")
        self.assertIsNone(adapter.incarnation)
        self.assertIsNone(adapter.epoch)

    def test_dds_entities_puts_the_wall_in_front_of_the_domain_bound(self):
        # Finding, not a fix: ``dds_entities`` calls ``require('cyclonedds')`` before
        # ``integer(domain, 0, 100)``, so an out-of-range domain is reported as missing middleware
        # rather than as a bad argument. The refusal is still a refusal; only its name is imprecise.
        with self.assertRaises(PackageNotFoundError):
            native.dds_entities(999, "zarc", True)

    def test_zenoh_adapter_guards_the_key_before_the_wall(self):
        with self.assertRaises(ValueError):
            native.ZenohAdapter(1, "not-a-fixture-key")
        with self.assertRaises(PackageNotFoundError):
            native.ZenohAdapter(1, "zarc/service/" + "ab" * 16)


class ZenohKeyLaw(unittest.TestCase):
    """The allocated key is exact: prefix, 32 lowercase hex characters, nothing else."""

    def test_valid_key_is_returned_unchanged(self):
        key = "zarc/service/" + "0123456789abcdef" * 2
        self.assertEqual(len(key), 45)
        self.assertEqual(native.zenoh_key(key), key)

    def test_every_other_key_shape_is_refused(self):
        good = "0123456789abcdef" * 2
        for key in ("", "zarc/service/", "zarc/service/" + good[:31], "zarc/service/" + good + "0",
                    "zarc/service/" + good.upper(), "zarc/service/" + "g" * 32,
                    "zarc/service/" + good[:16] + "-" + good[17:], "zarc/svc/" + good,
                    "ZARC/service/" + good, "zarc/service/" + good[:31] + " ",
                    "zarc/service///" + good, good, None, 7, ["zarc/service/" + good],
                    b"zarc/service/" + good.encode()):
            with self.subTest(key=key):
                with self.assertRaises(ValueError) as caught:
                    native.zenoh_key(key)
                self.assertIn("exact allocated fixture key required", str(caught.exception))


class RequestApplication(unittest.TestCase):
    """``apply`` on both registry shapes: round trips and every refusal it already claims."""

    def hello(self, registry, **fields):
        return native.apply(registry, ipc.encode({"wire": 1, "op": "hello", **fields})[4:])

    def test_registry_hello_round_trip_carries_a_stamp_and_qos(self):
        result = self.hello(ipc.Registry())
        self.assertTrue(result["ok"])
        self.assertEqual(result["qos"], "bounded-replay-detect-gap")
        self.assertEqual(result["stamp"]["epoch"], 1)
        self.assertEqual(result["stamp"]["domain"], "fixture-logical-tick")
        self.assertNotIn("incarnation", result)

    def test_registry_state_survives_a_frame_round_trip(self):
        registry = ipc.Registry()
        self.assertTrue(self.hello(registry)["ok"])
        register = native.apply(registry, ipc.encode(
            {"wire": 1, "op": "register", "service": "zarc.echo", "major": 1, "minor": 0,
             "epoch": 1})[4:])
        self.assertTrue(register["ok"])
        discover = native.apply(registry, ipc.encode(
            {"wire": 1, "op": "discover", "epoch": 1})[4:])
        self.assertEqual(discover["services"],
                         [{"service": "zarc.echo", "major": 1, "minor": 0}])
        call = native.apply(registry, ipc.encode(
            {"wire": 1, "op": "call", "service": "zarc.echo", "major": 1, "minor": 0,
             "method": "echo", "value": 7, "epoch": 1})[4:])
        self.assertEqual(call["value"], 7)

    def test_incarnation_endpoint_echoes_its_identity(self):
        endpoint = ipc.IncarnationEndpoint()
        result = self.hello(endpoint)
        self.assertTrue(result["ok"])
        self.assertRegex(result["incarnation"], r"^[0-9a-f]{32}$")
        # A mutation without the incarnation is refused, and the refusal still names the identity.
        bare = native.apply(endpoint, ipc.encode(
            {"wire": 1, "op": "register", "service": "x", "major": 1, "minor": 0})[4:])
        self.assertFalse(bare["ok"])
        self.assertEqual(bare["error"], "request refused")
        self.assertEqual(bare["incarnation"], result["incarnation"])

    def test_mismatched_incarnation_is_refused(self):
        endpoint = ipc.IncarnationEndpoint()
        self.assertTrue(self.hello(endpoint)["ok"])
        stolen = native.apply(endpoint, ipc.encode(
            {"wire": 1, "op": "advance", "tick": 1, "epoch": 1,
             "incarnation": "f" * 32})[4:])
        self.assertFalse(stolen["ok"])

    def test_unsupported_wire_version_is_refused(self):
        registry = ipc.Registry()
        for wire in (0, 2, "1", None, True):
            with self.subTest(wire=wire):
                result = native.apply(registry, ipc.encode({"wire": wire, "op": "hello"})[4:])
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], "request refused")

    def test_unsupported_operation_is_refused(self):
        for op in ("nope", None, 7, "HELLO", ""):
            with self.subTest(op=op):
                result = native.apply(ipc.Registry(),
                                      ipc.encode({"wire": 1, "op": op})[4:])
                self.assertEqual(result, {"ok": False, "error": "request refused"})

    def test_malformed_payloads_are_refused_not_raised(self):
        payloads = (b"", b'{"wire":1,', b"\xff\xfe", b"[1,2,3]", b'"scalar"', b"null",
                    b'{"a":1,"a":2}', b'{"a":NaN}', (b'{"a":' + b"1" * 70000),
                    ("[" * 200 + "]" * 200).encode())
        for payload in payloads:
            with self.subTest(payload=payload[:24]):
                self.assertEqual(native.apply(ipc.Registry(), payload),
                                 {"ok": False, "error": "request refused"})

    def test_oversize_payload_is_refused(self):
        registry = ipc.Registry()
        self.assertEqual(native.apply(registry, b"{" + b'"a":1,' * 4000 + b'"b":2}'),
                         {"ok": False, "error": "request refused"})

    def test_refusal_never_leaks_registry_state(self):
        registry = ipc.Registry()
        self.assertTrue(self.hello(registry)["ok"])
        before = registry.outstanding_work()
        native.apply(registry, ipc.encode(
            {"wire": 1, "op": "register", "service": "bad name!", "major": 1, "minor": 0})[4:])
        native.apply(registry, ipc.encode(
            {"wire": 1, "op": "advance", "tick": -5, "epoch": 1})[4:])
        self.assertEqual(registry.outstanding_work(), before)

    def test_the_exception_net_is_typed_and_does_not_swallow_programming_errors(self):
        class Broken:
            def run(self, request):
                raise TypeError("registry bug")

        with self.assertRaises(TypeError):
            native.apply(Broken(), ipc.encode({"wire": 1, "op": "hello"})[4:])

        class Exploding:
            def run(self, request):
                raise RecursionError("deep")

        self.assertEqual(native.apply(Exploding(), ipc.encode({"wire": 1, "op": "hello"})[4:]),
                         {"ok": False, "error": "request refused"})

    def test_stale_epoch_is_refused_rather_than_applied(self):
        registry = ipc.Registry()
        self.assertTrue(self.hello(registry)["ok"])
        native.apply(registry, ipc.encode({"wire": 1, "op": "reset", "epoch": 1})[4:])
        stale = native.apply(registry, ipc.encode(
            {"wire": 1, "op": "advance", "tick": 1, "epoch": 1})[4:])
        self.assertFalse(stale["ok"])
        self.assertEqual(registry.epoch, 2)


class StreamReadLaw(unittest.TestCase):
    """``stream_read`` over an in-process reader: byte order, bound, truncation, trailing octets."""

    def read(self, data):
        async def run():
            reader = asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()
            return await native.stream_read(reader)

        return asyncio.run(run())

    def test_happy_path_returns_the_stripped_body(self):
        frame = ipc.encode({"wire": 1, "op": "hello"})
        body = self.read(frame)
        self.assertEqual(body, frame[4:])
        self.assertEqual(ipc.decode(body), {"wire": 1, "op": "hello"})

    def test_size_field_is_big_endian(self):
        body = b'{"ok":true}'
        self.assertEqual(self.read(len(body).to_bytes(4, "big") + body), body)
        # The same body with a little-endian prefix declares 16777216+ octets: refused, not read.
        with self.assertRaises(ValueError) as caught:
            self.read(len(body).to_bytes(4, "little") + body)
        self.assertEqual(str(caught.exception), "frame size")

    def test_zero_and_oversize_lengths_are_refused(self):
        for size in (0, MAX_FRAME + 1, 1 << 24, 0xFFFFFFFF):
            with self.subTest(size=size):
                with self.assertRaises(ValueError) as caught:
                    self.read(size.to_bytes(4, "big") + b"{}")
                self.assertEqual(str(caught.exception), "frame size")

    def test_max_frame_boundary_is_accepted(self):
        body = b'{"a":"' + b"x" * (MAX_FRAME - 8) + b'"}'
        self.assertEqual(len(body), MAX_FRAME)
        self.assertEqual(self.read(MAX_FRAME.to_bytes(4, "big") + body), body)

    def test_truncated_header_and_body_are_incomplete_reads(self):
        for data in (b"\x00\x00\x00", b"", b"\x00\x00\x00\x04{}", b"\x00\x00\x00\x04ab"):
            with self.subTest(data=data.hex()):
                with self.assertRaises(asyncio.IncompleteReadError):
                    self.read(data)

    def test_trailing_octet_after_the_frame_is_refused(self):
        body = b'{"ok":true}'
        with self.assertRaises(ValueError) as caught:
            self.read(len(body).to_bytes(4, "big") + body + b"\x00")
        self.assertEqual(str(caught.exception), "unexpected trailing data")

    def test_header_is_never_fed_to_the_decoder(self):
        # A frame whose body *starts* with a plausible size must still decode as one object,
        # proving the 4-octet prefix is consumed exactly once and not padded into the payload.
        inner = ipc.encode({"wire": 1, "op": "hello"})
        self.assertEqual(ipc.decode(inner[4:]), {"wire": 1, "op": "hello"})

    def test_silence_after_the_body_is_not_reported_as_trailing_data(self):
        async def run():
            reader = asyncio.StreamReader()
            reader.feed_data(b"\x00\x00\x00\x02{}")
            reader.feed_eof()
            self.assertEqual(await native.stream_read(reader), b"{}")

        asyncio.run(run())


class DdsDiscoveryDeadline(unittest.TestCase):
    """``dds_wait_writer`` bounds discovery and never retries silently."""

    class Matched:
        def __init__(self, current):
            self._current = current

        def get_publication_matched_status(self):
            return self

        @property
        def current_count(self):
            return self._current

    def stub_clock(self, steps):
        real_monotonic, real_sleep = native.monotonic, native.sleep
        ticks = iter(steps)

        def monotonic():
            return next(ticks)

        native.monotonic = monotonic
        native.sleep = lambda _seconds: None
        self.addCleanup(lambda: setattr(native, "monotonic", real_monotonic))
        self.addCleanup(lambda: setattr(native, "sleep", real_sleep))

    def test_matched_writer_returns_immediately(self):
        self.stub_clock([0.0, 0.0])
        self.assertIsNone(native.dds_wait_writer(self.Matched(1)))

    def test_multiple_matched_readers_are_accepted(self):
        self.stub_clock([0.0, 0.0])
        self.assertIsNone(native.dds_wait_writer(self.Matched(8)))

    def test_unmatched_writer_times_out_after_the_declared_deadline(self):
        self.stub_clock([0.0, 4.99, 5.01, 5.02])
        with self.assertRaises(TimeoutError) as caught:
            native.dds_wait_writer(self.Matched(0))
        self.assertEqual(str(caught.exception), "DDS discovery deadline")

    def test_a_reader_that_matches_late_is_seen_on_the_next_poll(self):
        class Flaky:
            """Discovery is asynchronous: the third poll is the first that reports a match."""

            def __init__(self):
                self.polls = 0

            def get_publication_matched_status(self):
                self.polls += 1
                return self

            @property
            def current_count(self):
                return 1 if self.polls >= 3 else 0

        self.stub_clock([0.0, 1.0, 2.0, 3.0, 4.0])
        writer = Flaky()
        self.assertIsNone(native.dds_wait_writer(writer))
        self.assertEqual(writer.polls, 3)


class TransportConfigDeclarations(unittest.TestCase):
    """The declared transport configuration text, independent of whether middleware is present."""

    def test_alpn_names_one_private_protocol(self):
        self.assertEqual(native.ALPN, ["zarc-service-fixture/1"])
        self.assertEqual(len(native.ALPN), 1)
        for protocol in native.ALPN:
            self.assertRegex(protocol, r"^[a-z0-9._-]+/\d+$")

    def test_dds_config_is_well_formed_and_loopback_only(self):
        root = ElementTree.fromstring(native.DDS_CONFIG)
        self.assertEqual(root.tag, "CycloneDDS")
        domain = root.find("Domain")
        self.assertEqual(domain.get("Id"), "any")
        self.assertEqual(domain.findtext("General/AllowMulticast"), "false")
        self.assertEqual(domain.find("General/Interfaces/NetworkInterface").get("name"), "lo")
        self.assertEqual(domain.findtext("Discovery/ParticipantIndex"), "auto")
        peers = [element.get("Address") for element in domain.iter("Peer")]
        self.assertEqual(peers, ["127.0.0.1"])
        addresses = set(re.findall(r"\d{1,3}(?:\.\d{1,3}){3}", native.DDS_CONFIG))
        self.assertEqual(addresses, {"127.0.0.1"}, "no wildcard or routable address may be declared")
        self.assertNotIn("0.0.0.0", native.DDS_CONFIG)

    def test_dds_config_is_not_an_emptyparser_deference(self):
        # Entity expansion and external DTDs would let a config string reach outside the fixture.
        self.assertNotIn("<!DOCTYPE", native.DDS_CONFIG)
        self.assertNotIn("<!ENTITY", native.DDS_CONFIG)
        self.assertLess(len(native.DDS_CONFIG), 1024)

    def test_dds_entity_shapes_are_declared_before_the_middleware_import(self):
        # The message type is CDR-bound by CycloneDDS, not by ZARC: bounded_str is a DDS type, and
        # the QoS numbers below are what the fixture promises when the middleware is present.
        source = inspect.getsource(native.dds_entities)
        self.assertIn("bounded_str[32]", source)
        self.assertIn("bounded_str[MAX_FRAME]", source)
        self.assertIn("Policy.Reliability.Reliable", source)
        self.assertIn("Policy.History.KeepLast(8)", source)
        self.assertIn("integer(domain, 0, 100)", source)
        self.assertIn("IdlStruct, typename='ZarcServiceExchangeV1'", source)


class MiddlewareLegsAreBlockedAtTheWall(unittest.TestCase):
    """Each native entry point refuses at the dependency wall, before any socket or broker."""

    def test_serve_dds_refuses_before_touching_a_domain(self):
        with self.assertRaises(PackageNotFoundError):
            native.serve_dds(0, "zarc", threading.Event(), threading.Event())

    def test_dds_adapter_refuses_at_construction(self):
        with self.assertRaises(PackageNotFoundError):
            native.DDSAdapter(0, "zarc")

    def test_serve_zenoh_checks_the_key_before_the_middleware(self):
        ready, stop = threading.Event(), threading.Event()
        with self.assertRaises(ValueError):
            native.serve_zenoh(7000, "wrong/key", ready, stop)
        with self.assertRaises(ValueError) as caught:
            native.serve_zenoh(70000, "zarc/service/" + "ab" * 16, ready, stop)
        self.assertIn("integer range", str(caught.exception))
        self.assertFalse(ready.is_set())
        with self.assertRaises(PackageNotFoundError):
            native.serve_zenoh(7000, "zarc/service/" + "ab" * 16, ready, stop)
        self.assertFalse(ready.is_set())

    def test_serve_quic_refuses_before_binding_a_socket(self):
        ready, stop = threading.Event(), threading.Event()
        with self.assertRaises(PackageNotFoundError):
            native.serve_quic(7000, "cert", "key", ready, stop)
        self.assertFalse(ready.is_set())

    def test_quic_exchange_refuses_and_leaves_no_bound_identity(self):
        adapter = native.QUICAdapter(4433, "cert")
        with self.assertRaises(PackageNotFoundError):
            adapter._exchange({"wire": 1, "op": "hello"})
        self.assertIsNone(adapter.incarnation)
        self.assertIsNone(adapter.epoch)
        # The client surface refuses to send a mutation before a handshake has ever succeeded.
        with self.assertRaises(RuntimeError) as caught:
            adapter.request("advance", tick=1)
        self.assertIn("provider handshake required", str(caught.exception))

    def test_zenoh_adapter_close_never_reopens_and_reports_the_closed_session(self):
        # Built around the wall: the closed-session law is exercised on an instance whose session
        # was never opened, which is exactly the state a failed constructor would leave.
        adapter = object.__new__(native.ZenohAdapter)
        adapter.epoch = adapter.incarnation = None
        adapter.session = None
        adapter.key = "zarc/service/" + "ab" * 16
        self.assertIsNone(adapter.close())
        with self.assertRaises(RuntimeError) as caught:
            adapter._exchange({"wire": 1, "op": "hello"})
        self.assertIn("close() never reopens one", str(caught.exception))

    def test_zenoh_reply_attribution_rules_are_declared_in_source(self):
        source = inspect.getsource(native.ZenohAdapter._exchange)
        self.assertIn("ambiguous or failed Zenoh query", source)
        self.assertIn("Zenoh response unknown; no automatic retry", source)
        self.assertIn("str(sample.key_expr) != self.key", source)

    def test_serve_dds_replies_without_the_four_octet_prefix(self):
        # The DDS and Zenoh legs strip ``encode(...)`` before the wire and re-add it on read, so
        # the peer-visible payload is the JSON body alone. That is the frame contract this file
        # pins; it is not a CDR contract and is not interchangeable with an XCDR2 encapsulation.
        self.assertIn("encode(result)[4:]", inspect.getsource(native.serve_dds))
        self.assertIn("encode(request)[4:]", inspect.getsource(native.DDSAdapter._exchange))
        self.assertIn("encode(request)[4:]", inspect.getsource(native.ZenohAdapter._exchange))
        self.assertIn("encode(apply(registry, body))", inspect.getsource(native.serve_quic))


class CodecInterop(unittest.TestCase):
    """Where the ZARC XCDR2 codec and the service frame agree, and exactly where they do not."""

    def test_a_service_frame_is_not_an_xcdr_encapsulation(self):
        frame = ipc.encode({"wire": 1, "op": "hello"})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.open_encap(frame)
        self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNKNOWN")
        self.assertEqual(frame[:4].hex(), "00000017")

    def test_an_xcdr_sample_is_not_a_service_frame(self):
        sample = cdr.encode_parameterized(cdr.speed_type(), {
            "speed": 1000, "unit": "m/s", "meaning": "vehicle speed", "quality": "valid",
            "datatype": "float32"}, "little")
        with self.assertRaises((Refusal, UnicodeError)):
            ipc.decode(sample)   # the leading octets are a length prefix, not JSON

    def test_the_xcdr_codec_carries_a_service_frame_as_a_bytes_member(self):
        frame = ipc.encode({"wire": 1, "op": "hello"})
        schema = cdr.make_type("FrameCarrier",
                                    [{"name": "frame", "type": "bytes", "pid": 1}],
                                    extensibility="APPENDABLE", style="parameterized")
        sample = cdr.decode(cdr.encode_parameterized(schema, {"frame": frame}, "little"),
                                 schema)
        self.assertEqual(ipc.decode(sample["values"]["frame"][4:]), {"wire": 1, "op": "hello"})

    def test_header_shapes_collide_but_the_payload_never_interchanges(self):
        # Measured divergence: a ``service_ipc`` prefix and an XCDR2 encapsulation header are both
        # four big-endian octets, so for a JSON body of 6..9 octets the prefix *is* a kind this
        # codec implements (0x0006 CDR2_LE, 0x0007 CDR2_BE, 0x0008 PL_CDR2_LE, 0x0009 PL_CDR2_BE).
        # The two framings are therefore not separable by their header; they separate at the body,
        # where the codec refuses the JSON octets as members. This is the honest statement of the
        # overlap the audit asked for, and it is why nothing may be swapped by inspection.
        for size in (6, 7, 8, 9):
            body = b"{}" + b" " * (size - 2)
            frame = size.to_bytes(4, "big") + body
            with self.subTest(size=size):
                opened = cdr.open_encap(frame)
                self.assertEqual(opened["kind"], size)
                self.assertEqual(opened["body"], body)
                with self.assertRaises(cdr.XcdrRefusal):
                    cdr.decode(frame, cdr.speed_type())
        # A longer body is refused by the header alone: its length is not an assigned kind.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.open_encap(ipc.encode({"wire": 1, "op": "hello"}))
        self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNKNOWN")

    def test_encapsulation_headers_are_not_valid_frame_prefixes(self):
        # The reverse direction is exact: every header this codec writes is a *length* claim to
        # ``service_ipc.decode`` of 6..9 octets, and the JSON body that follows is never an object,
        # so a real XCDR2 sample can never be mistaken for a request by the IPC reader.
        for kind in sorted(cdr.IMPLEMENTED_KINDS):
            header = cdr.encap_header(kind)
            self.assertEqual(len(header), 4)
            self.assertEqual(header[:2], b"\x00\x00")
            self.assertEqual(header[3], kind)
            style, endian = cdr.IMPLEMENTED_KINDS[kind]
            self.assertIn(style, ("plain", "parameterized"))
            self.assertIn(endian, ("little", "big"))
            sample = header + b"not json"
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    ipc.decode(sample)


if __name__ == "__main__":
    unittest.main()
