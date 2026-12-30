# SPDX-License-Identifier: Apache-2.0
"""Hand-computed MQTT 3.1.1 vectors, typed refusals and socket-pair streaming for the codec.

The byte expectations below are written out from the control-packet layouts of MQTT 3.1.1
sections 2.2, 3.1, 3.2, 3.3, 3.8, 3.9 and 3.10 by hand, not printed by the codec and pasted
back, so the codec is pinned to the layout instead of merely self-consistent. The Edition 6
tuple that drives the topic mapping is read from the pinned ledger at test time through
``engineering.integration.oaif.edition6_interop_ledger``; no selector, edition, datatype, unit
or meaning from that row is restated as a literal here.

No broker is contacted and none exists in this repository. Every exchange here is ZARC bytes
crossing a local ``socket.socketpair()`` buffer into ZARC's own streaming reader, which is a
real partial-delivery exercise and not target interoperability.
"""
import ast
from decimal import Decimal
from pathlib import Path
import socket
import unittest

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, conversion_factor, load_ledger,
)
from engineering.simulation.oaif6_mqtt_transport import (
    MqttTransportRefusal, MAX_STRING_BYTES, PAYLOAD_LAW, PROTOCOL_LEVEL, PROTOCOL_VERSION,
    TOPIC_NAMESPACE, PacketStream, decode_event_payload, decode_frame, decode_length, decode_text,
    encode_event_payload, encode_frame, encode_length, event_filter, event_publish_packet,
    read_event_publish, require_mapping_row, selector_to_topic, topic_matches, topic_to_selector,
    validate_topic_filter, validate_topic_name,
)

#: The only target whose rows this file resolves, read from the pinned corpus, never from memory.
PINNED_TARGET = "MQTT"
#: ``vehicle/speed`` is 13 bytes, so its length-prefixed spelling is 00 0D plus the 13 octets.
#: The literal is used only inside byte vectors whose arithmetic is written out beside them;
#: every Edition 6 mapping test takes the selector from :func:`pinned_row` instead.
TOPIC_FIELD = b"\x00\x0dvehicle/speed"
KEEPALIVE = 30
PACKET_ID = 42


def crafted(kind, flags, body):
    """Build a fixed header around a hand-written body, so a refusal test owns every byte."""
    return bytes([kind << 4 | flags]) + encode_length(len(body)) + body


def pinned_row():
    """The Edition 6 MQTT mapping row, read from the pinned corpus and cross-checked to governance.

    The corpus mapping object is returned because that is the shape a projector resolves, and it
    is proved against the governance ledger row first, so a drift between the two is a failure
    here rather than a silently different topic mapping.
    """
    corpus = {key: row for key, row in catalogue_rows().items() if key[0] == PINNED_TARGET}
    if len(corpus) != 1:
        raise AssertionError(f"expected one pinned {PINNED_TARGET} mapping row, found {sorted(corpus)}")
    (target, edition, selector), row = next(iter(corpus.items()))
    ledger_rows = [item for item in load_ledger()["rows"] if item.get("target") == PINNED_TARGET]
    # Two rows now carry the MQTT target: the pinned catalogue authority and the scoped-subset
    # projection row that interoperability wave A of 2026-12-30 earned from this module. The authority
    # is the catalogue row, so the predicate is narrowed by kind rather than relaxed by count -- and the
    # whole population is pinned, so neither row can be dropped or a third smuggled in unnoticed.
    if sorted(item["id"] for item in ledger_rows) != ["E6I-28-MQTT", "E6I-S-MQTT-FWD"]:
        raise AssertionError(f"unexpected {PINNED_TARGET} governance population "
                             f"{sorted(item['id'] for item in ledger_rows)}")
    governance = [item for item in ledger_rows if item.get("kind") == "catalogue"]
    if len(governance) != 1:
        raise AssertionError(f"expected one {PINNED_TARGET} catalogue authority row, "
                             f"found {len(governance)}")
    ledger_row = governance[0]
    if ledger_row["id"] != "E6I-28-MQTT":
        raise AssertionError(f"unexpected governance row identity {ledger_row['id']!r}")
    for field in ("edition", "selector", "member", "datatype", "unit", "meaning"):
        if ledger_row[field] != row[field]:
            raise AssertionError(f"ledger {field} {ledger_row[field]!r} disagrees with corpus {row[field]!r}")
    if (target, edition, selector) != (row["target"], row["edition"], row["selector"]):
        raise AssertionError("corpus mapping key disagrees with its own row body")
    return row


class OAIF6MQTTWireVectorTests(unittest.TestCase):
    """Exact-byte tests for the fixed header, the varint and each control packet type."""

    def test_connect_with_will_matches_hand_computed_bytes(self):
        packet = {"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE,
                  "clean_session": True, "will": {"topic": "vehicle/speed", "payload": b"\x00\x00",
                  "qos": 1, "retain": False}}
        # Variable header: protocol name 00 04 4D 51 54 54 (6), level 04, flags 0E (will 04 |
        # will QoS 1 as 08 | clean session 02), keep alive 00 1E: 10 bytes. Payload: client id
        # 2+7, will topic 2+13, will message 2+2 = 28 bytes. Remaining length is therefore 38.
        expected = b"\x10\x26" + b"\x00\x04MQTT\x04\x0e\x00\x1e"
        expected += b"\x00\x07zarc-e6" + TOPIC_FIELD + b"\x00\x02\x00\x00"
        encoded = encode_frame(packet)
        self.assertEqual(encoded, expected)
        self.assertEqual(len(encoded), 40)
        decoded = decode_frame(encoded)
        self.assertEqual(decoded, {**packet, "protocol_name": "MQTT", "protocol_level": 4})
        self.assertEqual(encode_frame(decoded), expected)

    def test_every_control_type_matches_hand_computed_bytes(self):
        vectors = (
            (2, {"type": "CONNACK", "session_present": False, "return_code": 0}, b"\x20\x02\x00\x00"),
            (2, {"type": "CONNACK", "session_present": True, "return_code": 1}, b"\x20\x02\x01\x01"),
            # PUBLISH QoS 0: 0x30, remaining 17 = 2+13 topic plus 2 payload, no identifier.
            (3, {"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x04\xd2", "qos": 0},
             b"\x30\x11" + TOPIC_FIELD + b"\x04\xd2"),
            # PUBLISH QoS 1 with DUP and RETAIN: 0x30 | 0x08 | 0x02 | 0x01 = 0x3b, remaining 19.
            (3, {"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x04\xd2", "qos": 1,
                 "packet_id": PACKET_ID, "dup": True, "retain": True},
             b"\x3b\x13" + TOPIC_FIELD + b"\x00\x2a" + b"\x04\xd2"),
            (4, {"type": "PUBACK", "packet_id": PACKET_ID}, b"\x40\x02\x00\x2a"),
            # SUBSCRIBE carries the reserved nibble 0b0010: 0x82, remaining 18.
            (8, {"type": "SUBSCRIBE", "packet_id": PACKET_ID,
                 "subscriptions": [{"filter": "vehicle/speed", "qos": 1}]},
             b"\x82\x12\x00\x2a" + TOPIC_FIELD + b"\x01"),
            (9, {"type": "SUBACK", "packet_id": PACKET_ID, "return_codes": [0, 1, 0x80]},
             b"\x90\x05\x00\x2a\x00\x01\x80"),
            (10, {"type": "UNSUBSCRIBE", "packet_id": PACKET_ID, "filters": ["vehicle/speed"]},
             b"\xa2\x11\x00\x2a" + TOPIC_FIELD),
            (11, {"type": "UNSUBACK", "packet_id": PACKET_ID}, b"\xb0\x02\x00\x2a"),
            (12, {"type": "PINGREQ"}, b"\xc0\x00"),
            (13, {"type": "PINGRESP"}, b"\xd0\x00"),
            (14, {"type": "DISCONNECT"}, b"\xe0\x00"),
        )
        for kind, packet, expected in vectors:
            with self.subTest(packet=packet["type"]):
                encoded = encode_frame(packet)
                self.assertEqual(encoded, expected)
                self.assertEqual(encoded[0] >> 4, kind)
                decoded = decode_frame(encoded)
                self.assertEqual(decoded["type"], packet["type"])
                self.assertEqual(encode_frame(decoded), expected)

    def test_remaining_length_varint_boundaries(self):
        vectors = ((0, b"\x00"), (127, b"\x7f"), (128, b"\x80\x01"), (16383, b"\xff\x7f"),
                   (16384, b"\x80\x80\x01"), (2097151, b"\xff\xff\x7f"),
                   (268435455, b"\xff\xff\xff\x7f"))
        for value, expected in vectors:
            with self.subTest(value=value):
                self.assertEqual(encode_length(value), expected)
                self.assertEqual(decode_length(b"\x00" + expected, 1), (value, 1 + len(expected)))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_length(268435456)
        self.assertEqual(caught.exception.reason, "LENGTH_OUT_OF_RANGE")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_length(-1)
        self.assertEqual(caught.exception.reason, "LENGTH_OUT_OF_RANGE")

    def test_three_byte_remaining_length_publish(self):
        payload = b"\xab" * 16367
        frame = encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": payload,
                             "qos": 1, "packet_id": PACKET_ID})
        # Topic field 15 plus identifier 2 is 17, so a 16367-byte payload lands the remaining
        # length on exactly 16384, the first value that needs three varint bytes.
        self.assertEqual(frame[:6], b"\x32\x80\x80\x01\x00\x0d")
        self.assertEqual(len(frame), 1 + 3 + 16384)
        self.assertEqual(decode_length(frame, 1), (16384, 4))
        decoded = decode_frame(frame)
        self.assertEqual(decoded["payload"], payload)
        self.assertEqual(decoded["qos"], 1)
        self.assertEqual(decoded["packet_id"], PACKET_ID)
        self.assertEqual(encode_frame(decoded), frame)

    def test_padded_and_truncated_varint_refused(self):
        for raw, reason in ((b"\x00\x80\x00", "LENGTH_NOT_CANONICAL"),
                            (b"\x00\x80\x80\x80\x80\x01", "LENGTH_TOO_LONG"),
                            (b"\x00\x80", "PACKET_TRUNCATED"), (b"\x00", "PACKET_TRUNCATED")):
            with self.subTest(raw=raw.hex()), self.assertRaises(MqttTransportRefusal) as caught:
                decode_length(raw, 1)
            self.assertEqual(caught.exception.reason, reason)

    def test_qos_two_is_refused_not_downgraded(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": 2, "packet_id": 7})
        self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")
        # 0x34 is PUBLISH with the QoS bits reading 2; the reader must not fold it into QoS 1.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(3, 0x04, b""))
        self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")
        for kind in (5, 6, 7):
            with self.subTest(kind=kind), self.assertRaises(MqttTransportRefusal) as caught:
                decode_frame(crafted(kind, 0, b"\x00\x2a"))
            self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")
            # PUBREC, PUBREL and PUBCOMP exist only inside the QoS 2 handshake, so their absence
            # is reported as the QoS refusal that causes it rather than as an unknown packet type.
            with self.subTest(kind=kind), self.assertRaises(MqttTransportRefusal) as caught:
                encode_frame({"type": ["PUBACK", "PUBREC", "PUBREL", "PUBCOMP"][kind - 4]})
            self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "SUBSCRIBE", "packet_id": 7,
                          "subscriptions": [{"filter": "vehicle/speed", "qos": 2}]})
        self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(1, 0, b"\x00\x04MQTT\x04\x14\x00\x1e\x00\x01z"
                                 + b"\x00\x01a" + b"\x00\x00"))
        self.assertEqual(caught.exception.reason, "QOS_UNSUPPORTED")


class OAIF6MQTTRefusalTests(unittest.TestCase):
    """Each malformed input arrives as a typed refusal; no bare stdlib error escapes."""

    def test_truncated_packets_refuse(self):
        whole = encode_frame({"type": "SUBSCRIBE", "packet_id": PACKET_ID,
                             "subscriptions": [{"filter": "vehicle/speed", "qos": 1}]})
        for cut in range(len(whole)):
            with self.subTest(cut=cut):
                try:
                    decode_frame(whole[:cut])
                except MqttTransportRefusal as error:
                    self.assertIn(error.reason, {"PACKET_TRUNCATED", "PACKET_ID_MISSING"})
                else:
                    self.fail(f"truncated SUBSCRIBE at {cut} bytes decoded")
        for raw in (b"\x30", b"\x30\x13", b"\x20\x02\x00", b"\x82\x12\x00\x2a\x00", b""):
            with self.subTest(raw=raw.hex()), self.assertRaises(MqttTransportRefusal) as caught:
                decode_frame(raw)
            self.assertIn(caught.exception.reason, {"PACKET_TRUNCATED", "PACKET_ID_MISSING"})

    def test_remaining_length_disagreeing_with_body_refuses(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\x20\x03\x00\x00\x00")
        self.assertEqual(caught.exception.reason, "REMAINING_LENGTH_MISMATCH")
        connect = encode_frame({"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE})
        for override in (b"\x15", b"\x30"):
            with self.subTest(override=override.hex()), self.assertRaises(MqttTransportRefusal) as caught:
                decode_frame(connect[:1] + override + connect[2:])
            self.assertIn(caught.exception.reason, {"PACKET_TRUNCATED", "REMAINING_LENGTH_MISMATCH"})
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\xe0\x01\x00")
        self.assertEqual(caught.exception.reason, "PACKET_BODY_UNEXPECTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\xb0\x01\x2a")
        self.assertEqual(caught.exception.reason, "REMAINING_LENGTH_MISMATCH")
        # A two-byte SUBACK body holds the identifier and no return code, which is a truncated
        # packet rather than a bad code list; the code-list law is checked on the encode side.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\x90\x02\x00\x2a")
        self.assertEqual(caught.exception.reason, "PACKET_TRUNCATED")
        for codes in ([], [3], "01"):
            with self.subTest(codes=codes), self.assertRaises(MqttTransportRefusal) as caught:
                encode_frame({"type": "SUBACK", "packet_id": PACKET_ID, "return_codes": codes})
            self.assertEqual(caught.exception.reason,
                             "SUBACK_CODE_INVALID" if codes == [3] else "SUBACK_COUNT_INVALID")

    def test_zero_byte_topic_refuses_both_directions(self):
        for call in (lambda: encode_frame({"type": "PUBLISH", "topic": "", "payload": b"\x00"}),
                     lambda: decode_frame(b"\x30\x02\x00\x00"),
                     lambda: validate_topic_name(""), lambda: validate_topic_filter(""),
                     lambda: selector_to_topic("", target="MQTT", edition="5.0")):
            with self.assertRaises(MqttTransportRefusal) as caught:
                call()
            self.assertEqual(caught.exception.reason, "TOPIC_EMPTY")

    def test_wildcard_and_sys_filter_laws(self):
        self.assertEqual(validate_topic_filter("vehicle/+/speed"), "vehicle/+/speed")
        self.assertEqual(validate_topic_filter("vehicle/speed/#"), "vehicle/speed/#")
        self.assertEqual(validate_topic_filter("vehicle//speed"), "vehicle//speed")
        self.assertEqual(validate_topic_name("vehicle//speed"), "vehicle//speed")
        for pattern, reason in (("#/x", "MULTILEVEL_WILDCARD_MISPLACED"),
                                ("vehicle/#/speed", "MULTILEVEL_WILDCARD_MISPLACED"),
                                ("vehicle/a#", "MULTILEVEL_WILDCARD_MISPLACED"),
                                ("vehicle/+x/speed", "SINGLE_LEVEL_WILDCARD_MISPLACED"),
                                ("$SYS/broker/load", "SYS_FILTER_REFUSED"),
                                ("$/x", "SYS_FILTER_REFUSED")):
            with self.subTest(pattern=pattern), self.assertRaises(MqttTransportRefusal) as caught:
                validate_topic_filter(pattern)
            self.assertEqual(caught.exception.reason, reason)
        for name in ("vehicle/#", "vehicle/+"):
            with self.subTest(name=name), self.assertRaises(MqttTransportRefusal) as caught:
                validate_topic_name(name)
            self.assertEqual(caught.exception.reason, "WILDCARD_IN_TOPIC_NAME")

    def test_topic_matching_rules(self):
        self.assertTrue(topic_matches("vehicle/+/speed", "vehicle/left/speed"))
        self.assertTrue(topic_matches("vehicle/speed/#", "vehicle/speed"))
        self.assertTrue(topic_matches("#", "vehicle/speed"))
        self.assertTrue(topic_matches("vehicle/+", "vehicle/speed"))
        self.assertFalse(topic_matches("vehicle/+", "vehicle/speed/km"))
        self.assertFalse(topic_matches("vehicle/speed", "vehicle//speed"))
        self.assertFalse(topic_matches("vehicle/#/x", "vehicle/a/x"))
        self.assertFalse(topic_matches("vehicle/+", "vehicle"))

    def test_packet_identifier_rules(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00", "qos": 1})
        self.assertEqual(caught.exception.reason, "PACKET_ID_MISSING")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": 0, "packet_id": 7})
        self.assertEqual(caught.exception.reason, "PACKET_ID_UNEXPECTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBACK", "packet_id": 0})
        self.assertEqual(caught.exception.reason, "PACKET_ID_OUT_OF_RANGE")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBACK", "packet_id": 65536})
        self.assertEqual(caught.exception.reason, "PACKET_ID_OUT_OF_RANGE")
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\x40\x02\x00\x00")
        self.assertEqual(caught.exception.reason, "PACKET_ID_OUT_OF_RANGE")
        # A QoS 1 PUBLISH whose body stops after the topic: the identifier is absent.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(b"\x32\x03\x00\x01\x61")
        self.assertEqual(caught.exception.reason, "PACKET_ID_MISSING")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "SUBSCRIBE", "packet_id": True, "subscriptions":
                         [{"filter": "a", "qos": 1}]})
        self.assertEqual(caught.exception.reason, "PACKET_ID_OUT_OF_RANGE")

    def test_connect_flag_inconsistencies_refuse(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": 0,
                          "will": {"topic": "vehicle/speed", "payload": b"\x00\x00"}})
        self.assertEqual(caught.exception.reason, "KEEPALIVE_ZERO_WITH_WILL")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE,
                          "clean_session": False, "will": {"topic": "vehicle/speed", "payload": b""}})
        self.assertEqual(caught.exception.reason, "CLEAN_SESSION_WILL_CONTRADICTION")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "", "keep_alive": KEEPALIVE,
                          "clean_session": False})
        self.assertEqual(caught.exception.reason, "CLIENT_ID_EMPTY_PERSISTENT")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "z", "keep_alive": KEEPALIVE,
                          "password": b"x"})
        self.assertEqual(caught.exception.reason, "CREDENTIAL_FLAG_INCONSISTENT")
        variable = b"\x00\x04MQTT\x04"
        tail = b"\x00\x1e\x00\x01z"
        for flags, reason in ((0x40, "CREDENTIAL_FLAG_INCONSISTENT"), (0x03, "PACKET_FLAGS_INVALID"),
                              (0x22, "WILL_RETAIN_WITHOUT_WILL"), (0x0a, "WILL_QOS_WITHOUT_WILL")):
            with self.subTest(flags=flags), self.assertRaises(MqttTransportRefusal) as caught:
                decode_frame(crafted(1, 0, variable + bytes([flags]) + tail))
            self.assertEqual(caught.exception.reason, reason)
        # Clean session cleared and an empty client identifier is the one combination section
        # 3.1.2.1.2 forbids, so the flag nibble must read 00 rather than 02.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(1, 0, b"\x00\x04MQTT\x04\x00\x00\x00\x00\x00"))
        self.assertEqual(caught.exception.reason, "CLIENT_ID_EMPTY_PERSISTENT")

    def test_connect_protocol_identity_reports_the_version_spoken(self):
        for name, level, reason in ((b"MQIsdp", 3, "PROTOCOL_NAME_MISMATCH"),
                                    (b"MQTT", 3, "PROTOCOL_LEVEL_MISMATCH"),
                                    (b"MQTT", 5, "PROTOCOL_LEVEL_MISMATCH")):
            body = b"\x00" + bytes([len(name)]) + name + bytes([level, 0x02, 0x00, 0x1e, 0x00, 0x01, 0x7a])
            with self.subTest(name=name.decode(), level=level):
                with self.assertRaises(MqttTransportRefusal) as caught:
                    decode_frame(crafted(1, 0, body))
                self.assertEqual(caught.exception.reason, reason)
                self.assertIn(PROTOCOL_VERSION, str(caught.exception))
        self.assertEqual(PROTOCOL_LEVEL, 4)
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "z", "keep_alive": KEEPALIVE,
                          "protocol_level": 5})
        self.assertEqual(caught.exception.reason, "PROTOCOL_LEVEL_MISMATCH")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "z", "keep_alive": KEEPALIVE,
                          "protocol_name": "MQIsdp"})
        self.assertEqual(caught.exception.reason, "PROTOCOL_NAME_MISMATCH")
        decoded = decode_frame(encode_frame({"type": "CONNECT", "client_id": "z",
                                            "keep_alive": KEEPALIVE}))
        self.assertEqual(decoded["protocol_level"], PROTOCOL_LEVEL)
        self.assertEqual(decoded["protocol_name"], "MQTT")

    def test_reserved_flags_unknown_types_and_counts_refuse(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(8, 0, b"\x00\x2a\x00\x01\x61\x01"))
        self.assertEqual(caught.exception.reason, "PACKET_FLAGS_INVALID")
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(10, 0, b"\x00\x2a\x00\x01\x61"))
        self.assertEqual(caught.exception.reason, "PACKET_FLAGS_INVALID")
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "SUBSCRIBE", "packet_id": PACKET_ID, "subscriptions":
                         [{"filter": "vehicle/speed", "qos": 1}, {"filter": "$SYS/x", "qos": 0}]})
        self.assertEqual(caught.exception.reason, "SYS_FILTER_REFUSED")
        for raw, reason in ((b"\x00\x00", "PACKET_TYPE_UNSUPPORTED"), (b"\xf0\x00", "PACKET_TYPE_UNSUPPORTED"),
                            (b"\x90\x04\x00\x2a\x03\x00", "SUBACK_CODE_INVALID"),
                            (b"\x20\x02\x02\x00", "PACKET_FLAGS_INVALID"),
                            (b"\x20\x02\x00\x09", "CONNACK_CODE_INVALID"),
                            (b"\x82\x02\x00\x2a", "PACKET_TRUNCATED"),
                            (b"\x38\x03\x00\x01\x61", "DUP_FLAG_INVALID")):
            with self.subTest(raw=raw.hex()), self.assertRaises(MqttTransportRefusal) as caught:
                decode_frame(raw)
            self.assertEqual(caught.exception.reason, reason)
        for packet, reason in (({"type": "SUBSCRIBE", "packet_id": 7, "subscriptions": []},
                                "SUBSCRIPTION_COUNT_INVALID"),
                               ({"type": "SUBSCRIBE", "packet_id": 7, "subscriptions":
                                 [{"filter": "a", "qos": 1}, {"filter": "a", "qos": 0}]},
                                "SUBSCRIPTION_DUPLICATE"),
                               ({"type": "UNSUBSCRIBE", "packet_id": 7, "filters": ["a", "a"]},
                                "SUBSCRIPTION_DUPLICATE"),
                               ({"type": "UNSUBSCRIBE", "packet_id": 7, "filters": []},
                                "UNSUBSCRIBE_COUNT_INVALID"),
                               ({"type": "SUBACK", "packet_id": 7, "return_codes": []},
                                "SUBACK_COUNT_INVALID"),
                               ({"type": "SUBSCRIBE", "packet_id": 7, "subscriptions": [{"filter": "a"}]},
                                "SUBSCRIPTION_SHAPE_INVALID"),
                               ({"type": "PUBLISH", "topic": "a", "payload": "text"},
                                "PUBLISH_PAYLOAD_TYPE_INVALID"),
                               ({"type": "PINGREQ", "packet_id": 1}, "PACKET_KEYS_UNKNOWN"),
                               ({"type": "PUBACK", "packet_id": 7, "topic": "a"}, "PACKET_KEYS_UNKNOWN"),
                               ({"type": "CONNECT", "keep_alive": 30}, "PACKET_KEY_MISSING"),
                               ({"type": "CONNACK"}, "PACKET_KEY_MISSING"),
                               ({"type": "PUBACK"}, "PACKET_KEY_MISSING"),
                               ({"type": "DISCONNECT", "packet_id": 1}, "PACKET_KEYS_UNKNOWN"),
                               ({"type": "PING"}, "PACKET_TYPE_UNSUPPORTED")):
            with self.subTest(packet=str(packet)), self.assertRaises(MqttTransportRefusal) as caught:
                encode_frame(packet)
            self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame("PUBLISH")
        self.assertEqual(caught.exception.reason, "PACKET_SHAPE_INVALID")

    def test_credentials_and_will_round_trip_when_consistent(self):
        packet = {"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE,
                  "clean_session": True, "username": "zarc", "password": b"\x00\x01"}
        encoded = encode_frame(packet)
        # 6 name + 1 level + 1 flags + 2 keep alive + 9 client id + 6 user name + 4 password.
        self.assertEqual(encoded[1], 29)
        self.assertEqual(decode_frame(encoded),
                         {**packet, "protocol_name": "MQTT", "protocol_level": 4})


class OAIF6MQTTConnectFlagTests(unittest.TestCase):
    """The CONNECT field-combination guards: flags, interval and the three will shape axes.

    Each method drives one refusal through :func:`encode_frame`, i.e. through the same public
    entry point a caller uses, so the guard is pinned as reachable law and not as a helper that
    only fires when a test calls it directly.
    """

    def connect(self, **fields):
        """A minimal legal CONNECT plus the field under test."""
        return {"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE, **fields}

    def test_clean_session_flag_type_refuses(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=1))
        self.assertEqual(caught.exception.reason, "CLEAN_SESSION_TYPE_INVALID")
        self.assertIn("CONNECT clean_session is int", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=None))
        self.assertEqual(caught.exception.reason, "CLEAN_SESSION_TYPE_INVALID")
        self.assertIn("NoneType", str(caught.exception))

    def test_keep_alive_two_byte_bound_refuses(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(keep_alive=MAX_STRING_BYTES + 1))
        self.assertEqual(caught.exception.reason, "KEEPALIVE_OUT_OF_RANGE")
        self.assertIn("CONNECT keep_alive 65536", str(caught.exception))
        # Zero is in range for the field itself; only a will makes it contradictory, which the
        # separate KEEPALIVE_ZERO_WITH_WILL law reports.
        self.assertEqual(decode_frame(encode_frame(self.connect(keep_alive=0)))["keep_alive"], 0)

    def test_keep_alive_bound_refuses_bool_and_str(self):
        # ``True`` is an int in range under a naive comparison, so the guard's bool exclusion is
        # the only thing that keeps a flag-shaped value off the keep-alive field.
        for keep_alive in (True, False, "30", 30.0, -1):
            with self.subTest(keep_alive=keep_alive):
                with self.assertRaises(MqttTransportRefusal) as caught:
                    encode_frame(self.connect(keep_alive=keep_alive))
                self.assertEqual(caught.exception.reason, "KEEPALIVE_OUT_OF_RANGE")
                self.assertIn("keep_alive", str(caught.exception))

    def test_keep_alive_refusal_names_the_two_byte_field_not_a_string_cap(self):
        # The guard's ceiling is the two-byte Keep Alive interval, but the module spells that value
        # with ``MAX_STRING_BYTES``, the section 1.2.4 string cap, so the refusal text landed as an
        # unexplained 65535. Naming only: the numeric law is pinned unchanged above and below.
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(keep_alive=MAX_STRING_BYTES + 1))
        self.assertEqual(caught.exception.reason, "KEEPALIVE_OUT_OF_RANGE")
        detail = str(caught.exception)
        self.assertIn("CONNECT keep_alive 65536: out of range", detail)
        self.assertIn("two-byte Keep Alive field", detail)
        self.assertIn("0..65535", detail)
        self.assertNotIn("string", detail)
        # The bound is the field width, so it holds whatever the string cap happens to be: the
        # largest accepted interval encodes and reads back as itself.
        self.assertEqual(decode_frame(encode_frame(self.connect(keep_alive=MAX_STRING_BYTES)))
                         ["keep_alive"], MAX_STRING_BYTES)

    def test_will_shape_refuses_a_sequence_and_a_stray_key(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=True,
                                      will=("vehicle/speed", b"\x00", 0, False)))
        self.assertEqual(caught.exception.reason, "WILL_SHAPE_INVALID")
        self.assertIn("CONNECT will is tuple", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=True,
                                      will={"topic": "vehicle/speed", "qos": 0, "retian": False}))
        self.assertEqual(caught.exception.reason, "WILL_SHAPE_INVALID")
        self.assertIn("retian", str(caught.exception))

    def test_will_shape_refuses_a_dict_that_omits_the_topic(self):
        # Wave B measured the leak: ``set(will) <= {"topic", ...}`` is a subset test, so a will dict
        # with no ``topic`` satisfied the shape guard and the very next statement dereferenced
        # ``will["topic"]``. A bare KeyError escaped a module whose contract is a typed refusal.
        for will in ({"qos": 0}, {}, {"payload": b"\x00", "retain": False}):
            with self.subTest(will=str(will)), self.assertRaises(MqttTransportRefusal) as caught:
                encode_frame(self.connect(clean_session=True, will=will))
            self.assertEqual(caught.exception.reason, "WILL_SHAPE_INVALID")
            self.assertIn("omits ['topic']", str(caught.exception))
        # ``topic`` is the only mandatory member: payload, qos and retain keep their documented
        # defaults, so a topic-only will still encodes and reads back as a zero-length will message.
        encoded = encode_frame(self.connect(clean_session=True, will={"topic": "vehicle/speed"}))
        self.assertEqual(decode_frame(encoded)["will"], {"topic": "vehicle/speed",
                                                        "payload": b"", "qos": 0, "retain": False})

    def test_will_retain_flag_type_refuses(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=True, will={"topic": "vehicle/speed",
                                      "payload": b"\x00", "qos": 0, "retain": 1}))
        self.assertEqual(caught.exception.reason, "WILL_RETAIN_TYPE_INVALID")
        self.assertIn("CONNECT will retain is int", str(caught.exception))

    def test_will_payload_type_refuses_str_and_memory_backed_buffer(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=True, will={"topic": "vehicle/speed",
                                      "payload": "\x00\x00", "qos": 0, "retain": False}))
        self.assertEqual(caught.exception.reason, "WILL_PAYLOAD_TYPE_INVALID")
        self.assertIn("CONNECT will payload is str", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame(self.connect(clean_session=True, will={"topic": "vehicle/speed",
                                      "payload": bytearray(b"\x00"), "qos": 0, "retain": False}))
        self.assertEqual(caught.exception.reason, "WILL_PAYLOAD_TYPE_INVALID")
        self.assertIn("bytearray", str(caught.exception))

    def test_session_present_flag_type_refuses(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNACK", "session_present": 1, "return_code": 0})
        self.assertEqual(caught.exception.reason, "SESSION_PRESENT_TYPE_INVALID")
        self.assertIn("CONNACK session_present is int", str(caught.exception))


class OAIF6MQTTQosGuardTests(unittest.TestCase):
    """QoS type and the reserved value 3, on the encoding axis and on the wire nibble."""

    def test_qos_type_guard_refuses_str_and_bool(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": "1"})
        self.assertEqual(caught.exception.reason, "QOS_TYPE_INVALID")
        self.assertIn("PUBLISH qos is str", str(caught.exception))
        # The other caller of the same law is a SUBSCRIBE, where the value arrives as a dict
        # field rather than as a header bit.
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "SUBSCRIBE", "packet_id": PACKET_ID,
                          "subscriptions": [{"filter": "vehicle/speed", "qos": True}]})
        self.assertEqual(caught.exception.reason, "QOS_TYPE_INVALID")
        self.assertIn("qos is bool", str(caught.exception))

    def test_qos_reserved_value_refuses_on_the_encode_side(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": 3, "packet_id": PACKET_ID})
        self.assertEqual(caught.exception.reason, "QOS_RESERVED")
        self.assertIn("PUBLISH requests QoS 3", str(caught.exception))

    def test_qos_reserved_bits_refuse_on_the_decode_side(self):
        # 0x0e is DUP 1 | QoS bits 3 | RETAIN 0: section 2.2.2 reserves the value, so the reader
        # must name the reserved QoS rather than reporting a QoS 2 handshake or a stray DUP.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(3, 0x0e, TOPIC_FIELD + b"\x00\x2a"))
        self.assertEqual(caught.exception.reason, "QOS_RESERVED")
        self.assertIn("reserved QoS 3", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(crafted(3, 0x06, TOPIC_FIELD + b"\x00\x2a"))
        self.assertEqual(caught.exception.reason, "QOS_RESERVED")
        self.assertIn("PUBLISH", str(caught.exception))

    def test_publish_flag_type_refuses_int_flag_bits(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": 0, "retain": 0})
        self.assertEqual(caught.exception.reason, "PUBLISH_FLAG_TYPE_INVALID")
        self.assertIn("PUBLISH retain is int and dup is bool", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x00",
                          "qos": 1, "packet_id": PACKET_ID, "dup": 1})
        self.assertEqual(caught.exception.reason, "PUBLISH_FLAG_TYPE_INVALID")
        self.assertIn("dup is int", str(caught.exception))


class OAIF6MQTTStringAndTopicGuardTests(unittest.TestCase):
    """The section 1.2.4 string bound, the decode cursor bound and the matcher's operand types."""

    def test_overlong_string_refuses_before_the_frame_is_written(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "CONNECT", "client_id": "z" * (MAX_STRING_BYTES + 1),
                          "keep_alive": KEEPALIVE})
        self.assertEqual(caught.exception.reason, "STRING_TOO_LONG")
        self.assertIn("CONNECT client_id encodes to 65536 bytes", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_frame({"type": "PUBLISH", "topic": "z" * (MAX_STRING_BYTES + 1),
                          "payload": b"\x00"})
        self.assertEqual(caught.exception.reason, "STRING_TOO_LONG")
        self.assertIn("topic name encodes to 65536 bytes", str(caught.exception))
        # The bound is exact: 65535 bytes is the largest legal string, and it round-trips.
        edge = "z" * MAX_STRING_BYTES
        self.assertEqual(decode_frame(encode_frame({"type": "PUBLISH", "topic": edge,
                                                    "payload": b"\x01"}))["topic"], edge)

    def test_string_cursor_guard_bounds_the_decode_offset(self):
        # The two length bytes of section 1.2.4 must be inside the body the caller handed over:
        # a cursor past the end is a caller error, reported separately from truncation.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_text(b"\x00\x01z", 9, "PUBLISH topic")
        self.assertEqual(caught.exception.reason, "STRING_OFFSET_INVALID")
        self.assertIn("PUBLISH topic offset 9 against 3 bytes", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_text(b"\x00\x01z", -1, "PUBLISH topic")
        self.assertEqual(caught.exception.reason, "STRING_OFFSET_INVALID")
        self.assertIn("offset -1", str(caught.exception))
        # The bound is inclusive at the end, where the field simply is not there: truncation.
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_text(b"\x00\x01z", 3, "PUBLISH topic")
        self.assertEqual(caught.exception.reason, "PACKET_TRUNCATED")

    def test_remaining_length_type_guard_refuses_non_int(self):
        for value in ("12", 1.0, True, None, [12]):
            with self.subTest(value=value):
                with self.assertRaises(MqttTransportRefusal) as caught:
                    encode_length(value)
                self.assertEqual(caught.exception.reason, "LENGTH_TYPE_INVALID")
                self.assertIn("remaining length is", str(caught.exception))

    def test_topic_matcher_refuses_non_str_operands(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            topic_matches(b"vehicle/+", "vehicle/speed")
        self.assertEqual(caught.exception.reason, "TOPIC_TYPE_INVALID")
        self.assertIn("pattern is bytes and name is str", str(caught.exception))
        with self.assertRaises(MqttTransportRefusal) as caught:
            topic_matches("vehicle/+", None)
        self.assertEqual(caught.exception.reason, "TOPIC_TYPE_INVALID")
        self.assertIn("pattern is str and name is NoneType", str(caught.exception))


class OAIF6MQTTStreamedQosTest(unittest.TestCase):
    """The reserved-QoS header nibble still refuses when the packet arrives in pieces."""

    def test_reserved_qos_publish_refuses_after_a_split_delivery(self):
        # 0x06 is QoS bits 3 with DUP and RETAIN clear. The frame is cut at the varint boundary,
        # so the reader must carry the half-header, complete it, and then refuse on the flags --
        # not silently park the bytes as pending forever.
        frame = crafted(3, 0x06, TOPIC_FIELD + b"\x00\x2a\x04\xd2")
        self.assertEqual(len(frame), 21)
        # No family argument, per SocketPairPortabilityTests below: Linux implements socketpair(2)
        # for AF_UNIX only, so the explicit AF_INET form errors with ENOTSUPPORTED there while it
        # silently succeeds on Windows hosts. The family-less call is a real kernel stream pair on
        # both, which is what this module's docstring already claims.
        sender, receiver = socket.socketpair()
        stream = PacketStream()
        try:
            sender.settimeout(5)
            receiver.settimeout(5)
            for piece in (frame[:1], frame[1:3], frame[3:]):
                sender.sendall(piece)
                received = b""
                while len(received) < len(piece):
                    chunk = receiver.recv(4096)
                    self.assertTrue(chunk, "the socket pair closed before the piece arrived")
                    received += chunk
                try:
                    packets = stream.feed(received)
                except MqttTransportRefusal as error:
                    self.assertEqual(error.reason, "QOS_RESERVED")
                    self.assertIn("reserved QoS 3", str(error))
                    self.assertEqual(stream.poisoned, "QOS_RESERVED")
                    # Nothing is consumed on a refusal, so the held bytes are the whole packet.
                    self.assertEqual(stream.pending(), len(frame))
                    break
            else:
                self.fail("a reserved-QoS PUBLISH crossed the streaming reader")
        finally:
            sender.close()
            receiver.close()


class OAIF6MQTTMappingTests(unittest.TestCase):
    """The selector-to-topic mapping and the payload law are keyed to the pinned row."""

    def test_pinned_row_maps_to_topic_and_back(self):
        row = pinned_row()
        topic = event_filter(row)
        self.assertEqual(topic, "/".join(list(TOPIC_NAMESPACE) + [row["target"].lower(),
                                                                 row["edition"], row["selector"]]))
        self.assertEqual(topic, selector_to_topic(row["selector"], target=row["target"],
                                                 edition=row["edition"]))
        mapped = topic_to_selector(topic)
        self.assertEqual(mapped["selector"], row["selector"])
        self.assertEqual(mapped["target_level"], row["target"].lower())
        self.assertEqual(mapped["edition_level"], row["edition"])
        self.assertTrue(topic_matches(topic, topic))
        with self.assertRaises(MqttTransportRefusal) as caught:
            topic_to_selector("some/foreign/topic")
        self.assertEqual(caught.exception.reason, "TOPIC_NAMESPACE_MISMATCH")
        with self.assertRaises(MqttTransportRefusal) as caught:
            selector_to_topic("vehicle/speed", target="MQTT#", edition="5.0")
        self.assertEqual(caught.exception.reason, "MAPPING_LEVEL_INVALID")

    def test_pinned_row_publish_round_trips(self):
        row = pinned_row()
        artifact = event_publish_packet(row, 1234, packet_id=7)
        self.assertEqual(artifact["payload_law"], PAYLOAD_LAW)
        self.assertEqual(artifact["payload_hex"], "04d2")
        self.assertEqual(artifact["protocol"], PROTOCOL_VERSION)
        self.assertEqual(artifact["selector"], row["selector"])
        self.assertEqual(artifact["member"], row["member"])
        self.assertEqual(artifact["datatype"], row["datatype"])
        self.assertEqual(artifact["declared_loss"], list(row["loss"]))
        observed = read_event_publish(row, bytes.fromhex(artifact["frame_hex"]))
        self.assertEqual(observed["value"], 1234)
        self.assertEqual(observed["topic"], artifact["topic"])
        self.assertEqual(observed["qos"], 1)
        self.assertEqual(observed["unit"], row["unit"])
        self.assertEqual(observed["meaning"], row["meaning"])
        zero = event_publish_packet(row, 0, qos=0)
        self.assertEqual(read_event_publish(row, bytes.fromhex(zero["frame_hex"]))["value"], 0)
        self.assertIsNone(zero["packet_id"])
        high = event_publish_packet(row, 65535, qos=1, packet_id=65535, dup=True)
        self.assertEqual(read_event_publish(row, bytes.fromhex(high["frame_hex"]))["value"], 65535)
        self.assertTrue(read_event_publish(row, bytes.fromhex(high["frame_hex"]))["dup"])

    def test_artifact_declares_no_broker_and_no_delivery_claim(self):
        row = pinned_row()
        artifact = event_publish_packet(row, 1, packet_id=1)
        for field in ("schema", "payload_law", "delivery", "acceptance", "scope",
                      "unit_conversion", "meaning_carrier", "declared_loss"):
            self.assertIn(field, artifact)
        self.assertEqual(artifact["delivery"], "NOT RUN")
        self.assertEqual(artifact["acceptance"], "NOT RUN")
        self.assertIn("NO_BROKER_PRESENT", artifact["scope"])
        self.assertEqual(artifact["unit_conversion"], "NONE_ADMISSIBLE")

    def test_unit_law_admits_no_scaling_step(self):
        row = pinned_row()
        self.assertEqual(row["unit"], "1")
        self.assertEqual(conversion_factor(row["unit"], row["unit"]), Decimal(1))
        with self.assertRaises(InteropRefusal) as caught:
            conversion_factor(row["unit"], "km/h")
        self.assertEqual(caught.exception.reason, "CONVERSION_UNSUPPORTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            event_publish_packet({**row, "unit": "km/h"}, 1, packet_id=1)
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_UNSUPPORTED")

    def test_mapping_row_laws_refuse_other_shapes(self):
        row = pinned_row()
        require_mapping_row(row)
        for mutation, reason in (({"member": "property"}, "MAPPING_MEMBER_UNSUPPORTED"),
                                 ({"datatype": "float128"}, "PAYLOAD_DATATYPE_UNSUPPORTED"),
                                 ({"loss": ["identity"]}, "MAPPING_LOSS_UNSUPPORTED"),
                                 ({"mandatory": ["identity"]}, "MAPPING_OBLIGATION_UNSUPPORTED"),
                                 ({"selector": "vehicle/#"}, "WILDCARD_IN_TOPIC_NAME"),
                                 ({"edition": ""}, "MAPPING_ROW_INCOMPLETE")):
            with self.subTest(mutation=str(mutation)):
                with self.assertRaises(MqttTransportRefusal) as caught:
                    event_publish_packet({**row, **mutation}, 1, packet_id=1)
                self.assertIn(caught.exception.reason, {reason, "MAPPING_AXIS_INVALID"})
        with self.assertRaises(MqttTransportRefusal) as caught:
            require_mapping_row({key: value for key, value in row.items() if key != "meaning"})
        self.assertEqual(caught.exception.reason, "MAPPING_ROW_INCOMPLETE")
        with self.assertRaises(MqttTransportRefusal) as caught:
            require_mapping_row("MQTT 5.0 vehicle/speed")
        self.assertEqual(caught.exception.reason, "MAPPING_ROW_SHAPE_INVALID")

    def test_publish_from_another_mapping_refuses(self):
        row = pinned_row()
        frame = bytes.fromhex(event_publish_packet(row, 5, packet_id=5)["frame_hex"])
        foreign = frame.replace(b"/" + row["edition"].encode() + b"/", b"/4.4/")
        self.assertNotEqual(foreign, frame)
        with self.assertRaises(MqttTransportRefusal) as caught:
            read_event_publish(row, foreign)
        self.assertEqual(caught.exception.reason, "MAPPING_DISAGREEMENT")
        with self.assertRaises(MqttTransportRefusal) as caught:
            read_event_publish(row, encode_frame({"type": "PUBACK", "packet_id": 3}))
        self.assertEqual(caught.exception.reason, "PACKET_TYPE_UNSUPPORTED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            read_event_publish(row, "zarc/oaif6/mqtt/5.0/vehicle/speed")
        self.assertEqual(caught.exception.reason, "PACKET_TYPE_INVALID")

    def test_payload_law_is_zarcs_own_big_endian_table(self):
        self.assertEqual(encode_event_payload("uint16", 0x1234), b"\x12\x34")
        self.assertNotEqual(encode_event_payload("uint16", 0x1234), b"\x34\x12")
        vectors = (("uint8", 255, b"\xff"), ("uint16", 65535, b"\xff\xff"),
                   ("uint32", 1, b"\x00\x00\x00\x01"), ("uint64", 1, b"\x00" * 7 + b"\x01"),
                   ("int16", -2, b"\xff\xfe"), ("int8", -1, b"\xff"), ("int32", -1, b"\xff" * 4),
                   ("bool", True, b"\x01"), ("bool", False, b"\x00"),
                   ("string", "ok", b"ok"), ("bytes", b"\x01\x02", b"\x01\x02"),
                   ("float32", 0.5, b"?\x00\x00\x00"),
                   ("float64", 1.0, b"?\xf0\x00\x00\x00\x00\x00\x00"))
        for datatype, value, expected in vectors:
            with self.subTest(datatype=datatype, value=value):
                self.assertEqual(encode_event_payload(datatype, value), expected)
                self.assertEqual(decode_event_payload(datatype, expected), value)
        with self.assertRaises(MqttTransportRefusal) as caught:
            encode_event_payload("uint64", 2**64)
        self.assertEqual(caught.exception.reason, "PAYLOAD_RANGE")
        self.assertEqual(decode_event_payload("uint64", b"\xff" * 8), 2**64 - 1)
        for datatype, value, reason in (("uint16", 65536, "PAYLOAD_RANGE"),
                                        ("uint16", -1, "PAYLOAD_RANGE"),
                                        ("int16", 32768, "PAYLOAD_RANGE"),
                                        ("uint16", True, "PAYLOAD_TYPE_INVALID"),
                                        ("bool", 1, "PAYLOAD_TYPE_INVALID"),
                                        ("string", b"bytes", "STRING_TYPE_INVALID"),
                                        ("string", "bad\x00value", "STRING_CODE_POINT_FORBIDDEN"),
                                        ("float32", 1e40, "PAYLOAD_NOT_REPRESENTABLE"),
                                        ("float32", float("inf"), "PAYLOAD_NOT_REPRESENTABLE"),
                                        ("float32", 1 / 3, "PAYLOAD_NOT_REPRESENTABLE"),
                                        ("uint16", "x", "PAYLOAD_TYPE_INVALID"),
                                        ("float16", 1.0, "PAYLOAD_DATATYPE_UNSUPPORTED")):
            with self.subTest(datatype=datatype, value=value), self.assertRaises(MqttTransportRefusal) as caught:
                encode_event_payload(datatype, value)
            self.assertEqual(caught.exception.reason, reason)
        for datatype, raw, reason in (("uint16", b"\x00", "PAYLOAD_WIDTH"),
                                      ("uint16", b"\x00\x00\x00", "PAYLOAD_WIDTH"),
                                      ("bool", b"\x02", "PAYLOAD_BOOL_INVALID"),
                                      ("bool", b"", "PAYLOAD_WIDTH"),
                                      ("string", b"\xff\xfe", "PAYLOAD_STRING_NOT_UTF8"),
                                      ("string", b"a\x00b", "STRING_CODE_POINT_FORBIDDEN")):
            with self.subTest(datatype=datatype, raw=raw.hex()), self.assertRaises(MqttTransportRefusal) as caught:
                decode_event_payload(datatype, raw)
            self.assertEqual(caught.exception.reason, reason)


class OAIF6MQTTStreamTests(unittest.TestCase):
    """Partial delivery across a real socket buffer, reassembled by the streaming reader."""

    def setUp(self):
        # No family argument. On Linux `_socket.socketpair` only creates AF_UNIX pairs and an
        # explicit AF_INET raises OSError [Errno 95] Operation not supported, which is what
        # consolidated run 52702000573 did here (job 163103418709, 6 errors, and the same 6 in
        # native-review's discovery leg). On this authoring host Python has no AF_UNIX at all,
        # so the family-less call is answered with an emulated loopback AF_INET pair -- measured
        # `a.family == 2` here -- which is why the file looked healthy locally and was broken
        # where the verdict is produced. The family-less form is the only one that is a real
        # kernel stream socket on both, and it is the form every other test in this repository
        # already uses; it is also the form this module's own docstring claims.
        self.sender, self.receiver = socket.socketpair()
        for sock in (self.sender, self.receiver):
            sock.settimeout(5)

    def tearDown(self):
        for sock in (self.sender, self.receiver):
            sock.close()

    def pump(self, stream, data, *, final=False):
        """Send one slice over the socket and read exactly that slice back, however it is split.

        The reader loop keeps receiving until the whole slice is in hand, so a short kernel
        delivery cannot strand bytes in the socket buffer and make a later packet vanish; the
        partial-delivery pressure comes from the slice boundaries, which cut through packets.
        """
        self.sender.sendall(data)
        received = b""
        while len(received) < len(data):
            chunk = self.receiver.recv(4096)
            self.assertTrue(chunk, "the socket pair closed before the slice arrived")
            received += chunk
        return received, stream.feed(received)

    def test_publish_crosses_socket_in_chunks_and_reassembles(self):
        row = pinned_row()
        frame = bytes.fromhex(event_publish_packet(row, 4095, packet_id=99)["frame_hex"])
        stream = PacketStream()
        completed, previous = [], 0
        for stop in (1, 3, 6, 17, len(frame)):
            received, packets = self.pump(stream, frame[previous:stop])
            self.assertTrue(received)
            completed.extend(packets)
            if stop < len(frame):
                self.assertEqual(packets, [])
                self.assertGreater(stream.pending(), 0)
            previous = stop
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0]["type"], "PUBLISH")
        self.assertEqual(completed[0]["packet_id"], 99)
        self.assertEqual(stream.pending(), 0)
        observed = read_event_publish(row, frame)
        self.assertEqual(observed["value"], 4095)
        self.assertEqual(completed[0]["payload"], b"\x0f\xff")
        self.assertEqual(encode_frame(completed[0]), frame)

    def test_publish_acknowledge_and_publish_qos_zero_over_socket(self):
        publish = encode_frame({"type": "PUBACK", "packet_id": PACKET_ID})
        stream = PacketStream()
        received, packets = self.pump(stream, publish)
        self.assertEqual(packets, [decode_frame(publish)])
        self.assertEqual(len(received), 4)
        row = pinned_row()
        frame = bytes.fromhex(event_publish_packet(row, 7, qos=0)["frame_hex"])
        echo = PacketStream()
        _, second = self.pump(echo, frame[:2])
        self.assertEqual(second, [])
        _, third = self.pump(echo, frame[2:])
        self.assertEqual(len(third), 1)
        self.assertEqual(third[0]["qos"], 0)
        self.assertIsNone(third[0]["packet_id"])
        self.assertEqual(read_event_publish(row, frame)["value"], 7)

    def test_subscribe_exchange_over_socket_pair(self):
        row = pinned_row()
        pattern = event_filter(row)
        subscribe = encode_frame({"type": "SUBSCRIBE", "packet_id": PACKET_ID,
                                 "subscriptions": [{"filter": pattern, "qos": 1}]})
        stream = PacketStream()
        collected, previous = [], 0
        for stop in (1, 2, 5, 9, len(subscribe)):
            _, packets = self.pump(stream, subscribe[previous:stop])
            collected.extend(packets)
            previous = stop
        self.assertEqual(len(collected), 1)
        request = collected[0]
        self.assertEqual(request["type"], "SUBSCRIBE")
        self.assertEqual(request["packet_id"], PACKET_ID)
        self.assertEqual(request["subscriptions"], [{"filter": pattern, "qos": 1}])
        self.assertTrue(topic_matches(request["subscriptions"][0]["filter"], pattern))
        answer = encode_frame({"type": "SUBACK", "packet_id": request["packet_id"],
                              "return_codes": [1]})
        echo = PacketStream()
        _, replies = self.pump(echo, answer)
        self.assertEqual(replies, [{"type": "SUBACK", "packet_id": PACKET_ID, "return_codes": [1]}])
        removal = encode_frame({"type": "UNSUBSCRIBE", "packet_id": 9, "filters": [pattern]})
        gone = PacketStream()
        _, acks = self.pump(gone, removal)
        self.assertEqual(acks[0]["filters"], [pattern])
        self.assertEqual(acks[0]["type"], "UNSUBSCRIBE")

    def test_back_to_back_packets_and_poisoned_stream(self):
        blob = (encode_frame({"type": "CONNECT", "client_id": "zarc-e6", "keep_alive": KEEPALIVE})
                + encode_frame({"type": "CONNACK", "return_code": 0})
                + encode_frame({"type": "PUBLISH", "topic": "vehicle/speed", "payload": b"\x04\xd2",
                               "qos": 0}) + encode_frame({"type": "PINGREQ"})
                + encode_frame({"type": "PINGRESP"}) + encode_frame({"type": "DISCONNECT"}))
        stream = PacketStream()
        gathered, previous = [], 0
        while previous < len(blob):
            stop = min(len(blob), previous + 7)
            _, packets = self.pump(stream, blob[previous:stop])
            gathered.extend(packets)
            previous = stop
        self.assertEqual([packet["type"] for packet in gathered],
                         ["CONNECT", "CONNACK", "PUBLISH", "PINGREQ", "PINGRESP", "DISCONNECT"])
        self.assertEqual(gathered[2]["payload"], b"\x04\xd2")
        self.assertEqual(stream.pending(), 0)
        with self.assertRaises(MqttTransportRefusal) as caught:
            self.pump(stream, b"\x30\x02\x00\x00")
        self.assertEqual(caught.exception.reason, "TOPIC_EMPTY")
        self.assertEqual(stream.poisoned, "TOPIC_EMPTY")
        with self.assertRaises(MqttTransportRefusal) as caught:
            stream.feed(b"\xc0\x00")
        self.assertEqual(caught.exception.reason, "STREAM_POISONED")

    def test_stream_bounds_and_whole_buffer_rejection(self):
        with self.assertRaises(MqttTransportRefusal) as caught:
            PacketStream(limit=0)
        self.assertEqual(caught.exception.reason, "STREAM_LIMIT_INVALID")
        stream = PacketStream(limit=32)
        with self.assertRaises(MqttTransportRefusal) as caught:
            stream.feed(b"\x30\x1f" + b"\x00" * 31)
        self.assertEqual(caught.exception.reason, "STREAM_OVERFLOW")
        with self.assertRaises(MqttTransportRefusal) as caught:
            stream.feed(b"\xc0\x00")
        self.assertEqual(caught.exception.reason, "STREAM_POISONED")
        with self.assertRaises(MqttTransportRefusal) as caught:
            decode_frame(encode_frame({"type": "PINGREQ"}) + encode_frame({"type": "PINGRESP"}))
        self.assertEqual(caught.exception.reason, "PACKET_TRAILER")
        with self.assertRaises(MqttTransportRefusal) as caught:
            PacketStream().feed("bytes")
        self.assertEqual(caught.exception.reason, "STREAM_INPUT_TYPE_INVALID")

    def test_no_independent_implementation_is_claimed(self):
        row = pinned_row()
        artifact = event_publish_packet(row, 42, packet_id=42)
        observed = read_event_publish(row, bytes.fromhex(artifact["frame_hex"]))
        self.assertEqual(observed["source_authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(observed["scope"], "ZARC_DECODED_ZARC_BYTES_NO_BROKER_PRESENT")
        self.assertEqual(artifact["scope"], "ZARC_ENCODED_MQTT_BYTES_NO_BROKER_PRESENT")
        self.assertEqual(artifact["frame_hex"], encode_frame(decode_frame(
            bytes.fromhex(artifact["frame_hex"]))).hex())


class SocketPairPortabilityTests(unittest.TestCase):
    """Refuse a socket pair the host that renders verdicts cannot create.

    Measured, not inferred: consolidated run `52702000573` at `main 44be878e1c82` lost six
    streaming tests in `verify-studio-journeys / native / host` (job `163103418709`) and the same
    six in `native-review` (job `163103416563`) to `OSError: [Errno 95] Operation not supported`,
    raised by `socket.socketpair(socket.AF_INET, socket.SOCK_STREAM)`. Linux implements
    `socketpair(2)` for AF_UNIX only, while Python answers the family-less call with an emulated
    loopback pair on Windows -- so the file was green on the host that wrote it and red on the
    host that decides. Every other socket-pair test in this repository uses the family-less form,
    which works on both, and this module's own docstring already says ``socket.socketpair()``.

    The census is taken with `ast`, not with a text scan, for a reason this class also
    demonstrates: a textual detector matches the quoted pre-fix form in the control below. A
    parsed detector matches only a call the interpreter would really make, so the guard cannot be
    satisfied -- or tripped -- by prose.
    """

    TESTS_ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def unportable_sites(source, name):
        """`[(file, line)]` for every socket-pair call in `source` that names a family or type."""
        found = []
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call) or not (node.args or node.keywords):
                continue
            target = node.func
            attribute = (isinstance(target, ast.Attribute) and target.attr == "socketpair"
                         and isinstance(target.value, ast.Name) and target.value.id == "socket")
            bare = isinstance(target, ast.Name) and target.id == "socketpair"
            if attribute or bare:
                found.append((name, node.lineno))
        return found

    def census(self):
        """`(offenders, textual_sites)` over every tracked test file, read once."""
        offenders, texts = [], 0
        for path in sorted(self.TESTS_ROOT.rglob("test_*.py")):
            source = path.read_text(encoding="utf-8")
            texts += source.count("socket.socketpair(")
            offenders.extend(self.unportable_sites(source,
                                                   path.relative_to(self.TESTS_ROOT).as_posix()))
        return offenders, texts

    def test_the_census_reads_a_real_socket_pair_surface(self):
        offenders, texts = self.census()
        self.assertGreaterEqual(texts, 20,
                                f"only {texts} socket pairs under tests/ - the scan is looking at "
                                "nothing, so a zero here would not be a measurement")
        self.assertEqual(len(offenders), 0,
                         "the whole-tree census found an explicit-family pair: "
                         + "; ".join(f"{name}:{line}" for name, line in offenders))

    def test_no_test_asks_for_a_family_the_ci_host_cannot_create(self):
        sites, _ = self.census()
        self.assertEqual(sites, [],
                         "a socket pair created with an explicit family is not portable: "
                         + "; ".join(f"{name}:{line}" for name, line in sites))

    def test_the_detector_fires_on_the_shape_that_broke_ci(self):
        broken = "a, b = socket.socketpair(socket.AF_INET, socket.SOCK_STREAM)"
        self.assertEqual(self.unportable_sites(broken, "probe"), [("probe", 1)])
        self.assertEqual(self.unportable_sites("a, b = socket.socketpair()", "probe"), [])
        self.assertEqual(self.unportable_sites("a, b = socketpair(socket.AF_UNIX)", "probe"),
                         [("probe", 1)], "the imported spelling is the same call")

    def test_the_pair_this_file_streams_over_is_a_byte_stream(self):
        sender, receiver = socket.socketpair()
        try:
            self.assertEqual(sender.type, socket.SOCK_STREAM)
            sender.sendall(b"\x01\x02")
            self.assertEqual(receiver.recv(2), b"\x01\x02")
        finally:
            sender.close()
            receiver.close()


if __name__ == "__main__":
    unittest.main()
