# SPDX-License-Identifier: Apache-2.0
"""Tests for the ZARC DoIP-shaped transport codec and route state machine.

Every exchange runs in-process: encode, decode, and two local kernel sockets created
with ``socket.socketpair()`` (the announcement leg additionally uses a datagram pair).
Nothing here claims interoperability with a real DoIP stack; the wire vectors below are
hand-computed from this module's own wave-brief type table and pinned as literals. All
VINs, GTs, addresses and OEM bytes in this file are synthetic test values named as such.
"""
from __future__ import annotations

import inspect
import socket
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import load_ledger
from engineering.simulation import oaif6_doip_binding as binding
from engineering.simulation import oaif6_doip_transport as doip
from engineering.simulation.oaif6_doip_binding import (
    decode_keyed_diagnostic,
    edition6_key,
    encode_keyed_diagnostic,
    keyed_binding,
    ledger_row,
    register_row,
)
from engineering.simulation.oaif6_doip_transport import (
    DoipConnection,
    DoipRefusal,
    DoipStreamReader,
    PROTOCOL_VERSION,
    build_header,
    decode_message,
    encode_message,
    message_activation_request,
    message_activation_response,
    message_alive_check_request,
    message_alive_check_response,
    message_announcement_request,
    message_diagnostic,
    message_diagnostic_ack,
    message_diagnostic_negative_ack,
    message_diagnostic_positive_ack,
    message_error,
    message_identification_request,
    message_vehicle_announcement,
    parse_header,
    pump_socket,
    TYPE_SHAPES,
)

# The Edition 6 keyed legs resolve their tuple through a bound authority instead of a static
# simulation -> integration import, which the generated layering register does not admit (it
# documents exactly eight such statements at this revision). The module bound here is the real
# ledger authority, so every register read below is the pinned catalogue's own bytes.
binding.bind_ledger_authority(ledger_module)

# Synthetic values, deliberately named. VIN "W1VSYNTH6KA000001" is a fixture string,
# 17 characters of the pinned shape; it is not and must not be read as a real vehicle.
SYNTHETIC_VIN = "W1VSYNTH6KA000001"
SYNTHETIC_GT = b"\x0a\x14\x1e"
ENTITY_ADDRESS = 0x0028
TESTER_ADDRESS = 0x0E80
SECOND_TESTER_ADDRESS = 0x0E81
ECU_TARGET = 0x0F43
# Opaque to this lane: the byte pair is only a carrier; the UDS lane owns meaning.
OPAQUE_USER_DATA = b"\x3e\x00"


def refusal_reason(callable_value):
    """Run a call that must raise DoipRefusal and return the raised refusal."""
    try:
        callable_value()
    except DoipRefusal as refusal:
        return refusal
    raise AssertionError("expected DoipRefusal was not raised")


def make_connection(transport="tcp", clock_box=None, alive_check_seconds=50.0,
                    ack_timeout_seconds=2.0, allowed_targets=None):
    return DoipConnection(entity_address=ENTITY_ADDRESS, vin=SYNTHETIC_VIN, gt=SYNTHETIC_GT,
                          allowed_targets=allowed_targets if allowed_targets is not None
                          else {ECU_TARGET},
                          transport=transport, alive_check_seconds=alive_check_seconds,
                          ack_timeout_seconds=ack_timeout_seconds,
                          clock=(lambda: clock_box[0]) if clock_box is not None else None)


def activate(connection, tester=TESTER_ADDRESS, now=None, oem=b"\x11\x22\x33\x44"):
    raw = message_activation_request(0x00, tester, oem)
    return connection.handle(decode_message(raw), now=now)


class TestHeaderLaw(unittest.TestCase):
    def test_inverse_byte_law_and_header_shape(self):
        self.assertEqual(build_header(0x0005, 9), b"\x02\xfd\x00\x05\x00\x00\x00\x09")
        parsed = parse_header(b"\x02\xfd\x00\x05\x00\x00\x00\x09")
        self.assertEqual(parsed, {"version": PROTOCOL_VERSION, "inverse": 0xFD,
                                  "payload_type": 0x0005, "payload_length": 9})

    def test_version_mismatch_reports_both_values(self):
        refusal = refusal_reason(lambda: parse_header(b"\x03\xfc\x00\x01\x00\x00\x00\x00"))
        self.assertEqual(refusal.reason, "VERSION_MISMATCH")
        self.assertIn("0x03", str(refusal))
        self.assertIn("0x02", str(refusal))

    def test_inverse_byte_inconsistency_refused(self):
        refusal = refusal_reason(lambda: parse_header(b"\x02\xfe\x00\x01\x00\x00\x00\x00"))
        self.assertEqual(refusal.reason, "HEADER_INVERSE_MISMATCH")

    def test_header_size_refused(self):
        refusal = refusal_reason(lambda: parse_header(b"\x02\xfd\x00"))
        self.assertEqual(refusal.reason, "HEADER_SIZE")

    def test_unknown_payload_type_refused(self):
        refusal = refusal_reason(lambda: parse_header(b"\x02\xfd\x12\x34\x00\x00\x00\x00"))
        self.assertEqual(refusal.reason, "UNKNOWN_PAYLOAD_TYPE")
        self.assertIn("0x1234", str(refusal))

    def test_length_disagreeing_with_buffer_refused(self):
        short = message_activation_request(0x00, TESTER_ADDRESS, b"\x00" * 4)
        refusal = refusal_reason(lambda: decode_message(short[:12]))
        self.assertEqual(refusal.reason, "PAYLOAD_LENGTH_MISMATCH")

    def test_encode_rejects_shape_violations(self):
        refusal = refusal_reason(lambda: encode_message(0x0006, b"\x00" * 8))
        self.assertEqual(refusal.reason, "PAYLOAD_SHAPE")
        refusal = refusal_reason(lambda: build_header(0x7777, 0))
        self.assertEqual(refusal.reason, "UNKNOWN_PAYLOAD_TYPE")


class TestExactWireVectors(unittest.TestCase):
    """Hand-computed bytes, pinned so the codec is tested rather than self-consistent."""

    def test_identification_request_vector(self):
        self.assertEqual(message_identification_request(),
                         b"\x02\xfd\x00\x01\x00\x00\x00\x00")

    def test_routing_activation_request_vector(self):
        expected = (b"\x02\xfd\x00\x05\x00\x00\x00\x09"  # header, 9-byte payload
                    b"\x00"                              # activation type default
                    b"\x0e\x80"                          # tester 0x0E80
                    b"\x00\x00"                          # reserved zero
                    b"\x00\x00\x00\x00")                 # oem data
        self.assertEqual(message_activation_request(0x00, TESTER_ADDRESS, b"\x00\x00\x00\x00"),
                         expected)

    def test_routing_activation_response_vector(self):
        expected = (b"\x02\xfd\x00\x06\x00\x00\x00\x09"
                    b"\x00\x28"                          # entity 0x0028
                    b"\x0e\x80"                          # tester 0x0E80
                    b"\x00"                              # requested type
                    b"\x10"                              # accepted
                    b"\x00\x00\x00")                     # reserved
        self.assertEqual(message_activation_response(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00, 0x10),
                         expected)

    def test_diagnostic_message_vector(self):
        expected = (b"\x02\xfd\x00\x03\x00\x00\x00\x07"
                    b"\x0e\x80\x0f\x43"                  # SA -> TA
                    b"\x01"                              # ack required
                    b"\x3e\x00")                         # opaque bytes
        self.assertEqual(message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, True),
                         expected)

    def test_alive_check_vectors(self):
        self.assertEqual(message_alive_check_request(TESTER_ADDRESS),
                         b"\x02\xfd\x00\x07\x00\x00\x00\x02\x0e\x80")
        self.assertEqual(message_alive_check_response(ENTITY_ADDRESS),
                         b"\x02\xfd\x00\x08\x00\x00\x00\x02\x00\x28")

    def test_vehicle_announcement_vector(self):
        vin_bytes = b"W1VSYNTH6KA000001"  # synthetic, pinned 17-char shape
        self.assertEqual(len(vin_bytes), 17)
        expected = (b"\x02\xfd\x00\x02\x00\x00\x00\x16"   # 22-byte payload
                    + vin_bytes + b"\x0a\x14\x1e" + b"\x00\x28")
        self.assertEqual(message_vehicle_announcement(SYNTHETIC_VIN, SYNTHETIC_GT, ENTITY_ADDRESS),
                         expected)

    def test_ack_and_error_vectors(self):
        self.assertEqual(message_diagnostic_ack(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00),
                         b"\x02\xfd\x00\x04\x00\x00\x00\x05\x00\x28\x0e\x80\x00")
        self.assertEqual(message_diagnostic_positive_ack(TESTER_ADDRESS, ENTITY_ADDRESS),
                         b"\x02\xfd\x40\x01\x00\x00\x00\x04\x0e\x80\x00\x28")
        self.assertEqual(message_diagnostic_negative_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x02),
                         b"\x02\xfd\x40\x04\x00\x00\x00\x05\x0e\x80\x00\x28\x02")
        self.assertEqual(message_error(0x02, TESTER_ADDRESS),
                         b"\x02\xfd\x00\x09\x00\x00\x00\x03\x02\x0e\x80")


class TestRoundTrip(unittest.TestCase):
    def test_every_type_round_trips(self):
        samples = {
            0x0000: message_announcement_request(),
            0x0001: message_identification_request(),
            0x0002: message_vehicle_announcement(SYNTHETIC_VIN, SYNTHETIC_GT, ENTITY_ADDRESS),
            0x0003: message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, True),
            0x0004: message_diagnostic_ack(ENTITY_ADDRESS, TESTER_ADDRESS),
            0x0005: message_activation_request(0x00, TESTER_ADDRESS, b"\xab\xcd\xef\x01"),
            0x0006: message_activation_response(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00, 0x10),
            0x0007: message_alive_check_request(TESTER_ADDRESS),
            0x0008: message_alive_check_response(ENTITY_ADDRESS),
            0x0009: message_error(0x00),
            0x4001: message_diagnostic_positive_ack(TESTER_ADDRESS, ENTITY_ADDRESS),
            0x4004: message_diagnostic_negative_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x01),
        }
        self.assertEqual(sorted(samples), sorted(TYPE_SHAPES))
        for payload_type, raw in samples.items():
            decoded = decode_message(raw)
            self.assertEqual(decoded["payload_type"], payload_type)
            self.assertEqual(decoded["payload"], raw[8:])
            self.assertEqual(encode_message(payload_type, decoded["payload"]), raw)

    def test_opaque_user_data_survives_byte_for_byte(self):
        for user_data in (b"\x22\xf1\x00\x55", b"\x00", bytes(range(64))):
            decoded = decode_message(message_diagnostic(TESTER_ADDRESS, ECU_TARGET, user_data, False))
            self.assertEqual(decoded["user_data"], user_data)
            self.assertNotIn("uds_service", decoded)
            self.assertEqual(decoded["user_data_scope"], "USER_DATA_OPAQUE_NO_UDS_PARSING")


class TestVinGtLaw(unittest.TestCase):
    def test_vin_shape_refusals(self):
        for bad in ("W1VSYNTH6KA00001",           # 16 chars
                    "W1VSYNTH6KA0000012",         # 18 chars
                    "w1vsynth6ka000001",          # lowercase
                    "W1VSINTH6KA00000A",          # forbidden letter I
                    "W1VSYNTH6KO00000A",          # forbidden letter O
                    "W1VSYNTH6KQ00000A",          # forbidden letter Q
                    "W1VSYNTH6KA00000Ä"):        # non-ASCII
            refusal = refusal_reason(
                lambda bad=bad: message_vehicle_announcement(bad, SYNTHETIC_GT, ENTITY_ADDRESS))
            self.assertEqual(refusal.reason, "VIN_SHAPE")

    def test_gt_length_law(self):
        for bad in (b"\x0a\x14", b"\x0a\x14\x1e\x05", "ab"):
            refusal = refusal_reason(
                lambda bad=bad: message_vehicle_announcement(SYNTHETIC_VIN, bad, ENTITY_ADDRESS))
            self.assertEqual(refusal.reason, "GT_LENGTH")

    def test_announcement_decode_refuses_malformed_vin_on_wire(self):
        raw = (b"\x02\xfd\x00\x02\x00\x00\x00\x16" + b"lowercasevin12345"
               + b"\x00\x01\x02" + b"\x00\x28")
        refusal = refusal_reason(lambda: decode_message(raw))
        self.assertEqual(refusal.reason, "VIN_SHAPE")

    def test_reserved_and_flag_laws(self):
        bad_activation = (b"\x02\xfd\x00\x05\x00\x00\x00\x09"
                          b"\x00\x0e\x80\x11\x22\x00\x00\x00\x00")
        refusal = refusal_reason(lambda: decode_message(bad_activation))
        self.assertEqual(refusal.reason, "RESERVED_NONZERO")
        bad_flag = (b"\x02\xfd\x00\x03\x00\x00\x00\x06"
                    b"\x0e\x80\x0f\x43\x02\x3e")
        refusal = refusal_reason(lambda: decode_message(bad_flag))
        self.assertEqual(refusal.reason, "FLAG_RANGE")
        bad_reason = (b"\x02\xfd\x40\x04\x00\x00\x00\x05"
                      b"\x0e\x80\x00\x28\x77")
        refusal = refusal_reason(lambda: decode_message(bad_reason))
        self.assertEqual(refusal.reason, "VALUE_UNNAMED")


class TestStreamReader(unittest.TestCase):
    def build_triple(self):
        return (message_identification_request()
                + message_alive_check_request(TESTER_ADDRESS)
                + message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, False))

    def test_split_header_and_multiple_messages(self):
        reader = DoipStreamReader()
        wire = self.build_triple()
        got = []
        for start in range(0, len(wire), 3):        # headers split across feeds
            reader.feed(wire[start:start + 3])
            got.extend(reader.pop_all())
        self.assertEqual([m["payload_type"] for m in got], [0x0001, 0x0007, 0x0003])
        self.assertEqual(reader.pending_bytes(), 0)

    def test_partial_message_waits(self):
        reader = DoipStreamReader()
        reader.feed(b"\x02\xfd\x00\x03\x00\x00\x00")
        self.assertIsNone(reader.pop())
        reader.feed(b"\x07")
        self.assertIsNone(reader.pop())             # header complete, payload still short
        reader.feed(b"\x0e\x80\x0f\x43\x00\x3e\x00")
        message = reader.pop()
        self.assertEqual(message["payload_type"], 0x0003)
        self.assertEqual(message["user_data"], b"\x3e\x00")

    def test_socketpair_splits_header_across_kernel_reads(self):
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            tester_side.settimeout(5)
            wire = self.build_triple()
            for start in range(0, len(wire), 7):    # odd writes across the kernel buffer
                tester_side.sendall(wire[start:start + 7])
            reader = DoipStreamReader()
            got = pump_socket(entity_side, reader, expect=3, chunk_size=3)
            self.assertEqual([m["payload_type"] for m in got], [0x0001, 0x0007, 0x0003])

    def test_truncated_stream_refused(self):
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            tester_side.sendall(message_alive_check_request(TESTER_ADDRESS)[:5])
            tester_side.shutdown(socket.SHUT_WR)
            refusal = refusal_reason(
                lambda: pump_socket(entity_side, DoipStreamReader(), expect=1, chunk_size=2))
            self.assertEqual(refusal.reason, "STREAM_TRUNCATED")


class TestRouteStateMachine(unittest.TestCase):
    def test_announcement_over_loopback_udp(self):
        # Datagram leg: an in-process UDP socket bound to loopback on an ephemeral port.
        entity_side = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tester_side = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with entity_side, tester_side:
            entity_side.bind(("127.0.0.1", 0))
            entity_side.settimeout(5)
            tester_side.sendto(message_identification_request(), entity_side.getsockname())
            connection = make_connection(transport="udp")
            raw, _addr = entity_side.recvfrom(4096)
            record = connection.handle(decode_message(raw))
            self.assertEqual(record["kind"], "announcement_response")
            self.assertEqual(record["bytes"],
                             message_vehicle_announcement(SYNTHETIC_VIN, SYNTHETIC_GT,
                                                          ENTITY_ADDRESS))
            tester_side.sendto(record["bytes"], entity_side.getsockname())
            echoed, _addr = entity_side.recvfrom(4096)
            self.assertEqual(decode_message(echoed)["vin"], SYNTHETIC_VIN)

    def test_diagnostic_before_activation_refused(self):
        connection = make_connection()
        refusal = refusal_reason(lambda: connection.handle(
            decode_message(message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA))))
        self.assertEqual(refusal.reason, "DIAGNOSTIC_BEFORE_ACTIVATION")

    def test_activation_without_tcp_refused(self):
        connection = make_connection(transport="udp")
        refusal = refusal_reason(lambda: connection.handle(
            decode_message(message_activation_request(0x00, TESTER_ADDRESS, b"\x00" * 4))))
        self.assertEqual(refusal.reason, "ACTIVATION_REQUIRES_TCP")

    def test_activation_precedes_diagnostics_and_wrong_sources(self):
        connection = make_connection()
        record = activate(connection, now=1000.0)
        self.assertEqual(record["kind"], "routing_activation_response")
        self.assertEqual(connection.state, "ROUTE_ACTIVE")
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(SECOND_TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA)), now=1001.0))
        self.assertEqual(refusal.reason, "WRONG_SOURCE_ADDRESS")
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, 0x1234, OPAQUE_USER_DATA)), now=1001.0))
        self.assertEqual(refusal.reason, "UNKNOWN_TARGET")
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, TESTER_ADDRESS, OPAQUE_USER_DATA)), now=1001.0))
        self.assertEqual(refusal.reason, "PAIR_CONTRADICTS_ACTIVATION")

    def test_reactivation_with_different_tester(self):
        connection = make_connection()
        activate(connection, tester=TESTER_ADDRESS, now=1000.0)
        second = activate(connection, tester=SECOND_TESTER_ADDRESS, now=1001.0)
        self.assertEqual(second["replaced_tester"], TESTER_ADDRESS)
        self.assertEqual(second["tester_address"], SECOND_TESTER_ADDRESS)
        self.assertEqual(connection.route_epoch, 2)
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA)), now=1002.0))
        self.assertEqual(refusal.reason, "WRONG_SOURCE_ADDRESS")
        kept = connection.handle(decode_message(
            message_diagnostic(SECOND_TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA)), now=1002.0)
        self.assertEqual(kept["kind"], "diagnostic_accepted")

    def test_alive_check_timeout_semantics_are_data(self):
        clock_box = [1000.0]
        connection = make_connection(clock_box=clock_box, alive_check_seconds=50.0)
        activate(connection, now=1000.0)
        status = connection.status(1010.0)
        self.assertTrue(status["tester_present"])
        self.assertEqual(status["alive_check_seconds"], 50.0)
        clock_box[0] = 1050.0
        first = connection.expire()
        self.assertEqual(first["kind"], "alive_check_request")
        self.assertEqual(first["bytes"], message_alive_check_request(TESTER_ADDRESS))
        kept = connection.handle(decode_message(message_alive_check_response(ENTITY_ADDRESS)))
        self.assertEqual(kept["kind"], "route_kept_alive")
        self.assertTrue(connection.status()["tester_present"])
        clock_box[0] = 1201.0
        request_again = connection.expire()
        self.assertEqual(request_again["kind"], "alive_check_request")
        closed = connection.expire()
        self.assertEqual(closed["kind"], "route_closed")
        self.assertEqual(closed["reason"], "ALIVE_CHECK_TIMEOUT")
        self.assertEqual(connection.state, "AWAITING_ACTIVATION")
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA))))
        self.assertEqual(refusal.reason, "DIAGNOSTIC_BEFORE_ACTIVATION")

    def test_ack_lifecycle_and_timeout(self):
        clock_box = [2000.0]
        connection = make_connection(clock_box=clock_box, ack_timeout_seconds=2.0)
        activate(connection, now=2000.0)
        record = connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, True)), now=2000.0)
        self.assertEqual(record["ack_bytes"],
                         message_diagnostic_ack(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00))
        self.assertEqual(record["ack_deadline"], 2002.0)
        clock_box[0] = 2003.0
        refusal = refusal_reason(connection.expire)
        self.assertEqual(refusal.reason, "ACK_TIMEOUT")
        # Re-activate and confirm an observed ack clears the pending timer instead.
        activate(connection, now=2010.0)
        connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, True)), now=2010.0)
        acked = connection.handle(decode_message(
            message_diagnostic_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x00)), now=2010.5)
        self.assertEqual(acked["kind"], "ack_observed")
        self.assertEqual(connection.expire(2013.0)["kind"], "alive_check_request"
                         if 2013.0 - 2010.5 >= connection.alive_check_seconds else "within_window")

    def test_negative_ack_is_observed_on_active_route(self):
        connection = make_connection()
        activate(connection, now=10.0)
        record = connection.handle(decode_message(
            message_diagnostic_negative_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x02)), now=11.0)
        self.assertEqual(record["kind"], "ack_observed")
        self.assertEqual(record["status"]["activated_tester"], TESTER_ADDRESS)

    def test_udp_carries_no_diagnostic_leg(self):
        connection = make_connection(transport="udp")
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA))))
        self.assertEqual(refusal.reason, "DIAGNOSTIC_REQUIRES_TCP")

    def test_foreign_vin_announcement_and_alive_check_echo_laws(self):
        connection = make_connection()
        refusal = refusal_reason(lambda: connection.handle(decode_message(
            message_vehicle_announcement("W1VSYNTH6KA999999", SYNTHETIC_GT, 0x0029))))
        self.assertEqual(refusal.reason, "VIN_MISMATCH")   # synthetic foreign fixture VIN
        activate(connection, now=10.0)
        refusal = refusal_reason(lambda: connection.handle(
            decode_message(message_alive_check_response(SECOND_TESTER_ADDRESS)), now=11.0))
        self.assertEqual(refusal.reason, "ALIVE_CHECK_MISMATCH")
        refusal = refusal_reason(lambda: connection.handle(
            decode_message(message_alive_check_request(SECOND_TESTER_ADDRESS)), now=12.0))
        self.assertEqual(refusal.reason, "WRONG_SOURCE_ADDRESS")


class TestSocketExchange(unittest.TestCase):
    def test_full_activation_diagnostic_exchange_over_socketpair(self):
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            tester_side.settimeout(5)
            connection = make_connection()
            reader = DoipStreamReader()
            tester_side.sendall(message_activation_request(0x00, TESTER_ADDRESS,
                                                           b"\x11\x22\x33\x44"))
            inbound = pump_socket(entity_side, reader, expect=1, chunk_size=2)
            reply = connection.handle(inbound[0])
            entity_side.sendall(reply["bytes"])
            outbound = pump_socket(tester_side, DoipStreamReader(), expect=1, chunk_size=5)
            self.assertEqual(outbound[0]["payload_type"], 0x0006)
            self.assertEqual(outbound[0]["response_code_name"], "accepted")
            self.assertEqual(outbound[0]["tester_address"], TESTER_ADDRESS)
            tester_side.sendall(message_diagnostic(TESTER_ADDRESS, ECU_TARGET,
                                                   OPAQUE_USER_DATA, True))
            inbound = pump_socket(entity_side, reader, expect=1, chunk_size=3)
            record = connection.handle(inbound[0])
            entity_side.sendall(record["ack_bytes"])
            outbound = pump_socket(tester_side, DoipStreamReader(), expect=1, chunk_size=4)
            self.assertEqual(outbound[0]["payload_type"], 0x0004)
            self.assertEqual(outbound[0]["payload"],
                             message_diagnostic_ack(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00)[8:])


class TestEdition6Keying(unittest.TestCase):
    """The exchange is keyed to the pinned E6I-09-DOIP ledger row, read at test time."""

    def doip_row(self):
        rows = [row for row in load_ledger()["rows"] if row.get("id") == "E6I-09-DOIP"]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_ledger_tuple_survives_encode_transport_decode(self):
        row = self.doip_row()
        key = edition6_key(row)
        self.assertEqual((key["target"], key["edition"]), ("DoIP", "ISO 13400-2:2019"))
        self.assertEqual(key["datatype"], "uint16")
        selector_value = int(key["selector"])          # 1234 -> uint16 0x04D2
        raw, _key = encode_keyed_diagnostic(row, selector_value, OPAQUE_USER_DATA,
                                            TESTER_ADDRESS, ECU_TARGET)
        # Hand-computed: header(3|9) + SA 0E80 + TA 0F43 + flag 01 + selector 04D2 + 3E00.
        self.assertEqual(raw, bytes.fromhex("02fd0003000000090e800f430104d23e00"))
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            tester_side.settimeout(5)
            tester_side.sendall(raw)
            messages = pump_socket(entity_side, DoipStreamReader(), expect=1, chunk_size=3)
        recovered = decode_keyed_diagnostic(row, messages[0])
        self.assertEqual(recovered["selector"], key["selector"])
        self.assertEqual(recovered["member"], key["member"])
        self.assertEqual(recovered["unit"], key["unit"])
        self.assertEqual(recovered["target"], key["target"])
        self.assertEqual(recovered["edition"], key["edition"])
        self.assertEqual(recovered["user_data_remainder"], OPAQUE_USER_DATA)

    def test_keying_refuses_value_disagreeing_with_row(self):
        row = self.doip_row()
        refusal = refusal_reason(lambda: encode_keyed_diagnostic(row, 4321, OPAQUE_USER_DATA,
                                                                 TESTER_ADDRESS, ECU_TARGET))
        self.assertEqual(refusal.reason, "KEY_SELECTOR")
        forged = dict(row, selector="")
        refusal = refusal_reason(lambda: edition6_key(forged))
        self.assertEqual(refusal.reason, "LEDGER_FIELD")

    def test_keyed_wire_bytes_enter_active_route(self):
        row = self.doip_row()
        raw, _key = encode_keyed_diagnostic(row, int(row["selector"]), OPAQUE_USER_DATA,
                                            TESTER_ADDRESS, ECU_TARGET)
        connection = make_connection()
        activate(connection, now=5.0)
        record = connection.handle(decode_message(raw), now=6.0)
        self.assertEqual(record["kind"], "diagnostic_accepted")
        self.assertEqual(decode_keyed_diagnostic(row, decode_message(raw))["selector"],
                         row["selector"])


def connection_with(**overrides):
    """A DoipConnection on the pinned synthetic fixture identity, with one argument replaced.

    The override is what the constructor's own guard is supposed to refuse, so every other
    argument stays legal; ``clock`` defaults to a monotonic box the test can move.
    """
    kwargs = {"entity_address": ENTITY_ADDRESS, "vin": SYNTHETIC_VIN, "gt": SYNTHETIC_GT,
              "allowed_targets": {ECU_TARGET}, "transport": "tcp",
              "alive_check_seconds": 50.0, "ack_timeout_seconds": 2.0}
    kwargs.update(overrides)
    if "clock" not in kwargs:
        box = [0.0]
        kwargs["clock"] = lambda: box[0]
    return DoipConnection(**kwargs)


# --- refusal closure: one test per untested guard site ---------------------------------
# Each method below drives the smallest input that reaches one named guard in the codec,
# asserts the machine token, and asserts the refusal text names the offending operand so a
# swapped-token or re-ordered-argument regression cannot pass. All values stay synthetic.

class TestFieldRangeLaws(unittest.TestCase):
    """Field-level guards that fire before any header, stream or socket is involved."""

    def test_uint16_address_overflow_names_the_offending_field(self):
        refusal = refusal_reason(
            lambda: message_activation_request(0x00, 65536, b"\x11\x22\x33\x44"))
        self.assertEqual(refusal.reason, "ADDRESS_RANGE")
        self.assertIn("tester_address", str(refusal))
        self.assertIn("65536", str(refusal))

    def test_entity_address_overflow_is_refused_by_the_connection_constructor(self):
        refusal = refusal_reason(lambda: connection_with(entity_address=0x10000))
        self.assertEqual(refusal.reason, "ADDRESS_RANGE")
        self.assertIn("entity_address", str(refusal))
        self.assertIn("0..65535", str(refusal))

    def test_oem_data_of_the_wrong_extent_is_refused(self):
        refusal = refusal_reason(
            lambda: message_activation_request(0x00, TESTER_ADDRESS, b"\x11\x22\x33"))
        self.assertEqual(refusal.reason, "FIELD_SIZE")
        self.assertIn("oem_data", str(refusal))
        self.assertIn("expected exactly 4 bytes", str(refusal))

    def test_empty_opaque_user_data_is_refused(self):
        refusal = refusal_reason(
            lambda: message_diagnostic(TESTER_ADDRESS, ECU_TARGET, b"", False))
        self.assertEqual(refusal.reason, "USER_DATA_RANGE")
        self.assertIn("user_data", str(refusal))
        self.assertIn("1..4096", str(refusal))

    def test_user_data_one_byte_past_the_codec_bound_is_refused(self):
        refusal = refusal_reason(lambda: message_diagnostic(
            TESTER_ADDRESS, ECU_TARGET, b"\x3e" * 4097, False))
        self.assertEqual(refusal.reason, "USER_DATA_RANGE")
        self.assertIn("4097", str(refusal))
        self.assertIn("1..4096", str(refusal))

    def test_encoder_refuses_a_declared_length_above_the_codec_bound(self):
        refusal = refusal_reason(lambda: build_header(0x0005, 65536))
        self.assertEqual(refusal.reason, "PAYLOAD_TOO_LARGE")
        self.assertIn("65536", str(refusal))
        self.assertIn("65535", str(refusal))

    def test_decoder_refuses_a_wire_length_above_the_codec_bound(self):
        refusal = refusal_reason(lambda: parse_header(b"\x02\xfd\x00\x05\x00\x01\x00\x00"))
        self.assertEqual(refusal.reason, "PAYLOAD_TOO_LARGE")
        self.assertIn("declared payload length 65536", str(refusal))
        self.assertIn("65535", str(refusal))


class TestStreamReaderLaws(unittest.TestCase):
    """Guards on the streaming decoder and on the socket pump driver."""

    def test_feeding_nothing_is_refused(self):
        refusal = refusal_reason(lambda: DoipStreamReader().feed(b""))
        self.assertEqual(refusal.reason, "FEED_EMPTY")
        self.assertIn("non-empty bytes", str(refusal))

    def test_buffer_past_the_declared_bound_is_refused(self):
        refusal = refusal_reason(lambda: DoipStreamReader(max_buffer=3).feed(
            message_identification_request()))
        self.assertEqual(refusal.reason, "BUFFER_OVERFLOW")
        self.assertIn("buffered 8 bytes", str(refusal))
        self.assertIn("bound 3", str(refusal))

    def test_pump_refuses_a_non_positive_message_count(self):
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            refusal = refusal_reason(lambda: pump_socket(
                entity_side, DoipStreamReader(), expect=0, chunk_size=3))
            self.assertEqual(refusal.reason, "PUMP_COUNT")
            self.assertIn("expect 0", str(refusal))

    def test_pump_refuses_an_out_of_range_chunk_size(self):
        entity_side, tester_side = socket.socketpair()
        with entity_side, tester_side:
            entity_side.settimeout(5)
            refusal = refusal_reason(lambda: pump_socket(
                entity_side, DoipStreamReader(), expect=1, chunk_size=0))
            self.assertEqual(refusal.reason, "PUMP_CHUNK")
            self.assertIn("chunk_size 0", str(refusal))
            self.assertIn("1..65536", str(refusal))


class TestConnectionGuardLaws(unittest.TestCase):
    """Constructor and per-message policy guards on the route state machine."""

    def test_empty_route_table_is_refused(self):
        refusal = refusal_reason(lambda: connection_with(allowed_targets=set()))
        self.assertEqual(refusal.reason, "TARGET_TABLE")
        self.assertIn("allowed_targets", str(refusal))
        self.assertIn("non-empty", str(refusal))

    def test_third_transport_kind_is_refused(self):
        refusal = refusal_reason(lambda: connection_with(transport="serial"))
        self.assertEqual(refusal.reason, "TRANSPORT_KIND")
        self.assertIn("'serial'", str(refusal))
        self.assertIn("'tcp' or 'udp'", str(refusal))

    def test_non_positive_alive_check_window_is_refused(self):
        refusal = refusal_reason(lambda: connection_with(alive_check_seconds=0))
        self.assertEqual(refusal.reason, "TIMER_RANGE")
        self.assertIn("alive_check_seconds", str(refusal))
        self.assertIn("positive number", str(refusal))

    def test_handle_refuses_an_undecoded_buffer(self):
        refusal = refusal_reason(lambda: connection_with().handle(
            message_identification_request(), now=100.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("bytes", str(refusal))
        self.assertIn("decoded message dict", str(refusal))

    def test_clock_returning_a_non_number_is_refused(self):
        connection = connection_with(clock=lambda: "100.0")
        refusal = refusal_reason(connection.now)
        self.assertEqual(refusal.reason, "CLOCK_TYPE")
        self.assertIn("clock returned '100.0'", str(refusal))


class TestKeyingGuardLaws(unittest.TestCase):
    """The Edition 6 keying helpers: the pinned row is read, never hardcoded."""

    def doip_row(self):
        rows = [row for row in load_ledger()["rows"] if row.get("id") == "E6I-09-DOIP"]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_keyed_encode_refuses_a_value_outside_uint16(self):
        row = self.doip_row()
        refusal = refusal_reason(lambda: encode_keyed_diagnostic(
            row, 70000, OPAQUE_USER_DATA, TESTER_ADDRESS, ECU_TARGET))
        self.assertEqual(refusal.reason, "KEY_VALUE")
        self.assertIn("70000", str(refusal))
        self.assertIn(row["datatype"], str(refusal))

    def test_keyed_decode_refuses_framed_data_shorter_than_the_selector(self):
        row = self.doip_row()
        short = decode_message(message_diagnostic(TESTER_ADDRESS, ECU_TARGET, b"\x05", False))
        refusal = refusal_reason(lambda: decode_keyed_diagnostic(row, short))
        self.assertEqual(refusal.reason, "KEY_VALUE")
        self.assertIn("uint16 selector", str(refusal))

    def test_keyed_decode_refuses_a_message_that_is_not_a_diagnostic(self):
        row = self.doip_row()
        alive = decode_message(message_alive_check_request(TESTER_ADDRESS))
        refusal = refusal_reason(lambda: decode_keyed_diagnostic(row, alive))
        self.assertEqual(refusal.reason, "KEY_PAYLOAD_TYPE")
        self.assertIn("alive_check_request", str(refusal))
        self.assertIn("diagnostic message", str(refusal))


# --- wave-C lane doip: repairs to the law itself -------------------------------------------
# findings/wave-b-doip.md:133-171 reported six defects in the guards rather than in the tokens.
# Every method below was run against the unfixed `src/` first; the measured failure line is in
# findings/wave-c-doip.md. No wave-B machine token was renamed or repurposed, none of the 15
# wave-B pinned tokens lost its method, and the four `...Laws` classes above still pass as written.

#: One refused head per header-level token: (token, 8 wire bytes). `parse_header` is the single
#: law these trip, and `DoipStreamReader.pop` reads it through the same route.
REFUSED_HEADS = (
    ("PAYLOAD_TOO_LARGE", bytes.fromhex("02fd000500010000")),
    ("VERSION_MISMATCH", bytes.fromhex("03fc000100000000")),
    ("HEADER_INVERSE_MISMATCH", bytes.fromhex("02fe000100000000")),
    ("UNKNOWN_PAYLOAD_TYPE", bytes.fromhex("02fd123400000000")),
)


class TestHandleShapeLawIsDeep(unittest.TestCase):
    """Defect 1: MESSAGE_SHAPE must own the per-branch fields; the branch body must not `KeyError`.

    The old guard asserted only `type(message) is dict` plus an int `payload_type`, so a dict with
    a legal payload type but the branch's fields missing escaped the guard and died with an untyped
    `KeyError` from the field dereference. The repair moves that law into the guard and names the
    missing field, so the refusal is typed and locatable.
    """

    def activated(self):
        connection = make_connection()
        activate(connection, now=100.0)
        return connection

    def test_alive_check_request_without_address_is_a_typed_refusal(self):
        refusal = refusal_reason(
            lambda: self.activated().handle({"payload_type": 0x0007}, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("address", str(refusal))
        self.assertIn("alive_check_request", str(refusal))
        self.assertIn("0x0007", str(refusal))

    def test_error_message_without_context_names_both_missing_fields(self):
        refusal = refusal_reason(
            lambda: self.activated().handle({"payload_type": 0x0009}, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("error_code_name", str(refusal))
        self.assertIn("initiating_address", str(refusal))

    def test_diagnostic_message_without_user_data_names_the_field(self):
        partial = decode_message(
            message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, False))
        del partial["user_data"]
        refusal = refusal_reason(lambda: self.activated().handle(partial, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("user_data", str(refusal))
        self.assertIn("0x0003", str(refusal))

    def test_announcement_without_gt_names_the_field(self):
        partial = decode_message(
            message_vehicle_announcement(SYNTHETIC_VIN, SYNTHETIC_GT, ENTITY_ADDRESS))
        del partial["gt"]
        refusal = refusal_reason(lambda: self.activated().handle(partial, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("gt", str(refusal))
        self.assertIn("vehicle_announcement", str(refusal))

    def test_activation_request_without_tester_address_names_the_field(self):
        partial = decode_message(
            message_activation_request(0x00, TESTER_ADDRESS, b"\x11\x22\x33\x44"))
        del partial["tester_address"]
        refusal = refusal_reason(lambda: self.activated().handle(partial, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("tester_address", str(refusal))

    def test_ack_leg_without_source_address_names_the_field(self):
        partial = decode_message(message_diagnostic_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x00))
        del partial["source_address"]
        refusal = refusal_reason(lambda: self.activated().handle(partial, now=200.0))
        self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
        self.assertIn("source_address", str(refusal))

    def test_the_guard_still_refuses_a_dict_without_an_int_payload_type(self):
        for message in ({}, {"payload_type": "0x0007"}, {"payload_type": None}):
            with self.subTest(message=message):
                refusal = refusal_reason(
                    lambda message=message: self.activated().handle(message, now=200.0))
                self.assertEqual(refusal.reason, "MESSAGE_SHAPE")
                self.assertIn("decoded message dict", str(refusal))

    def test_an_unknown_payload_type_is_a_typed_refusal_not_a_keyerror(self):
        connection = self.activated()
        refusal = refusal_reason(lambda: connection.handle({"payload_type": 0x1234}, now=200.0))
        self.assertEqual(refusal.reason, "UNKNOWN_PAYLOAD_TYPE")
        self.assertIn("0x1234", str(refusal))
        self.assertEqual(connection.log[-1]["reason"], "UNKNOWN_PAYLOAD_TYPE")

    def test_an_unhandled_known_type_still_reaches_the_dispatch_refusal(self):
        connection = self.activated()
        decoded = decode_message(
            message_activation_response(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00, 0x10))
        self.assertEqual(decoded["payload_type"], 0x0006)
        refusal = refusal_reason(lambda: connection.handle(decoded, now=200.0))
        self.assertEqual(refusal.reason, "UNKNOWN_PAYLOAD_TYPE")
        self.assertIn("0x0006", str(refusal))

    def test_the_field_law_covers_every_payload_type_the_codec_owns(self):
        self.assertEqual(sorted(doip.HANDLE_REQUIRED_FIELDS), sorted(TYPE_SHAPES))

    def test_a_decoded_message_of_every_type_still_passes_the_shape_guard(self):
        """The guard got deeper, not narrower: nothing `decode_message` emits may be refused by it."""
        samples = {
            0x0000: message_announcement_request(),
            0x0001: message_identification_request(),
            0x0002: message_vehicle_announcement(SYNTHETIC_VIN, SYNTHETIC_GT, ENTITY_ADDRESS),
            0x0003: message_diagnostic(TESTER_ADDRESS, ECU_TARGET, OPAQUE_USER_DATA, True),
            0x0004: message_diagnostic_ack(TESTER_ADDRESS, ENTITY_ADDRESS),
            0x0005: message_activation_request(0x00, TESTER_ADDRESS, b"\xab\xcd\xef\x01"),
            0x0006: message_activation_response(ENTITY_ADDRESS, TESTER_ADDRESS, 0x00, 0x10),
            0x0007: message_alive_check_request(TESTER_ADDRESS),
            0x0008: message_alive_check_response(ENTITY_ADDRESS),
            0x0009: message_error(0x00),
            0x4001: message_diagnostic_positive_ack(TESTER_ADDRESS, ENTITY_ADDRESS),
            0x4004: message_diagnostic_negative_ack(TESTER_ADDRESS, ENTITY_ADDRESS, 0x01),
        }
        self.assertEqual(sorted(samples), sorted(TYPE_SHAPES))
        for payload_type, raw in sorted(samples.items()):
            connection = self.activated()
            with self.subTest(payload_type=hex(payload_type)):
                try:
                    record = connection.handle(decode_message(raw), now=200.0)
                except DoipRefusal as refusal:   # a policy refusal is fine here ...
                    self.assertNotEqual(refusal.reason, "MESSAGE_SHAPE",
                                        "the shape guard now refuses what decode_message produces: "
                                        + str(refusal))
                    continue
                self.assertIn("kind", record)   # ... and the branch still produced a record


class TestStreamReaderResyncLaw(unittest.TestCase):
    """Defect 2: one refused header must not wedge the stream for the reader's whole life.

    `pop` refuses a bad header without consuming it, which is what makes the refusal locatable,
    but with no recovery route the same refusal repeats on every later `pop`/`pop_all` and the
    valid frames behind it are never delivered. The repair is the documented `resync()` route:
    typed refusal preserved, refused bytes handed back, buffered frames kept.
    """

    def test_a_refused_header_is_recoverable_and_the_next_frame_still_arrives(self):
        reader = DoipStreamReader()
        reader.feed(bytes.fromhex("02fd000500010000") + message_identification_request())
        self.assertEqual(reader.pending_bytes(), 16)
        refusal = refusal_reason(reader.pop)
        self.assertEqual(refusal.reason, "PAYLOAD_TOO_LARGE")
        self.assertIn("declared payload length 65536", str(refusal))
        dropped = reader.resync()
        self.assertEqual(dropped["reason"], "PAYLOAD_TOO_LARGE")
        self.assertEqual(dropped["discarded"], bytes.fromhex("02fd000500010000"))
        self.assertEqual(reader.pending_bytes(), 8)
        message = reader.pop()
        self.assertEqual(message["payload_type"], 0x0001)
        self.assertEqual(reader.pending_bytes(), 0)

    def test_every_header_refusal_has_the_same_recovery_route(self):
        for token, head in REFUSED_HEADS:
            with self.subTest(token=token):
                reader = DoipStreamReader()
                reader.feed(head + message_identification_request())
                refusal = refusal_reason(reader.pop)
                self.assertEqual(refusal.reason, token)
                dropped = reader.resync()
                self.assertEqual(dropped["reason"], token)
                self.assertEqual(dropped["discarded"], head)
                self.assertEqual([m["payload_type"] for m in reader.pop_all()], [0x0001])

    def test_successive_refused_headers_clear_one_per_resync(self):
        reader = DoipStreamReader()
        first, second = REFUSED_HEADS[0][1], REFUSED_HEADS[2][1]
        reader.feed(first + second + message_identification_request())
        self.assertEqual(refusal_reason(reader.pop).reason, REFUSED_HEADS[0][0])
        self.assertEqual(refusal_reason(reader.pop).reason, REFUSED_HEADS[0][0])  # nothing consumed yet
        self.assertEqual(reader.resync()["reason"], REFUSED_HEADS[0][0])
        self.assertEqual(refusal_reason(reader.pop).reason, REFUSED_HEADS[2][0])
        self.assertEqual(reader.resync()["reason"], REFUSED_HEADS[2][0])
        self.assertEqual([m["payload_type"] for m in reader.pop_all()], [0x0001])
        self.assertEqual(reader.pending_bytes(), 0)

    def test_resync_never_consumes_a_legal_frame(self):
        reader = DoipStreamReader()
        self.assertIsNone(reader.resync())                      # empty
        reader.feed(b"\x02\xfd\x00")                            # short of a header
        self.assertIsNone(reader.resync())
        self.assertEqual(reader.pending_bytes(), 3)
        reader.feed(b"\x01\x00\x00\x00\x00")
        self.assertIsNone(reader.resync())                      # legal header: nothing to recover
        self.assertEqual(reader.pending_bytes(), 8)
        self.assertEqual(reader.pop()["payload_type"], 0x0001)

    def test_a_payload_level_refusal_does_not_need_resync(self):
        """A refused *payload* is already consumed by `pop`; only header refusals can wedge."""
        reader = DoipStreamReader()
        malformed = (b"\x02\xfd\x00\x02\x00\x00\x00\x16" + b"lowercasevin12345"
                     + b"\x00\x01\x02" + b"\x00\x28")
        reader.feed(malformed + message_identification_request())
        refusal = refusal_reason(reader.pop)
        self.assertEqual(refusal.reason, "VIN_SHAPE")
        self.assertEqual(reader.pending_bytes(), 8)
        self.assertEqual(reader.pop()["payload_type"], 0x0001)


class TestFeedBoundLaw(unittest.TestCase):
    """Defect 3: the buffer bound is a precondition, not a post-commit complaint."""

    def test_a_refused_feed_leaves_the_reader_exactly_as_it_was(self):
        reader = DoipStreamReader(max_buffer=12)
        reader.feed(message_identification_request())
        self.assertEqual(reader.pending_bytes(), 8)
        refusal = refusal_reason(lambda: reader.feed(message_identification_request()))
        self.assertEqual(refusal.reason, "BUFFER_OVERFLOW")
        self.assertIn("buffered 16 bytes", str(refusal))
        self.assertIn("bound 12", str(refusal))
        self.assertEqual(reader.pending_bytes(), 8)
        self.assertLessEqual(reader.pending_bytes(), 12)
        self.assertEqual(reader.pop()["payload_type"], 0x0001)
        reader.feed(message_identification_request())           # the reader stays usable
        self.assertEqual(reader.pending_bytes(), 8)

    def test_a_refused_empty_feed_also_changed_nothing(self):
        reader = DoipStreamReader(max_buffer=3)
        refusal = refusal_reason(lambda: reader.feed(b""))
        self.assertEqual(refusal.reason, "FEED_EMPTY")
        self.assertEqual(reader.pending_bytes(), 0)


class TestBoundWordingLaw(unittest.TestCase):
    """Defect 4: `MAX_PAYLOAD` is this codec's own bound; the header length field is a real uint32."""

    def test_encoder_refusal_does_not_misname_the_wire_field_bound(self):
        refusal = refusal_reason(lambda: build_header(0x0005, 65536))
        self.assertEqual(refusal.reason, "PAYLOAD_TOO_LARGE")
        text = str(refusal)
        self.assertIn("65536", text)
        self.assertIn("65535", text)
        self.assertNotIn("uint32 bound", text)
        self.assertIn("codec bound", text)

    def test_the_wire_can_carry_the_refused_value(self):
        """The claim the old wording implied — 65536 is unwireable — is measurably false."""
        packed = doip.HEADER.pack(PROTOCOL_VERSION, PROTOCOL_VERSION ^ doip.VERSION_MASK,
                                  0x0005, 65536)
        self.assertEqual(doip.HEADER.unpack(packed)[3], 65536)

    def test_encoder_and_decoder_name_the_same_bound_the_same_way(self):
        encoder = str(refusal_reason(lambda: build_header(0x0005, doip.MAX_PAYLOAD + 1)))
        decoder = str(refusal_reason(
            lambda: parse_header(bytes.fromhex("02fd000500010000"))))
        for text in (encoder, decoder):
            self.assertIn("codec bound", text)
            self.assertIn("65535", text)


class TestSingleAddressRangeLaw(unittest.TestCase):
    """Defect 5: one `ADDRESS_RANGE` law, two call sites that stay tellingly different."""

    MAX_ADDRESS = 0x10000

    def encoder_site(self):
        return refusal_reason(
            lambda: message_activation_request(0x00, self.MAX_ADDRESS, b"\x11\x22\x33\x44"))

    def constructor_site(self):
        return refusal_reason(lambda: connection_with(entity_address=self.MAX_ADDRESS))

    def test_both_sites_still_refuse_the_pinned_token(self):
        self.assertEqual(self.encoder_site().reason, "ADDRESS_RANGE")
        self.assertEqual(self.constructor_site().reason, "ADDRESS_RANGE")

    def test_the_two_sites_are_distinguishable_so_a_swap_is_caught(self):
        encoder = str(self.encoder_site())
        constructor = str(self.constructor_site())
        self.assertIn("tester_address", encoder)
        self.assertIn("entity_address", constructor)
        self.assertIn("payload word", encoder)
        self.assertNotIn("payload word", constructor)
        self.assertIn("constructor argument", constructor)
        self.assertNotIn("constructor argument", encoder)

    def test_the_address_range_refusal_text_is_written_once_in_the_module(self):
        source = inspect.getsource(doip)
        sites = [line.strip() for line in source.splitlines() if '"ADDRESS_RANGE"' in line]
        self.assertEqual(len(sites), 1,
                         "the ADDRESS_RANGE law is duplicated again: " + " | ".join(sites))


class TestTransportKindTable(unittest.TestCase):
    """Defect 6: the accepted spellings get a named table — and only that; the refused set is unchanged."""

    def test_the_module_names_the_accepted_transport_kinds(self):
        self.assertEqual(tuple(doip.TRANSPORT_KINDS), ("tcp", "udp"))

    def test_the_guard_still_admits_exactly_the_two_lower_case_kinds(self):
        for transport in ("tcp", "udp"):
            self.assertEqual(connection_with(transport=transport).transport, transport)
        for transport in ("TCP", "Udp", "serial", "udp ", "can", "", None, 0, ["tcp"]):
            with self.subTest(transport=transport):
                refusal = refusal_reason(
                    lambda transport=transport: connection_with(transport=transport))
                self.assertEqual(refusal.reason, "TRANSPORT_KIND")
                self.assertIn("'tcp' or 'udp'", str(refusal))


class TestEdition6RegisterResolution(unittest.TestCase):
    """Wave D: the keyed legs resolve their tuple against the pinned register, not a local copy.

    Every assertion below goes through ``engineering.simulation.oaif6_doip_binding``, whose
    ``register_row`` reads ``ledger_authority().catalogue_rows()`` at call time. The stand-in
    controls prove the refusal is register membership rather than a hardcoded token: the same
    tuple that the pinned catalogue refuses resolves the moment a catalogue carrying it is bound.
    """

    #: The DoIP tuple as the pinned register spells it (read, never restated from memory).
    def registered_tuple(self):
        row = ledger_row("E6I-09-DOIP")
        return row["target"], row["edition"], row["selector"]

    def stand_in(self, rows):
        """A minimal authority exposing the register callables the seam binds against."""

        class StandIn:
            InteropRefusal = ledger_module.InteropRefusal

            def catalogue_rows(self):
                return rows

            def load_ledger(self):
                return ledger_module.load_ledger()

            def assert_no_mandatory_loss(self, row, where):
                return ledger_module.assert_no_mandatory_loss(row, where)

            def resolve_named_type(self, contract, name, *, where="boundary"):
                return ledger_module.resolve_named_type(contract, name, where=where)

        return StandIn()

    def with_authority(self, module):
        previous = binding.unbind_ledger_authority()
        self.addCleanup(binding.bind_ledger_authority, previous)
        binding.bind_ledger_authority(module)

    def test_registered_tuple_resolves_to_the_register_row(self):
        target, edition, selector = self.registered_tuple()
        register = register_row(target, edition, selector)
        self.assertEqual(register["target"], target)
        self.assertEqual(register["edition"], edition)
        self.assertEqual(register["selector"], selector)
        # The row the seam hands back is the catalogue's own, field for field.
        self.assertEqual(register, ledger_module.catalogue_rows()[(target, edition, selector)])

    def test_ledger_row_matches_the_register_it_resolves_to(self):
        row = ledger_row("E6I-09-DOIP")
        key, register = keyed_binding(row)
        for column in ("member", "unit", "datatype"):
            self.assertEqual(key[column], register[column])
        self.assertEqual(register["loss"], row["permitted_loss"])
        self.assertEqual(register["mandatory"], row["required_preservation"])

    def test_unregistered_tuple_refuses_fail_closed(self):
        refusal = refusal_reason(lambda: register_row("DoIP", "ISO 13400-2:2019", "9999"))
        self.assertEqual(refusal.reason, "EDITION6_TUPLE_UNREGISTERED")
        self.assertIn("no mapping row", str(refusal))

    def test_encode_refuses_an_unregistered_tuple_before_writing_bytes(self):
        forged = dict(ledger_row("E6I-09-DOIP"), selector="9999")
        refusal = refusal_reason(lambda: encode_keyed_diagnostic(forged, 9999, OPAQUE_USER_DATA,
                                                                TESTER_ADDRESS, ECU_TARGET))
        self.assertEqual(refusal.reason, "EDITION6_TUPLE_UNREGISTERED")

    def test_decode_refuses_an_unregistered_tuple(self):
        forged = dict(ledger_row("E6I-09-DOIP"), selector="9999")
        message = decode_message(message_diagnostic(TESTER_ADDRESS, ECU_TARGET, b"\x27\x0f\x3e\x00"))
        refusal = refusal_reason(lambda: decode_keyed_diagnostic(forged, message))
        self.assertEqual(refusal.reason, "EDITION6_TUPLE_UNREGISTERED")

    def test_positive_control_a_catalogue_carrying_the_tuple_resolves_it(self):
        """Not vacuous: the refused tuple is admitted once the bound register declares it."""
        target, edition, _selector = self.registered_tuple()
        absent = register_row(target, edition, "1234")
        refusal = refusal_reason(lambda: register_row(target, edition, "9999"))
        self.assertEqual(refusal.reason, "EDITION6_TUPLE_UNREGISTERED")
        carried = dict(ledger_module.catalogue_rows())
        carried[(target, edition, "9999")] = dict(absent, selector="9999")
        self.with_authority(self.stand_in(carried))
        self.assertEqual(register_row(target, edition, "9999")["selector"], "9999")
        forged = dict(ledger_row("E6I-09-DOIP"), selector="9999")
        raw, _key = encode_keyed_diagnostic(forged, 9999, OPAQUE_USER_DATA,
                                            TESTER_ADDRESS, ECU_TARGET)
        self.assertEqual(raw, bytes.fromhex("02fd0003000000090e800f4301270f3e00"))

    def test_positive_control_a_row_disagreeing_with_the_register_refuses(self):
        """The refusal tracks the register's contents, not the caller's field names."""
        target, edition, selector = self.registered_tuple()
        mismatched = dict(ledger_module.catalogue_rows())
        mismatched[(target, edition, selector)] = dict(mismatched[(target, edition, selector)],
                                                        datatype="float32")
        self.with_authority(self.stand_in(mismatched))
        refusal = refusal_reason(lambda: keyed_binding(ledger_row("E6I-09-DOIP")))
        self.assertEqual(refusal.reason, "REGISTER_FIELD_DISAGREES")

    def test_the_leg_refuses_the_registers_own_type_refusal(self):
        """``resolve_named_type`` rejects an unenumerated primitive; the seam surfaces that token."""
        target, edition, selector = self.registered_tuple()
        rows = dict(ledger_module.catalogue_rows())
        rows[(target, edition, selector)] = dict(rows[(target, edition, selector)],
                                                datatype="unit16")
        self.with_authority(self.stand_in(rows))
        forged = dict(ledger_row("E6I-09-DOIP"), datatype="unit16")
        refusal = refusal_reason(lambda: keyed_binding(forged))
        self.assertEqual(refusal.reason, "TYPE_UNSUPPORTED")

    def test_an_unbound_authority_refuses_rather_than_guessing(self):
        row = ledger_row("E6I-09-DOIP")
        previous = binding.unbind_ledger_authority()
        self.addCleanup(binding.bind_ledger_authority, previous)
        refusal = refusal_reason(lambda: register_row(row["target"], row["edition"], row["selector"]))
        self.assertEqual(refusal.reason, "LEDGER_UNBOUND")
        self.assertIn("bind_ledger_authority", str(refusal))
        refusal = refusal_reason(lambda: encode_keyed_diagnostic(
            row, 1234, OPAQUE_USER_DATA, TESTER_ADDRESS, ECU_TARGET))
        self.assertEqual(refusal.reason, "LEDGER_UNBOUND")

    def test_a_stand_in_that_cannot_answer_the_register_is_refused(self):
        refusal = refusal_reason(lambda: binding.bind_ledger_authority(object()))
        self.assertEqual(refusal.reason, "AUTHORITY_CAPABILITY_ABSENT")
        self.assertIs(binding.ledger_authority(), ledger_module)

    def test_the_wire_bytes_are_the_register_selector_not_a_remembered_literal(self):
        row = ledger_row("E6I-09-DOIP")
        raw, _key = encode_keyed_diagnostic(row, int(row["selector"]), OPAQUE_USER_DATA,
                                            TESTER_ADDRESS, ECU_TARGET)
        self.assertEqual(raw, bytes.fromhex("02fd0003000000090e800f430104d23e00"))
        recovered = decode_keyed_diagnostic(row, decode_message(raw))
        self.assertEqual(recovered["selector"], register_row(*self.registered_tuple())["selector"])
        self.assertEqual(recovered["datatype"], register_row(*self.registered_tuple())["datatype"])
        self.assertEqual(recovered["keying_scope"], binding.KEYING_SCOPE)
        self.assertEqual(recovered["authority"], "EDITION6_REGISTER")

    def test_the_transport_module_no_longer_carries_the_keyed_legs(self):
        """The seam replaced the block rather than sitting beside it."""
        for symbol in ("edition6_key", "encode_keyed_diagnostic", "decode_keyed_diagnostic"):
            self.assertFalse(hasattr(doip, symbol),
                             f"oaif6_doip_transport still defines {symbol}: two copies of the law")
            self.assertTrue(callable(getattr(binding, symbol)))
        transport_source = inspect.getsource(doip)
        self.assertNotIn("catalogue_rows", transport_source)
        self.assertIn("catalogue_rows()", inspect.getsource(binding.register_row))


if __name__ == "__main__":
    unittest.main()
