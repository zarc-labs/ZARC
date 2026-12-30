# SPDX-License-Identifier: Apache-2.0
"""Sparkplug B payload, topic grammar and session-law tests for the ZARC Edition 6 codec.

Expected byte strings are derived in the comments from the field tables, not read back out of the
codec, so the codec is pinned. This exercises ZARC's encoder against ZARC's decoder only: no MQTT
broker, no Eclipse Tahu host and no Ignition/Sparkplug server has ever seen these bytes, which is why
the tier stops at SYNTHETIC_EXCHANGE and why ``transport`` stays NOT RUN.
"""
import sys
import unittest
from unittest import mock

import engineering.simulation.oaif6_sparkplug_b as sparkplug_module
from engineering.integration.oaif import edition6_interop_ledger
from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, load_ledger, require_admitted,
)
from engineering.simulation.oaif6_protobuf_wire import WireRefusal
from engineering.simulation.oaif6_sparkplug_b import (
    BDSEQ_METRIC, DATATYPE_CODES, DATATYPE_SLOTS, DEVICE_MESSAGE_TYPES, LEDGER_DATATYPES, MAX_METRICS,
    METRIC_SCHEMA, MESSAGE_TYPES,
    NODE_MESSAGE_TYPES,
    PAYLOAD_SCHEMA, SparkplugSession, decode_metric, decode_payload, decode_topic,
    edition6_sparkplug_exchange, encode_metric, encode_payload, encode_topic,
    metric_value_encode, nested_metric_decode, parse_topic, register_mapping_row, sparkplug_metric_for,
)

GROUP, NODE, DEVICE = "Factory1", "plc1", "pump1"
DEVICE_SPEED = "vehicle/speed"
#: The (target, edition, selector) tuples the pinned Edition 6 register declares and whose datatypes
#: this payload can carry. Transcribed from ``contract/edition6/mappings.json`` (measured 2026-12-30) and
#: re-checked against the corpus in every test below, so a corpus edit turns these red instead of
#: quietly making them vacuous.
REGISTERED_TUPLES = (("Sparkplug", "3.0.0", "vehicle/speed"), ("Protobuf", "proto3", "123"))
#: Plausible spellings the register does not declare, including the payload family's other name for the
#: target: the catalogue spells it ``Sparkplug``, so ``Sparkplug B`` is absent, not a synonym.
UNREGISTERED_TUPLES = (("Sparkplug", "3.0.0", "vehicle/other"), ("Sparkplug B", "3.0.0", "vehicle/speed"),
                       ("Sparkplug", "2.2", "vehicle/speed"))
#: seq is one octet, so 256 admissible values: 0 through 255.
SEQ_WRAP_VALUE = 256


def register_admission(key):
    """(strongest ledger row for a tuple, does the register admit it) -- read, not remembered.

    Added 2026-12-30 (interoperability wave E integration). This file used to assert that both of its
    registered tuples refuse admission. Interoperability wave D earned `E6I-S-SPARKPLUG-B` and
    `E6I-S-PROTOBUF-FWD`, which made that constant a false claim about the register rather than a finding
    about the payload codec, and it is the reason the consolidated `tests/simulation` leg went red. The
    answer is derived from the rows now, so the exchange stays pinned to the register in either state and
    a demotion is as visible as a promotion.
    """
    rows = [row for row in load_ledger()["rows"]
            if (row["target"], row["edition"], row["selector"]) == key]
    if not rows:
        return None, False
    best = max(rows, key=lambda row: edition6_interop_ledger.tier_rank(row["evidence_tier"]))
    admits = edition6_interop_ledger.tier_rank(best["evidence_tier"]) >= \
        edition6_interop_ledger.tier_rank("METADATA_PROJECTION")
    return best, admits
#: The carrier kind each Metric slot is declared with, transcribed from the field table.
SLOT_KINDS = {"int_value": "uint32", "long_value": "uint64", "float_value": "float",
              "double_value": "double", "boolean_value": "bool", "string_value": "string",
              "bytes_value": "bytes", "dataset_value": "message", "property_value": "message"}


def payload_of(metrics, seq=0, **extra):
    record = {"metrics": metrics, "seq": seq}
    record.update(extra)
    return encode_payload(record)


class OAIF6SparkplugBTests(unittest.TestCase):
    """Topic strings, payload bytes, the value oneof and the birth/data/death state machine."""

    def assert_refusal(self, token, call, *arguments, **keyword):
        with self.subTest(token=token):
            try:
                call(*arguments, **keyword)
            except WireRefusal as error:
                self.assertEqual(error.token, token, str(error))
            else:
                self.fail(f"{getattr(call, '__name__', call)} accepted input that must refuse {token}")

    def assert_refusal_names(self, token, operands, call, *arguments, **keyword):
        """Refuse with this token and name the operand in the detail, so a swapped token cannot pass.

        Returning the refusal lets a method pin the expectation text where the bound is the substance
        of the law.
        """
        with self.subTest(token=token):
            try:
                call(*arguments, **keyword)
            except WireRefusal as error:
                self.assertEqual(error.token, token, str(error))
                for operand in operands:
                    self.assertIn(operand, error.detail,
                                  f"{token} detail {error.detail!r} does not name {operand!r}")
                return error
            self.fail(f"{getattr(call, '__name__', call)} accepted input that must refuse {token}")

    def test_topic_grammar_is_a_plain_string_codec(self):
        self.assertEqual(encode_topic(GROUP, "NBIRTH", NODE), f"spBv1.0/{GROUP}/NBIRTH/{NODE}")
        self.assertEqual(encode_topic(GROUP, "DDATA", NODE, DEVICE),
                         f"spBv1.0/{GROUP}/DDATA/{NODE}/{DEVICE}")
        self.assertEqual(parse_topic("spBv1.0/g/DBIRTH/n/d"),
                         {"group_id": "g", "message_type": "DBIRTH", "node_id": "n", "device_id": "d"})
        # decode_topic is the codec's paired name for the same contract, so it reads the encode output.
        self.assertEqual(decode_topic(encode_topic("g", "NDEATH", "n")),
                         {"group_id": "g", "message_type": "NDEATH", "node_id": "n", "device_id": None})
        for message_type in MESSAGE_TYPES:
            device_scoped = message_type in DEVICE_MESSAGE_TYPES
            topic = encode_topic(GROUP, message_type, NODE, DEVICE if device_scoped else None)
            self.assertEqual(topic.split("/")[0], "spBv1.0")
            self.assertEqual(parse_topic(topic)["message_type"], message_type)
        self.assertTrue(NODE_MESSAGE_TYPES + DEVICE_MESSAGE_TYPES == MESSAGE_TYPES)
        # No transport object anywhere: a topic is a str, and no MQTT client library is loaded.
        self.assertIsInstance(encode_topic(GROUP, "NDATA", NODE), str)
        self.assertFalse([name for name in sys.modules if name.partition(".")[0] in
                          ("paho", "gmqtt", "async_mqtt", "hbmqtt")])

    def test_topic_refusals(self):
        # 'NDATH' and 'DDATH' are not message types; the grammar spells NDEATH and DDEATH.
        self.assert_refusal("TOPIC_MESSAGE_TYPE_UNKNOWN", encode_topic, GROUP, "NDATH", NODE)
        self.assert_refusal("TOPIC_MESSAGE_TYPE_UNKNOWN", encode_topic, GROUP, "DDATH", NODE, DEVICE)
        self.assert_refusal("TOPIC_MESSAGE_TYPE_UNKNOWN", parse_topic, "spBv1.0/g/BDEATH/n")
        self.assert_refusal("TOPIC_ROOT_MISMATCH", parse_topic, "spAv1.0/g/NBIRTH/n")
        self.assert_refusal("TOPIC_SHAPE", encode_topic, GROUP, "NBIRTH", NODE, DEVICE)
        self.assert_refusal("TOPIC_SHAPE", encode_topic, GROUP, "DBIRTH", NODE)
        self.assert_refusal("TOPIC_SHAPE", parse_topic, "spBv1.0/g/NBIRTH")
        self.assert_refusal("TOPIC_SHAPE", parse_topic, "spBv1.0/g/NBIRTH/n/d/extra")
        self.assert_refusal("TOPIC_SEGMENT_UNSAFE", encode_topic, "bad/group", "NBIRTH", NODE)
        self.assert_refusal("TOPIC_SEGMENT_UNSAFE", encode_topic, GROUP, "NBIRTH", "wild#card")
        self.assert_refusal("TOPIC_SEGMENT_UNSAFE", encode_topic, GROUP, "NBIRTH", "")
        self.assert_refusal("TOPIC_SEGMENT_UNSAFE", encode_topic, GROUP, "NBIRTH", "n d")
        self.assert_refusal("TOPIC_TYPE", parse_topic, b"spBv1.0/g/NBIRTH/n")

    def test_payload_exact_bytes(self):
        # Metric{name="a"(1,LEN) datatype=UInt16->6(4,VARINT) int_value=7(9,VARINT)} = 7 octets,
        # framed as Payload.metrics(4,LEN) -> 22 07 .., then Payload.seq(6,VARINT)=0 -> 30 00.
        raw = payload_of([{"name": "a", "datatype": "UInt16", "value": 7}])
        self.assertEqual(raw, b"\x22\x07\x0a\x01a\x20\x06\x48\x07\x30\x00")
        self.assertEqual(raw, payload_of([{"name": "a", "datatype": "UInt16", "value": 7}], seq=0))
        # An alias-only metric: alias(2,VARINT)=1, datatype(4)=7 UInt32, int_value(9)=250 -> fa 01.
        alias_bytes = payload_of([{"alias": 1, "datatype": "UInt32", "value": 250}], seq=3)
        self.assertEqual(alias_bytes, b"\x22\x07\x10\x01\x20\x07\x48\xfa\x01\x30\x03")
        # is_null(7,VARINT)=1 with datatype String(12) and no carrier: 20 0c 38 01.
        null_bytes = payload_of([{"name": "n", "datatype": "String", "is_null": True, "value": None}])
        self.assertEqual(null_bytes, b"\x22\x07\x0a\x01n\x20\x0c\x38\x01\x30\x00")
        self.assertEqual(decode_payload(null_bytes)["metrics"][0],
                         {"name": "n", "datatype": "String", "is_null": True, "unknown_fields": 0})
        # Payload timestamp(5) = 1 -> 28 01, ahead of the seq field because the schema declares it first.
        stamped = payload_of([{"name": "a", "datatype": "UInt16", "value": 7}], seq=1, timestamp=1)
        self.assertEqual(stamped, b"\x22\x07\x0a\x01a\x20\x06\x48\x07\x28\x01\x30\x01")
        self.assertEqual(decode_payload(stamped)["timestamp"], 1)

    def test_metric_encoding_is_the_declared_field_table(self):
        numbers = {field.name: (field.number, field.kind) for field in METRIC_SCHEMA.fields}
        self.assertEqual(numbers["name"], (1, "string"))
        self.assertEqual(numbers["alias"], (2, "uint64"))
        self.assertEqual(numbers["timestamp"], (3, "uint64"))
        self.assertEqual(numbers["datatype"], (4, "uint32"))
        self.assertEqual(numbers["is_null"], (7, "bool"))
        for slot, number in (("int_value", 9), ("long_value", 10), ("float_value", 11),
                             ("double_value", 12), ("boolean_value", 13), ("string_value", 14),
                             ("bytes_value", 15), ("dataset_value", 16), ("property_value", 17)):
            self.assertEqual(numbers[slot], (number, SLOT_KINDS[slot]), slot)
            self.assertIn(METRIC_SCHEMA.field(slot).wire, (0, 1, 2, 5), slot)
        payload_numbers = {field.name: field.number for field in PAYLOAD_SCHEMA.fields}
        self.assertEqual(payload_numbers, {"metrics": 4, "timestamp": 5, "seq": 6, "uuid": 7})

    def test_typed_value_oneof_carriers(self):
        cases = (("Int8", -5), ("Int16", -300), ("Int32", -70000), ("Int64", -2**40),
                 ("UInt8", 255), ("UInt16", 65535), ("UInt32", 2**32 - 1), ("UInt64", 2**64 - 1),
                 ("Float", 1.5), ("Double", -2.25), ("Boolean", True), ("String", "sparkplug"),
                 ("Text", "note"), ("DateTime", 1700000000000), ("ByteArray", b"\x00\xff"),
                 ("Image", b"\x89PNG"))
        for datatype, value in cases:
            with self.subTest(datatype=datatype):
                raw = payload_of([{"name": "m", "datatype": datatype, "value": value}])
                parsed = decode_payload(raw)["metrics"][0]
                self.assertEqual(parsed["datatype"], datatype)
                self.assertEqual(parsed["value"], value)
                self.assertEqual(parsed["unknown_fields"], 0)
        # Signed integers travel inside the unsigned carrier as a 32-bit two's complement.
        self.assertEqual(metric_value_encode("Int8", -5), ("int_value", "uint32", 4294967291))
        self.assertEqual(metric_value_encode("UInt64", 2**64 - 1), ("long_value", "uint64", 2**64 - 1))

    def test_nested_dataset_and_property_value(self):
        data_set = {"columns": ["speed", "label"], "types": ["UInt16", "String"],
                    "rows": [{"speed": 7, "label": "q"}, {"speed": 8, "label": "r"}]}
        raw = payload_of([{"name": "ds", "datatype": "DataSet", "value": data_set}])
        parsed = decode_payload(raw)["metrics"][0]
        self.assertEqual(parsed["datatype"], "DataSet")
        self.assertEqual(parsed["value"], data_set)
        self.assertTrue(len(data_set["columns"]) == len(parsed["value"]["rows"][0]))
        prop = {"key": "unit", "datatype": "String", "value": "1"}
        prop_raw = payload_of([{"name": "pv", "datatype": "PropertyValue", "value": prop}])
        self.assertEqual(decode_payload(prop_raw)["metrics"][0]["value"], prop)
        self.assertEqual(decode_payload(payload_of([{"name": "pn", "datatype": "PropertyValue",
                                                    "value": {"key": "k", "is_null": True}}]))
                         ["metrics"][0]["value"], {"datatype": "Unknown", "key": "k", "is_null": True})

    def test_metric_refusals(self):
        self.assert_refusal("METRIC_DATATYPE_UNKNOWN", payload_of, [{"name": "m", "datatype": "Nope",
                                                                    "value": 1}])
        self.assert_refusal("METRIC_DATATYPE_UNSUPPORTED", payload_of,
                            [{"name": "m", "datatype": "Template", "value": {}}])
        self.assert_refusal("METRIC_DATATYPE_MISSING", payload_of, [{"name": "m", "value": 1}])
        self.assert_refusal("METRIC_IDENTITY", payload_of, [{"datatype": "UInt16", "value": 1}])
        self.assert_refusal("METRIC_ONEOF_MULTIPLE", decode_metric,
                            bytes.fromhex("0a016d200648075009"))
        self.assert_refusal("METRIC_VALUE_RANGE", payload_of,
                            [{"name": "m", "datatype": "UInt8", "value": 256}])
        self.assert_refusal("METRIC_VALUE_RANGE", payload_of,
                            [{"name": "m", "datatype": "Int8", "value": 128}])
        self.assert_refusal("METRIC_VALUE_TYPE", payload_of,
                            [{"name": "m", "datatype": "UInt16", "value": "7"}])
        self.assert_refusal("METRIC_ISNULL_TYPE", payload_of,
                            [{"name": "m", "datatype": "String", "is_null": "yes", "value": None}])
        self.assert_refusal("METRIC_ISNULL_VALUE_CONFLICT", payload_of,
                            [{"name": "m", "datatype": "String", "is_null": True, "value": "x"}])
        self.assert_refusal("METRIC_KEYS", payload_of, [{"name": "m", "datatype": "UInt16", "value": 1,
                                                          "quality": "valid"}])
        self.assert_refusal("METRIC_NAME_TYPE", payload_of, [{"name": 3, "datatype": "UInt16", "value": 1}])
        self.assert_refusal("PAYLOAD_KEYS", encode_payload, {"metrics": [], "seq": 0, "alias": 1})
        self.assert_refusal("PAYLOAD_FIELD_RANGE", encode_payload, {"metrics": [], "seq": 2**64})
        self.assert_refusal("PAYLOAD_TYPE", encode_payload, [])
        self.assert_refusal("INPUT_TYPE", decode_payload, "2200")
        self.assert_refusal("DATASET_SHAPE", payload_of, [{"name": "d", "datatype": "DataSet",
                                                            "value": {"columns": ["a"], "types": (),
                                                                      "rows": [{"a": 1}]}}])
        self.assert_refusal("DATASET_ROW_KEYS", payload_of, [{"name": "d", "datatype": "DataSet",
                                                              "value": {"columns": ["a"],
                                                                        "types": ("UInt16",),
                                                                        "rows": [{"nope": 1}]}}])
        self.assert_refusal("PROPERTY_VALUE_KEYS", payload_of, [{"name": "p", "datatype": "PropertyValue",
                                                                 "value": {"key": "k", "extra": 1}}])
        self.assertEqual(DATATYPE_CODES["Unknown"], 0)
        self.assertEqual(decode_payload(payload_of([{"name": "m", "datatype": "Boolean",
                                                    "value": False}]))["metrics"][0]["value"], False)

    def test_undeclared_metric_field_is_counted_and_never_silently_dropped(self):
        # Hand-written, not encoded: 0a 01 6d name="m"; 20 06 datatype UInt16; 48 07 int_value=7; then
        # 0xa0 0x01 = the varint tag for (20 << 3) | 0, a field number the Metric table does not
        # declare, carrying 05. Framed as Payload.metrics (field 4, wire 2 -> 0x22) with length 0x0a,
        # then Payload.seq (field 6, wire 0 -> 0x30) = 0. Ten octets of metric, twelve of payload.
        literal = b"\x22\x0a\x0a\x01m\x20\x06\x48\x07\xa0\x01\x05\x30\x00"
        parsed = decode_payload(literal)
        self.assertEqual(parsed["metrics"][0],
                         {"name": "m", "datatype": "UInt16", "value": 7, "unknown_fields": 1})
        # The undeclared octet was seen by the Metric, not by the Payload, and the count says so.
        self.assertEqual(parsed["unknown_fields"], 0)
        self.assertEqual(parsed["seq"], 0)
        # A field the Payload itself does not declare is counted at that level and leaves the
        # declared value intact: 0x48 = (9 << 3) | 0, varint 1.
        wider = decode_payload(literal + b"\x48\x01")
        self.assertEqual(wider["unknown_fields"], 1)
        self.assertEqual(wider["metrics"][0]["value"], 7)
        # The count is not a licence to lose data quietly on the way back out: the decoded metric dict
        # carries an "unknown_fields" key that the encoder does not accept as a metric key, so a
        # caller who wants those bytes re-emitted has to go through the wire codec's reencode path.
        self.assert_refusal("METRIC_KEYS", encode_payload, {"metrics": [parsed["metrics"][0]], "seq": 0})

    def test_session_birth_data_death_law(self):
        session = SparkplugSession()
        birth = payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=0)
        self.assertEqual(session.note_publish(encode_topic(GROUP, "NBIRTH", NODE), birth),
                         {"state": "NBIRTH_ACCEPTED", "seq": 0, "bd_seq": 7, "aliases": 0})
        device_birth = payload_of([{"name": DEVICE_SPEED, "alias": 1, "datatype": "UInt16",
                                     "value": 100}], seq=1)
        self.assertEqual(session.note_publish(encode_topic(GROUP, "DBIRTH", NODE, DEVICE), device_birth),
                         {"state": "DBIRTH_ACCEPTED", "seq": 1, "aliases": 1})
        data = payload_of([{"alias": 1, "datatype": "UInt16", "value": 101}], seq=2)
        topic = encode_topic(GROUP, "DDATA", NODE, DEVICE)
        self.assertEqual(session.note_publish(topic, data),
                         {"state": "SEQ_ACCEPTED", "seq": 2, "scope": "device"})
        # The alias resolves back to the Edition 6 selector the birth declared.
        self.assertEqual(session.resolve(topic, {"alias": 1}), DEVICE_SPEED)
        death = payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=3)
        self.assertEqual(session.note_publish(encode_topic(GROUP, "DDEATH", NODE, DEVICE), death),
                         {"state": "DDEATH_ACCEPTED", "seq": 3, "bd_seq": 7})
        node_death = payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=4)
        self.assertEqual(session.note_publish(encode_topic(GROUP, "NDEATH", NODE), node_death),
                         {"state": "NDEATH_ACCEPTED", "seq": 4, "bd_seq": 7})
        self.assertFalse(session.born)
        self.assertEqual(len(session.accepted), 5)

    def test_session_refusals(self):
        fresh = SparkplugSession()
        data = payload_of([{"alias": 1, "datatype": "UInt16", "value": 1}], seq=0)
        self.assert_refusal("BIRTH_REQUIRED", fresh.note_publish,
                            encode_topic(GROUP, "DDATA", NODE, DEVICE), data)
        self.assert_refusal("SEQ_MISSING", fresh.note_publish, encode_topic(GROUP, "NBIRTH", NODE),
                            encode_payload({"metrics": []}))
        self.assert_refusal("NBIRTH_SEQ", fresh.note_publish, encode_topic(GROUP, "NBIRTH", NODE),
                            payload_of([], seq=4))
        session = SparkplugSession()
        session.note_publish(encode_topic(GROUP, "NBIRTH", NODE),
                             payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=0))
        self.assert_refusal("SESSION_ALREADY_BORN", session.note_publish,
                            encode_topic(GROUP, "NBIRTH", NODE), payload_of([], seq=0))
        self.assert_refusal("BIRTH_REQUIRED", session.note_publish,
                            encode_topic(GROUP, "DDATA", NODE, DEVICE), data)
        birth = payload_of([{"name": DEVICE_SPEED, "alias": 1, "datatype": "UInt16", "value": 100}], seq=1)
        session.note_publish(encode_topic(GROUP, "DBIRTH", NODE, DEVICE), birth)
        self.assert_refusal("DBIRTH_REPLAY", session.note_publish,
                            encode_topic(GROUP, "DBIRTH", NODE, DEVICE), birth)
        # A data message naming an alias no birth declared refuses rather than guessing a name.
        self.assert_refusal("ALIAS_UNKNOWN", session.resolve, encode_topic(GROUP, "DDATA", NODE, DEVICE),
                            {"alias": 9})
        # A seq gap refuses; it never silently resyncs.
        self.assert_refusal("SEQ_GAP", session.note_publish, encode_topic(GROUP, "DDATA", NODE, DEVICE),
                            payload_of([{"alias": 1, "datatype": "UInt16", "value": 102}], seq=9))
        self.assert_refusal("SEQ_RANGE", session.note_publish, encode_topic(GROUP, "DDATA", NODE, DEVICE),
                            payload_of([{"alias": 1, "datatype": "UInt16", "value": 102}], seq=256))
        # Alias reuse across two devices under the same node refuses.
        other = payload_of([{"name": "other/metric", "alias": 1, "datatype": "UInt16", "value": 5}], seq=2)
        self.assert_refusal("ALIAS_REUSED", session.note_publish,
                            encode_topic(GROUP, "DBIRTH", NODE, "valve1"), other)
        # A death certificate must repeat the announced birth datum.
        self.assert_refusal("DEATH_BDSEQ_MISSING", session.note_publish,
                            encode_topic(GROUP, "NDEATH", NODE), payload_of([], seq=2))
        self.assert_refusal("DEATH_BDSEQ_MISMATCH", session.note_publish,
                            encode_topic(GROUP, "NDEATH", NODE),
                            payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 8}], seq=2))
        silent = SparkplugSession()
        silent.note_publish(encode_topic(GROUP, "NBIRTH", NODE), payload_of([], seq=0))
        self.assert_refusal("BDSEQ_NOT_ANNOUNCED", silent.note_publish,
                            encode_topic(GROUP, "NDEATH", NODE),
                            payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 0}],
                                       seq=1))
        # Two contradicting birth datums in one birth refuse on a session of their own: the open-birth
        # rule is graded first, so a second NBIRTH on a live session is SESSION_ALREADY_BORN.
        dup = SparkplugSession()
        self.assert_refusal("BDSEQ_DUPLICATE", dup.note_publish, encode_topic(GROUP, "NBIRTH", NODE),
                            payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 1},
                                        {"name": BDSEQ_METRIC, "datatype": "Int64", "value": 2}], seq=0))
        self.assert_refusal("ALIAS_NAMELESS", session.note_publish,
                            encode_topic(GROUP, "DBIRTH", NODE, "valve2"),
                            payload_of([{"alias": 4, "datatype": "UInt16", "value": 1}], seq=2))
        self.assert_refusal("DBIRTH_VALUE_MISSING", session.note_publish,
                            encode_topic(GROUP, "DBIRTH", NODE, "valve3"),
                            payload_of([{"name": "bare", "alias": 11}], seq=2))

    def test_seq_wraps_at_256_and_a_stale_seq_refuses(self):
        session = SparkplugSession()
        session.note_publish(encode_topic(GROUP, "NBIRTH", NODE),
                             payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 0}], seq=0))
        topic = encode_topic(GROUP, "NDATA", NODE)
        for seq in range(1, SEQ_WRAP_VALUE):
            session.note_publish(topic, payload_of([{"name": "m", "datatype": "UInt16", "value": 1}],
                                                    seq=seq))
        self.assertEqual(session.last_seq, SEQ_WRAP_VALUE - 1)
        self.assertEqual(session.next_seq, 0)
        session.note_publish(topic, payload_of([{"name": "m", "datatype": "UInt16", "value": 1}], seq=0))
        # Repeating an accepted sequence is a gap, not a resync.
        self.assert_refusal("SEQ_GAP", session.note_publish, topic,
                            payload_of([{"name": "m", "datatype": "UInt16", "value": 1}], seq=0))

    def test_edition6_tuples_resolve_in_the_register_and_survive_the_exchange(self):
        """The payload carries the row the pinned register declares for the tuple, not a caller's row.

        Wave D replaced ``ledger_row``: this codec used to look a ledger row up by a hand-copied id and
        then encode whatever mapping its caller handed it. Both tuples below are read out of
        ``contract/edition6/mappings.json`` through ``catalogue_rows()`` and compared with the row the
        module resolved, so the claim is anchored to the corpus rather than to a table in this file.
        """
        rows = catalogue_rows()
        document_rows = {r["target"]: r for r in load_ledger()["rows"] if r["kind"] == "catalogue"}
        for tuple_ in REGISTERED_TUPLES:
            with self.subTest(tuple=tuple_):
                target, edition, selector = tuple_
                self.assertIn(tuple_, rows, "the pinned Edition 6 register no longer declares this tuple, "
                                           "so the exchange below must refuse rather than be asserted")
                row = register_mapping_row(*tuple_)
                self.assertEqual(row, rows[tuple_])
                self.assertEqual((row["target"], row["edition"], row["selector"]), tuple_)
                # The ledger's own catalogue row for the same target states the same tuple and datatype.
                catalog = document_rows[target]
                self.assertEqual((catalog["edition"], catalog["selector"], catalog["datatype"]),
                                 (edition, selector, row["datatype"]))
                self.assertIsNone(catalog["implementation"])
                topic = encode_topic(GROUP, "DDATA", NODE, DEVICE)
                value = 123 if row["datatype"] == "uint32" else 45
                result = edition6_sparkplug_exchange(topic, *tuple_, value, alias=1, seq=0)
                # value -> protobuf bytes -> parsed value -> metric name, with the unit on the record.
                self.assertTrue(result["round_trip"], str(result))
                self.assertEqual(result["reparsed_value"], value)
                self.assertEqual(result["metric_name"], selector)
                self.assertEqual(result["metric_alias"], 1)
                self.assertEqual(result["register_key"], [target, edition, selector])
                self.assertEqual(result["mapping_source"], "contract/edition6/mappings.json")
                self.assertEqual(result["selector"], row["selector"])
                self.assertEqual(result["member"], row["member"])
                self.assertEqual(result["datatype"], row["datatype"])
                self.assertEqual(result["meaning"], row["meaning"])
                self.assertEqual(result["unit"], row["unit"])
                self.assertFalse(result["unit_on_wire"])
                self.assertEqual(result["declared_loss"], list(row["loss"]))
                self.assertEqual(result["topic_parts"]["message_type"], "DDATA")
                self.assertEqual(result["conversion_law"]["identity_factor"], "1")
                self.assertEqual(result["conversion_law"]["row_unit_to_km_per_h"], "CONVERSION_UNSUPPORTED")
                self.assertEqual(result["conversion_law"]["km_per_h_to_m_per_s"],
                                 "0.2777777777777777777777777778")
                self.assertEqual(result["scope"],
                                 "SPARKPLUG_B_PAYLOAD_AND_TOPIC_CODEC_INPROCESS_NO_MQTT_TRANSPORT")
                self.assertEqual(result["target_validated"], "NO_EXTERNAL_PARTY")
                self.assertEqual(result["acceptance"], "NOT RUN")
                self.assertEqual(result["transport"], "NOT RUN")
                # The register's own answer for this tuple, derived rather than remembered: see
                # register_admission. Both directions are exercised because both states are real.
                best, admits = register_admission(tuple_)
                self.assertIsNotNone(best, f"no ledger row carries {tuple_}")
                if admits:
                    self.assertEqual(require_admitted(target, edition, selector, "out")["id"],
                                     best["id"])
                else:
                    with self.assertRaises(InteropRefusal) as caught:
                        require_admitted(target, edition, selector, "out")
                    self.assertEqual(caught.exception.reason, "INTEROP_UNSUPPORTED")

    def test_unregistered_tuple_refuses_before_a_payload_is_built(self):
        """A tuple the register does not declare is refused by name, and the refusal is not vacuous.

        ``("Sparkplug", "3.0.0", "vehicle/other")`` is the same target and edition with an unregistered
        selector, and ``("Sparkplug B", ...)`` is the payload family's other spelling -- the register
        calls the target ``Sparkplug``, so guessing the name is exactly the mistake this guards. The
        positive control at the end runs the same call with the registered tuple.
        """
        rows = catalogue_rows()
        for tuple_ in UNREGISTERED_TUPLES:
            with self.subTest(tuple=tuple_):
                self.assertNotIn(tuple_, rows, f"{tuple_} is registered now, so the refusal asserted here "
                                               f"would be a stale expectation rather than a control")
                topic = encode_topic(GROUP, "DDATA", NODE, DEVICE)
                error = self.assert_refusal_names("MAPPING_ROW_ABSENT", [repr(part) for part in tuple_],
                                                  edition6_sparkplug_exchange, topic, *tuple_, 45)
                self.assertIn("no mapping row", error.detail)
        self.assertTrue(edition6_sparkplug_exchange(encode_topic(GROUP, "DDATA", NODE, DEVICE),
                                                    *REGISTERED_TUPLES[0], 45)["round_trip"])

    def test_a_handed_row_is_refused_because_the_register_is_the_only_authority(self):
        """The pre-wave-D call shape passed a mapping where the tuple belongs: that is a refusal, not a
        compatibility route, or a caller could keep supplying its own authority."""
        handed = {"target": "Sparkplug", "edition": "3.0.0", "selector": "vehicle/speed",
                  "datatype": "uint16", "unit": "1"}
        error = self.assert_refusal_names("MAPPING_TUPLE_TYPE", ["target", "dict"],
                                          register_mapping_row, handed, "3.0.0", "vehicle/speed")
        self.assertEqual(error.expectation, "a non-empty str")
        self.assertIn("never from a pre-supplied row", error.detail)

    def test_the_register_read_is_live_rather_than_a_table_of_its_own(self):
        """Cut the register out and the codec loses the tuple: proof the row is not copied into the module.

        The second limb is a corpus that cannot be read: a module that fell back to a remembered row
        would keep emitting payloads, and the honest answer is a refusal naming the missing authority.
        """
        with mock.patch.object(edition6_interop_ledger, "catalogue_rows",
                               lambda: {("Other", "1", "1"): {"target": "Other"}}):
            self.assert_refusal_names("MAPPING_ROW_ABSENT", ["'Sparkplug'"], edition6_sparkplug_exchange,
                                      encode_topic(GROUP, "DDATA", NODE, DEVICE), *REGISTERED_TUPLES[0],
                                      45)

        def refuse_corpus():
            raise edition6_interop_ledger.InteropRefusal("CORPUS_UNREADABLE", "pinned bytes are gone",
                                                         "the digest-pinned Edition 6 corpus")
        with mock.patch.object(edition6_interop_ledger, "catalogue_rows", refuse_corpus):
            error = self.assert_refusal_names("MAPPING_REGISTER_UNREADABLE", ["pinned bytes are gone"],
                                              register_mapping_row, *REGISTERED_TUPLES[0])
            self.assertEqual(error.expectation, "the digest-pinned contract/edition6/mappings.json corpus")
        with mock.patch.object(sparkplug_module, "LEDGER_DATATYPES", {}):
            self.assert_refusal("LEDGER_DATATYPE_UNMAPPED", edition6_sparkplug_exchange,
                                encode_topic(GROUP, "DDATA", NODE, DEVICE), *REGISTERED_TUPLES[0], 45)
        self.assertEqual(register_mapping_row(*REGISTERED_TUPLES[0])["datatype"], "uint16")

    def test_edition6_payload_bytes_refuse_at_every_field_boundary(self):
        """Wave C's lesson for this family, applied to the payload the Edition 6 exchange writes.

        ``22 15 0a 0d .. 30 00`` is field 4 (a length-delimited metric) declaring 21 octets, then field 6
        (``seq``) as a varint. Cutting after the tag, inside the length header, inside the nested metric
        name and after the whole message are four different statements, and only the last two are legal
        reads of what the encoder wrote: a half-read metric must refuse, never come back as a short one.
        """
        result = edition6_sparkplug_exchange(encode_topic(GROUP, "DDATA", NODE, DEVICE),
                                             *REGISTERED_TUPLES[0], 45, alias=1, seq=0)
        raw = bytes.fromhex(result["wire_hex"])
        self.assertEqual(raw[:2], b"\x22\x15")
        self.assertEqual(decode_payload(raw)["metrics"][0]["value"], 45)
        # One octet is a tag whose continuation bit is still set: truncated, not a one-byte message.
        self.assert_refusal("VARINT_TRUNCATED", decode_payload, raw[:1])
        # The metric declares 21 octets and only 3 remain: the declared length outruns the buffer.
        self.assert_refusal("LENGTH_EXCEEDS_BUFFER", decode_payload, raw[:5])
        # The nested metric's own name field cut mid-length-header, seen from the payload boundary.
        self.assert_refusal("LENGTH_EXCEEDS_BUFFER", decode_metric, raw[2:8])
        # A seq that arrives without its varint is a truncated field, not a payload with no seq.
        self.assert_refusal("VARINT_TRUNCATED", decode_payload, raw[:-1])
        self.assertEqual(decode_payload(raw)["seq"], 0)
        self.assertEqual(result["wire_len"], len(raw))

    def test_sparkplug_metric_carries_the_row_tuple(self):
        row = register_mapping_row(*REGISTERED_TUPLES[0])
        metric = sparkplug_metric_for(row, 45, alias=2, timestamp=1)
        self.assertEqual(metric["name"], row["selector"])
        self.assertEqual(metric["datatype"], "UInt16")
        self.assertEqual(metric["alias"], 2)
        raw = encode_metric(metric)
        self.assertEqual(raw, b"\x0a\x0d" + DEVICE_SPEED.encode("utf-8")
                         + b"\x10\x02\x18\x01\x20\x06\x48\x2d")
        self.assertEqual(decode_metric(raw)["value"], 45)
        self.assert_refusal("LEDGER_DATATYPE_UNMAPPED", sparkplug_metric_for, {"selector": "s",
                                                                             "datatype": "int128",
                                                                             "unit": "1"}, 1)
        self.assert_refusal("LEDGER_ROW_FIELDS", sparkplug_metric_for, {"selector": "s"}, 1)
        self.assert_refusal("MAPPING_ROW_ABSENT", register_mapping_row, "E6I-00-NOPE", "3.0.0",
                            "vehicle/speed")

    def test_metric_field_range_guard_refuses_a_negative_alias(self):
        # alias is field 2 on the wire and uint64 in the table, so a negative Python int has no
        # two's-complement reading the decoder could agree on: it refuses at the metric boundary.
        error = self.assert_refusal_names("METRIC_FIELD_RANGE", ["alias", "-1"], payload_of,
                                         [{"name": "m", "alias": -1, "datatype": "UInt16", "value": 1}])
        self.assertEqual(error.expectation, "an int in 0..2**64-1")

    def test_metric_field_range_guard_refuses_a_timestamp_past_sixty_four_bits(self):
        # The same guard, the other operand: a millisecond clock cannot reach 2**64, but the law is
        # pinned by the value the detail quotes.
        self.assert_refusal_names("METRIC_FIELD_RANGE", ["timestamp", str(2 ** 64)], payload_of,
                                 [{"name": "m", "timestamp": 2 ** 64, "datatype": "UInt16", "value": 1}])

    def test_metric_type_guard_refuses_a_metric_that_is_not_a_mapping(self):
        # The payload encoder hands each list entry to the metric body, so an int in the metric list is
        # a shape error the grammar names rather than a TypeError leaking out of ``set()``.
        self.assert_refusal_names("METRIC_TYPE", ["metric is int"], payload_of, [42])

    def test_decode_metric_guard_refuses_neither_bytes_nor_a_decode_result(self):
        # decode_metric takes wire bytes or a nested decode result and nothing else; a str is the
        # mistake a caller makes after a hex dump, and it must not reach the field loop.
        self.assert_refusal_names("METRIC_TYPE", ["decode_metric got str"], decode_metric, "2200")

    def test_nested_metric_decode_guard_refuses_an_undecoded_nested_value(self):
        # A nested DataSet/PropertyValue arrives as a DecodedMessage from the wire codec. A plain dict
        # would be read for its keys and silently yield an empty data set.
        self.assert_refusal_names("METRIC_TYPE", ["nested value is dict"], nested_metric_decode,
                                  "DataSet", {"columns": []})

    def test_metric_oneof_guard_refuses_a_carrier_the_declared_datatype_does_not_own(self):
        # Hand-written, not encoded: 0a 01 6d name="m"; 20 0c datatype=12 String; 48 07 int_value=7.
        # String owns string_value, which is field 14 -> tag (14 << 3) | 2 = 0x72, so an int_value
        # carrier contradicts the declared datatype instead of being guessed at.
        error = self.assert_refusal_names("METRIC_ONEOF_DATATYPE", ["'String'", "'int_value'"],
                                         decode_metric, b"\x0a\x01m\x20\x0c\x48\x07")
        self.assertEqual(error.expectation, "the carrier the datatype declares")
        # The same metric spelled in the carrier its datatype does own decodes, which is what pins the
        # refusal to the datatype/slot pair and not to the value.
        self.assertEqual(decode_metric(b"\x0a\x01m\x20\x0c\x72\x01x")["value"], "x")

    def test_property_datatype_guard_refuses_a_datatype_with_no_carrier(self):
        # Template is a wire code this grammar names but a carrier it does not offer, so a property may
        # not claim it.
        self.assert_refusal_names("PROPERTY_DATATYPE_UNSUPPORTED", ["'Template'"], payload_of,
                                 [{"name": "p", "datatype": "PropertyValue",
                                   "value": {"key": "k", "datatype": "Template", "value": 1}}])

    def test_property_datatype_guard_refuses_a_nested_carrier(self):
        # DataSet has a slot, but not a scalar one: PropertyValue's own table stops at the six scalar
        # carriers plus string, so the detail names the slot the datatype would have used.
        self.assert_refusal_names("PROPERTY_DATATYPE_UNSUPPORTED", ["'DataSet'", "dataset_value"],
                                  payload_of, [{"name": "p", "datatype": "PropertyValue",
                                                "value": {"key": "k", "datatype": "DataSet",
                                                          "value": {}}}])

    def test_dataset_keys_guard_refuses_an_incomplete_record(self):
        # columns and types without rows is a header, not a data set: the detail reports the keys that
        # are present so the missing one is legible.
        self.assert_refusal_names("DATASET_KEYS", ["['columns', 'types']"], payload_of,
                                 [{"name": "d", "datatype": "DataSet",
                                   "value": {"columns": ["a"], "types": ["UInt8"]}}])

    def test_dataset_keys_guard_refuses_a_value_that_is_not_a_mapping(self):
        # The columnar spelling (three parallel lists) is the other shape a caller reaches for; it is
        # refused on the type limb of the same guard, naming the type instead of the keys.
        self.assert_refusal_names("DATASET_KEYS", ["data set keys list"], payload_of,
                                 [{"name": "d", "datatype": "DataSet",
                                   "value": [["a"], ["UInt8"], []]}])

    def test_dataset_row_guard_refuses_a_column_with_no_dataset_value_carrier(self):
        # DataSetValue declares scalar slots only, so a column whose datatype is itself a nested carrier
        # cannot be written into a row; the guard is what stops a row smuggling in a nested data set.
        self.assert_refusal_names("DATASET_ROW_UNSUPPORTED", ["'c'", "'DataSet'"], payload_of,
                                 [{"name": "d", "datatype": "DataSet",
                                   "value": {"columns": ["c"], "types": ["DataSet"],
                                             "rows": [{"c": {}}]}}])

    def test_payload_metrics_guard_refuses_a_non_sequence(self):
        # A bare string is iterable, so the length limb of the guard would otherwise measure it as
        # three metrics of one character each: the type is checked, not inferred.
        error = self.assert_refusal_names("PAYLOAD_METRICS", ["metrics is str"], encode_payload,
                                         {"metrics": "abc", "seq": 0})
        self.assertEqual(error.expectation, f"a sequence of at most {MAX_METRICS} metrics")

    def test_payload_metrics_guard_refuses_more_metrics_than_the_bound_admits(self):
        crowded = [{"name": str(index)} for index in range(MAX_METRICS + 1)]
        # The bound is refused before any metric is validated, so the count in the detail is the input's
        # own length rather than a partial encode.
        self.assert_refusal_names("PAYLOAD_METRICS", [f"list with {MAX_METRICS + 1} entries"],
                                  encode_payload, {"metrics": crowded, "seq": 0})

    def test_bdseq_guard_refuses_a_birth_datum_wider_than_one_octet(self):
        # bdSeq travels in the payload's own metric list; UInt16 lets 300 through the metric law, so the
        # session rule that bdSeq is one octet is what stops it.
        session = SparkplugSession()
        error = self.assert_refusal_names("BDSEQ_RANGE", ["bdSeq value 300"], session.note_publish,
                                         encode_topic(GROUP, "NBIRTH", NODE),
                                         payload_of([{"name": BDSEQ_METRIC, "datatype": "UInt16",
                                                     "value": 300}]))
        self.assertEqual(error.expectation, "an 8-bit birth datum 0..255")
        # The refusal is a refusal: an NBIRTH that never landed leaves no session behind.
        self.assertFalse(session.born)
        self.assertEqual(session.accepted, [])

    def test_bdseq_guard_refuses_a_non_integer_birth_datum(self):
        # A String bdSeq is the same law on its type limb, and the detail quotes the value verbatim.
        session = SparkplugSession()
        self.assert_refusal_names("BDSEQ_RANGE", ["bdSeq value '7'"], session.note_publish,
                                 encode_topic(GROUP, "NBIRTH", NODE),
                                 payload_of([{"name": BDSEQ_METRIC, "datatype": "String",
                                             "value": "7"}]))

    def test_device_death_guard_refuses_more_than_the_birth_datum(self):
        session = SparkplugSession()
        session.note_publish(encode_topic(GROUP, "NBIRTH", NODE),
                            payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=0))
        session.note_publish(encode_topic(GROUP, "DBIRTH", NODE, DEVICE),
                            payload_of([{"name": DEVICE_SPEED, "alias": 1, "datatype": "UInt16",
                                        "value": 100}], seq=1))
        # The bdSeq law is graded ahead of the count, so the reaching input is a correct death datum plus
        # one extra metric: the death says goodbye, and at most the datum that identifies the birth.
        self.assert_refusal_names("DDEATH_METRICS", ["carrying 2 metrics"], session.note_publish,
                                 encode_topic(GROUP, "DDEATH", NODE, DEVICE),
                                 payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7},
                                             {"name": "part/e", "datatype": "UInt16", "value": 1}],
                                            seq=2))
        # A refused publish leaves the session untouched: the device birth is still open, its alias still
        # resolves, and no seq slot was consumed.
        self.assertIn((GROUP, NODE, DEVICE), session.devices)
        self.assertEqual(session.resolve(encode_topic(GROUP, "DDATA", NODE, DEVICE), {"alias": 1}),
                        DEVICE_SPEED)
        self.assertEqual(session.last_seq, 1)
        self.assertEqual(session.next_seq, 2)

    # ---------------------------------------------------- wave C: one token per carrier-table law

    def test_carrier_drift_split_keeps_the_oneof_token_on_the_live_decode_law(self):
        # The control wave B pinned and the reason the split had to be an addition: :361 is the one site an
        # input can reach, so METRIC_ONEOF_DATATYPE stays there and says "this metric contradicts itself".
        # Hand-written bytes, not encoded: 0a 01 6d name="m"; 20 0c datatype=12 String; 48 07 int_value=7.
        error = self.assert_refusal_names("METRIC_ONEOF_DATATYPE", ["'String'", "'int_value'",
                                                                   "cannot own the observed slot"],
                                         decode_metric, b"\x0a\x01m\x20\x0c\x48\x07")
        self.assertEqual(error.expectation, "the carrier the datatype declares")
        # A well-formed metric touches neither law.
        decoded = decode_metric(encode_metric({"name": "f", "datatype": "Float", "value": 1.0}))
        self.assertEqual((decoded["datatype"], decoded["value"]), ("Float", 1.0))

    def test_carrier_table_drift_guard_refuses_a_slot_the_metric_table_does_not_declare(self):
        # The encode-side :322 read ``datatype in SLOT_DATATYPES[slot]``, but SLOT_DATATYPES is the inverse
        # grouping of DATATYPE_SLOTS built at import, so no edit of the tables can make that false: it is a
        # tautology, not a law. The drift that matters is between the two tables a person edits apart --
        # DATATYPE_SLOTS and the Metric field table -- so the guard now reads against the schema and fires.
        mislaid = dict(DATATYPE_SLOTS, Float=("float_value", "double", None, None))
        with mock.patch.object(sparkplug_module, "DATATYPE_SLOTS", mislaid):
            error = self.assert_refusal_names("CARRIER_TABLE_DRIFT", ["'Float'", "'float_value'", "double"],
                                            encode_metric, {"name": "f", "datatype": "Float",
                                                            "value": 1.0})
            self.assertIn("float", error.detail)
        absent = dict(DATATYPE_SLOTS, String=("decimal_value", "string", None, None))
        with mock.patch.object(sparkplug_module, "DATATYPE_SLOTS", absent):
            self.assert_refusal_names("CARRIER_TABLE_DRIFT", ["'String'", "'decimal_value'"],
                                     encode_metric, {"name": "s", "datatype": "String", "value": "x"})
        # The unmutated tables are the control for both limbs: every datatype names a slot that the Metric
        # field table declares with the kind the table promises.
        declared = {item.name: item.kind for item in METRIC_SCHEMA.fields}
        self.assertTrue(all(slot in declared and declared[slot] == kind
                            for slot, kind in ((v[0], v[1]) for v in DATATYPE_SLOTS.values())))

    def test_carrier_table_drift_guard_refuses_a_row_mapping_that_names_another_slot(self):
        # :685 compared LEDGER_DATATYPES against DATATYPE_SLOTS under the same token the decode
        # contradiction uses, so a test that pinned the token did not say which law fired. Same condition,
        # its own name now: "uint64 travels in long_value" against a mapping that says int_value.
        row = {"selector": "s", "datatype": "uint64", "unit": "1"}
        wrong = dict(LEDGER_DATATYPES, uint64=("UInt64", "int_value"))
        with mock.patch.object(sparkplug_module, "LEDGER_DATATYPES", wrong):
            error = self.assert_refusal_names("CARRIER_TABLE_DRIFT", ["'UInt64'", "'int_value'"],
                                            sparkplug_metric_for, row, 7)
            self.assertIn("long_value", error.detail)
        # The untyped half of the same site: ``DATATYPE_SLOTS[datatype]`` indexed a name the carrier table
        # does not have, so a mapping that typo'd a datatype escaped KeyError instead of refusing.
        absent = dict(LEDGER_DATATYPES, uint8=("Byte", "int_value"))
        with mock.patch.object(sparkplug_module, "LEDGER_DATATYPES", absent):
            self.assert_refusal_names("CARRIER_TABLE_DRIFT", ["'Byte'"], sparkplug_metric_for,
                                     dict(row, datatype="uint8"), 7)
        self.assertEqual(sparkplug_metric_for(row, 7)["datatype"], "UInt64")

    def test_dataset_column_refuses_a_datatype_this_grammar_does_not_name(self):
        # Verifying the order wave B recorded for :277 turned up the escape in front of it: a DataSet
        # column type is looked up in DATATYPE_CODES before any guard, so an unknown name left the module as
        # ``KeyError: 'Bogus'``. It now refuses on the token that law already has.
        def column(datatype):
            return payload_of([{"name": "d", "datatype": "DataSet",
                               "value": {"columns": ["c"], "types": [datatype], "rows": [{"c": 1}]}}])

        error = self.assert_refusal_names("METRIC_DATATYPE_UNKNOWN", ["'Bogus'"], column, "Bogus")
        self.assertIn("one of", error.expectation)
        # The reachable set of DATASET_ROW_UNSUPPORTED is unchanged: the names the grammar knows and this
        # profile gives no row carrier to, refused by metric_value_encode for the rest.
        for name in ("Unknown", "Template"):
            with self.subTest(datatype=name):
                self.assert_refusal_names("METRIC_DATATYPE_UNSUPPORTED", [f"'{name}'"], column, name)
        for name in ("DataSet", "PropertyValue"):
            with self.subTest(datatype=name):
                error = self.assert_refusal_names("DATASET_ROW_UNSUPPORTED", [f"'{name}'",
                                                                            "no DataSetValue carrier"],
                                                 column, name)
                self.assertIn("Image", error.expectation)
        # Image is admissible in a row and was missing from the expectation text: it travels in bytes_value,
        # which DataSetValue declares, exactly as ByteArray does.
        encoded = payload_of([{"name": "d", "datatype": "DataSet",
                              "value": {"columns": ["c"], "types": ["Image"],
                                        "rows": [{"c": b"\x01\x02"}]}}])
        self.assertEqual(decode_payload(encoded)["metrics"][0]["value"]["rows"][0]["c"], b"\x01\x02")

    def test_device_death_laws_leave_no_violating_death_unrefused(self):
        # Wave B recorded that _note_device_death grades the birth datum (:598-608) ahead of the metric
        # count (:553). Confirmed as a reporting preference, not a hidden law: whichever limb a death
        # violates, a token comes back and no state moves, so the count law is never skipped silently --
        # it is simply not the first thing said.
        session = SparkplugSession()
        session.note_publish(encode_topic(GROUP, "NBIRTH", NODE),
                            payload_of([{"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}], seq=0))
        session.note_publish(encode_topic(GROUP, "DBIRTH", NODE, DEVICE),
                            payload_of([{"name": DEVICE_SPEED, "alias": 1, "datatype": "UInt16",
                                        "value": 100}], seq=1))
        datum = {"name": BDSEQ_METRIC, "datatype": "Int64", "value": 7}
        extra = {"name": "spare", "datatype": "UInt16", "value": 3}
        topic = encode_topic(GROUP, "DDEATH", NODE, DEVICE)
        cases = (([datum, extra], "DDEATH_METRICS", "carrying 2 metrics"),
                 ([dict(datum, value=8), extra], "DEATH_BDSEQ_MISMATCH", "against the announced 7"),
                 ([extra], "DEATH_BDSEQ_MISSING", "0 bdSeq metrics"))
        for metrics, token, operand in cases:
            with self.subTest(token=token):
                self.assert_refusal_names(token, [operand], session.note_publish, topic,
                                         payload_of(metrics, seq=2))
        self.assertIn((GROUP, NODE, DEVICE), session.devices)
        self.assertEqual((session.last_seq, session.next_seq), (1, 2))
        # A death whose datum is right and whose metric count is not the second one accepted: the order is
        # not what keeps the session clean, since both limbs run before anything is written.
        accepted = session.note_publish(topic, payload_of([datum], seq=2))
        self.assertEqual(accepted["state"], "DDEATH_ACCEPTED")
        self.assertNotIn((GROUP, NODE, DEVICE), session.devices)


if __name__ == "__main__":
    unittest.main()
