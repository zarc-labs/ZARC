# SPDX-License-Identifier: Apache-2.0
"""Executed expectations for the Edition 6 DBC text parser, bit codec and tuple binding.

Every byte vector below is computed by hand from the DBC bit-numbering law stated in the module
docstring, not from the codec, so the codec is pinned rather than self-consistent. The Edition 6 tuple
(selector, member, datatype, unit, meaning) is read from the committed ledger row at test time; only the
DBC document text is authored here. Nothing in this file touches a bus, a CAN stack, a DBC tool or any
external verifier: the round trip is in-process against ZARC's own reader, which is the whole scope.
"""
from __future__ import annotations

import inspect
import unittest
from unittest import mock
from decimal import Decimal

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, check_frame_selector, conversion_factor, load_ledger, require_admitted,
)
from engineering.simulation import oaif6_dbc_codec
from engineering.simulation.oaif6_dbc_codec import (
    REASON_VOCABULARY, SUBSET_REFUSALS, DbcRefusal, admission_probe, bit_layout, container_span,
    dbc_exchange, dbc_inverse, dbc_projection, dbc_signal_for_tuple, dbc_unit_law, decode_signal,
    edition6_row, encode_signal, find_signal, parse_dbc, physical_to_raw, raw_extremes, raw_to_physical,
    render_dbc,
)

#: Canonical Edition 6 subset document, spelled exactly as render_dbc emits it: VERSION, BU_, each BO_
#: with its indented SG_ records, then CM_, VAL_, then the BA_* records in declaration order.
CANONICAL = "\n".join((
    'VERSION "1.01"',
    "BU_: VCU Board",
    "BO_ 291 SampleMessage: 8 VCU",
    '    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" Board',
    "BO_ 100 MotorMessage: 8 Board",
    '    SG_ Speed : 7|16-@1+ (1,0) [0|65535] "1" VCU',
    '    SG_ Torque : 23|12-@1- (1,0) [-2048|2047] "1" VCU',
    '    SG_ Count : 56|8+@0+ (1,0) [0|255] "1" VCU',
    'CM_ BO_ 291 "sample message" ;',
    'CM_ SG_ 291 Sample "the pinned tuple signal" ;',
    'CM_ BU_ Board "second node" ;',
    'CM_ "document note" ;',
    'VAL_ 291 Sample 0 "off" 1 "on" ;',
    'BA_DEF_ "DocumentNote" STRING ;',
    'BA_DEF_ BO_ "GenMsgCycleTime" INT 0 1000 ;',
    'BA_DEF_ BU_ "NodeRole" STRING ;',
    'BA_DEF_ SG_ "Status" ENUM "NA","Active" ;',
    'BA_DEF_DEF_ "GenMsgCycleTime" 0 ;',
    'BA_ "DocumentNote" "edition 6 subset" ;',
    'BA_ "GenMsgCycleTime" BO_ 291 20 ;',
    'BA_ "NodeRole" BU_ Board "sensor" ;',
    'BA_ "Status" SG_ 291 Sample "Active" ;',
)) + "\n"

#: The same document in a messier but legal spelling: blank lines, trailing comments, the leading node
#: name before the BU_ colon, spaces inside the SG_ fields and a comment whose text spans two lines.
DECORATED = "\n".join((
    "// hand-authored Edition 6 subset",
    'VERSION "1.01"',
    "",
    "BU_ VCU: Board   // two nodes",
    "BO_ 291 SampleMessage: 8 VCU",
    '    SG_ Sample : 0 | 16 + @ 0 +  ( 1 , 0 )  [ 0 | 65535 ]  "1"  Board',
    "BO_ 100 MotorMessage: 8 Board",
    '    SG_ Speed : 7|16-@1+ (1,0) [0|65535] "1" VCU',
    '    SG_ Torque : 23|12-@1- (1,0) [-2048|2047] "1" VCU',
    '    SG_ Count : 56|8+@0+ (1,0) [0|255] "1" VCU',
    'CM_ BO_ 291 "sample message" ;',
    'CM_ SG_ 291 Sample "the pinned',
    'tuple signal" ;',
    'CM_ BU_ Board "second node" ;',
    'CM_ "document note" ;',
    'VAL_ 291 Sample 0 "off" 1 "on" ;',
    'BA_DEF_ "DocumentNote" STRING ;',
    'BA_DEF_ BO_ "GenMsgCycleTime" INT 0 1000 ;',
    'BA_DEF_ BU_ "NodeRole" STRING ;',
    'BA_DEF_ SG_ "Status" ENUM "NA","Active" ;',
    'BA_DEF_DEF_ "GenMsgCycleTime" 0 ;',
    'BA_ "DocumentNote" "edition 6 subset" ;',
    'BA_ "GenMsgCycleTime" BO_ 291 20 ;',
    'BA_ "NodeRole" BU_ Board "sensor" ;',
    'BA_ "Status" SG_ 291 Sample "Active" ;',
)) + "\n"

#: A signal record shaped by hand, for the scaling law and the layout refusals.
WIDE_SIGNAL = {"name": "Wide", "start_bit": 0, "length": 16, "byte_order": "-", "signed": True,
               "factor": 1, "offset": 0, "minimum": "-32768", "maximum": "32767", "unit": "1",
               "receivers": []}


def reason_of(call, *args, **kwargs):
    """The refusal token a call emits, or NOT_REFUSED. A non-DbcRefusal escape is an error."""
    try:
        call(*args, **kwargs)
    except DbcRefusal as error:
        assert error.reason in REASON_VOCABULARY, f"undocumented refusal token {error.reason!r}"
        assert isinstance(str(error), str) and error.reason in str(error)
        return error.reason
    return "NOT_REFUSED"


class OAIF6DBCCodecTests(unittest.TestCase):
    def setUp(self):
        self.document = parse_dbc(CANONICAL)
        self.row = edition6_row()

    def ledger_with(self, **overrides):
        """The committed ledger with its DBC row replaced in place by these field overrides."""
        ledger = load_ledger()
        return dict(ledger, rows=[dict(row, **overrides) if row["id"] == self.row["id"] else row
                                  for row in ledger["rows"]])

    def test_intel_little_endian_vector_matches_hand_computed_bytes(self):
        # Intel, 16 bits, start bit 0: value bits 0..15 land on frame bits 0..15, i.e. byte 0 first.
        # 500 = 0x01f4, so byte 0 is 0xf4 and byte 1 is 0x01; bits 16..63 stay zero.
        payload, mask = encode_signal(self.document, 291, "Sample", raw=500)
        self.assertEqual(payload, b"\xf4\x01\x00\x00\x00\x00\x00\x00")
        self.assertEqual(mask, b"\xff\xff\x00\x00\x00\x00\x00\x00")
        self.assertEqual(bit_layout(self.document["messages"][0]["signals"][0]),
                         [15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0])
        self.assertEqual(decode_signal(self.document, 291, "Sample", payload)["raw"], 500)
        self.assertEqual(encode_signal(self.document, 291, "Sample", physical=Decimal(500))[0], payload)

    def test_motorola_big_endian_vector_matches_hand_computed_bytes(self):
        # Motorola, 16 bits, MSB at frame bit 7: the walk is 7..0 then 15..8, so the value's high byte is
        # byte 0 and its low byte is byte 1. 0x1234 therefore means byte 0 = 0x12, byte 1 = 0x34.
        payload, mask = encode_signal(self.document, 100, "Speed", raw=0x1234)
        self.assertEqual(payload, b"\x12\x34\x00\x00\x00\x00\x00\x00")
        self.assertEqual(mask, b"\xff\xff\x00\x00\x00\x00\x00\x00")
        speed = find_signal(self.document, 100, "Speed")[1]
        self.assertEqual(bit_layout(speed), [7, 6, 5, 4, 3, 2, 1, 0, 15, 14, 13, 12, 11, 10, 9, 8])
        self.assertEqual(container_span(speed), (0, 15))
        self.assertEqual(decode_signal(self.document, 100, "Speed", payload)["raw"], 0x1234)

    def test_signed_motorola_vector_matches_hand_computed_bytes(self):
        # Motorola, 12 bits, signed, MSB at frame bit 23: the walk is 23..16 then 31..28, so the low
        # nibble of byte 3 is unused. -1 is 0xfff in 12-bit two's complement: byte 2 = 0xff, byte 3
        # bits 7..4 = 0xf. -2048 is 0x800: only the MSB (frame bit 23) is set, so byte 2 = 0x80.
        payload, mask = encode_signal(self.document, 100, "Torque", raw=-1)
        self.assertEqual(payload, b"\x00\x00\xff\xf0\x00\x00\x00\x00")
        self.assertEqual(mask, b"\x00\x00\xff\xf0\x00\x00\x00\x00")
        self.assertEqual(decode_signal(self.document, 100, "Torque", payload),
                         {"message_id": 100, "signal": "Torque", "signed": True, "byte_order": "-",
                          "raw": -1, "physical": Decimal(-1)})
        low_payload, _ = encode_signal(self.document, 100, "Torque", raw=-2048)
        self.assertEqual(low_payload, b"\x00\x00\x80\x00\x00\x00\x00\x00")
        self.assertEqual(physical_to_raw(self.document["messages"][1]["signals"][1], -2048), -2048)
        self.assertEqual(raw_extremes(self.document["messages"][1]["signals"][1]), (-2048, 2047))

    def test_signed_positive_side_and_byte_order_are_independent(self):
        # +2047 in 12-bit two's complement is 0x7ff: byte 2 = 0x7f, byte 3 bits 7..4 = 0xf.
        payload, _ = encode_signal(self.document, 100, "Torque", raw=2047)
        self.assertEqual(payload, b"\x00\x00\x7f\xf0\x00\x00\x00\x00")
        # An Intel 8-bit signal at start 56 occupies byte 7 only, and 200 = 0xc8.
        count, count_mask = encode_signal(self.document, 100, "Count", raw=200)
        self.assertEqual(count, b"\x00\x00\x00\x00\x00\x00\x00\xc8")
        self.assertEqual(count_mask, b"\x00\x00\x00\x00\x00\x00\x00\xff")

    def test_physical_scaling_round_trips_exactly(self):
        signal = dict(WIDE_SIGNAL, factor=3, offset=-6, length=8, signed=False, byte_order="+",
                      minimum="-6", maximum="753")
        self.assertEqual(raw_to_physical(signal, 0), Decimal(-6))
        self.assertEqual(raw_to_physical(signal, 255), Decimal(759))
        self.assertEqual(physical_to_raw(signal, -6), 0)
        self.assertEqual(physical_to_raw(signal, Decimal("753")), 253)
        self.assertEqual(reason_of(physical_to_raw, signal, 754), "VALUE_NOT_IN_SCALE_GRID")
        self.assertEqual(reason_of(physical_to_raw, signal, 762), "RAW_OUT_OF_CONTAINER")
        self.assertEqual(reason_of(raw_to_physical, signal, 256), "RAW_OUT_OF_CONTAINER")
        self.assertEqual(reason_of(raw_to_physical, signal, True), "INTEGER_REQUIRED")
        self.assertEqual(reason_of(physical_to_raw, signal, True), "INTEGER_REQUIRED")
        self.assertEqual(reason_of(physical_to_raw, signal, "0"), "INTEGER_REQUIRED")

    def test_document_round_trips_byte_for_byte(self):
        self.assertEqual(render_dbc(self.document), CANONICAL)
        self.assertEqual(parse_dbc(render_dbc(self.document)), self.document)
        self.assertEqual(self.document["schema"], "zarc.oaif6-dbc-document/1")
        self.assertEqual(self.document["version"], "1.01")
        self.assertEqual(self.document["nodes"], ["VCU", "Board"])

    def test_decorated_spelling_parses_to_the_same_document(self):
        decorated = parse_dbc(DECORATED)
        self.assertEqual(decorated, self.document)
        self.assertEqual(render_dbc(decorated), CANONICAL)
        self.assertEqual(decorated["comments"][1]["text"], "the pinned tuple signal")

    def test_parsed_model_carries_comments_value_tables_and_attributes(self):
        self.assertEqual([entry["scope"] for entry in self.document["comments"]],
                         ["BO_", "SG_", "BU_", "FILE"])
        self.assertEqual(self.document["value_tables"],
                         [{"message_id": 291, "signal": "Sample",
                           "entries": [{"value": 0, "label": "off"}, {"value": 1, "label": "on"}]}])
        definitions = [entry for entry in self.document["attributes"] if entry["kind"] == "definition"]
        self.assertEqual([entry["type"] for entry in definitions], ["STRING", "INT", "STRING", "ENUM"])
        self.assertEqual(definitions[3]["labels"], ["NA", "Active"])
        instances = [entry for entry in self.document["attributes"] if entry["kind"] == "instance"]
        self.assertEqual([entry.get("message_id") for entry in instances], [None, 291, None, 291])
        self.assertEqual(instances[2]["node"], "Board")
        self.assertEqual(instances[3]["signal"], "Sample")
        defaults = [entry for entry in self.document["attributes"] if entry["kind"] == "default"]
        self.assertEqual(defaults, [{"kind": "default", "name": "GenMsgCycleTime", "value": "0"}])

    def test_edition6_tuple_is_read_from_the_ledger_and_resolves_in_the_document(self):
        ledger_row = next(row for row in load_ledger()["rows"] if row["id"] == self.row["id"])
        self.assertEqual(self.row, ledger_row)
        for field in ("id", "target", "edition", "selector", "member", "datatype", "unit", "meaning"):
            self.assertEqual(self.row[field], ledger_row[field])
        layout = check_frame_selector(self.row["target"], self.row["selector"])
        message, signal, resolved = dbc_signal_for_tuple(self.document, self.row)
        self.assertEqual(resolved, layout)
        self.assertEqual((message["id"], signal["name"], signal["length"], signal["byte_order"],
                          signal["signed"]), (layout[0], "Sample", layout[2], "+", False))
        self.assertEqual(signal["unit"], self.row["unit"])

    def test_projection_emits_hand_computed_payload_and_identical_unit_factor(self):
        record = dbc_projection(self.document, 500)
        self.assertEqual(record["payload_hex"], "f401000000000000")
        self.assertEqual(record["mask_hex"], "ffff000000000000")
        self.assertEqual(record["raw"], 500)
        self.assertEqual(record["selector"], self.row["selector"])
        self.assertEqual(record["member"], self.row["member"])
        self.assertEqual(record["datatype"], self.row["datatype"])
        self.assertEqual((record["unit"], record["dbc_unit"], record["unit_conversion_factor"]),
                         (self.row["unit"], self.row["unit"], "1"))
        self.assertEqual(record["unit_conversion_factor"],
                         str(conversion_factor(self.row["unit"], self.row["unit"])))
        self.assertEqual(record["multiplexing"], "LOPED_BY_DECLARED_LOSS_NOT_PARSED")
        self.assertEqual(record["permitted_loss"], self.row["permitted_loss"])
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(bytes.fromhex(record["payload_hex"]),
                         encode_signal(self.document, 291, "Sample", raw=500)[0])

    def test_exchange_encodes_decodes_and_inverse_maps_back_to_the_tuple(self):
        record = dbc_exchange(self.document, 4225)
        self.assertEqual(record["round_trip"], "MATCH")
        self.assertEqual(record["payload_hex"], "8110000000000000")
        self.assertEqual(record["decoded_raw"], 4225)
        self.assertEqual(record["decoded_physical"], "4225")
        self.assertEqual(record["inverse_selector"], self.row["selector"])
        inverse = dbc_inverse(self.document, 291, "Sample")
        mapped = {field: inverse[field] for field in ("selector", "member", "datatype", "unit", "meaning",
                                                      "edition")}
        mapped["id"] = inverse["row"]
        self.assertEqual(mapped, {field: self.row[field] for field in ("selector", "member", "datatype",
                                                                      "unit", "meaning", "edition", "id")})
        self.assertEqual(inverse["write_authority"], "NONE")
        self.assertEqual(inverse["scope"], "METADATA_LOOKUP_ONLY_NOT_TRANSPORT")

    def test_unit_law_refuses_a_disagreeing_dbc_unit(self):
        signal = find_signal(self.document, 291, "Sample")[1]
        self.assertEqual(dbc_unit_law(self.row, signal), Decimal(1))
        self.assertEqual(reason_of(dbc_unit_law, self.row, dict(signal, unit="km/h")), "UNIT_MISMATCH")
        self.assertEqual(reason_of(dbc_unit_law, self.row, dict(signal, unit="")), "UNIT_MISMATCH")
        with self.assertRaises(InteropRefusal) as caught:
            conversion_factor(signal["unit"], "km/h")
        self.assertEqual(caught.exception.reason, "CONVERSION_UNSUPPORTED")

    def test_tuple_binding_refuses_layouts_the_edition_forbids(self):
        motorola = CANONICAL.replace("SG_ Sample : 0|16+@0+", "SG_ Sample : 0|16-@1+")
        self.assertEqual(reason_of(dbc_signal_for_tuple, parse_dbc(motorola), self.row),
                         "BYTE_ORDER_UNSUPPORTED")
        signed = CANONICAL.replace("SG_ Sample : 0|16+@0+", "SG_ Sample : 0|16+@0-")
        self.assertEqual(reason_of(dbc_signal_for_tuple, parse_dbc(signed), self.row),
                         "TUPLE_DATATYPE_MISMATCH")
        narrow = CANONICAL.replace("SG_ Sample : 0|16+@0+ (1,0) [0|65535]", "SG_ Sample : 0|8+@0+ (1,0) [0|255]")
        self.assertEqual(reason_of(dbc_signal_for_tuple, parse_dbc(narrow), self.row),
                         "LAYOUT_BINDING_ABSENT")
        absent = CANONICAL.replace("BO_ 291 SampleMessage: 8 VCU", "BO_ 292 SampleMessage: 8 VCU")
        self.assertEqual(reason_of(parse_dbc, absent), "NAME_TARGET_MISMATCH")
        twin = CANONICAL.replace('    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" Board\n',
                                 '    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" Board\n'
                                 '    SG_ Twin : 0|16+@0+ (1,0) [0|65535] "1" Board\n')
        self.assertEqual(reason_of(dbc_signal_for_tuple, parse_dbc(twin), self.row),
                         "LAYOUT_BINDING_ABSENT")
        self.assertEqual(reason_of(dbc_projection, parse_dbc(signed), 500), "TUPLE_DATATYPE_MISMATCH")

    def test_inverse_refuses_unbound_pairs_and_a_wrong_direction_row(self):
        self.assertEqual(reason_of(dbc_inverse, self.document, 100, "Speed"), "TUPLE_UNBOUND")
        self.assertEqual(reason_of(dbc_inverse, self.document, 291, "NoSuchSignal"), "NAME_TARGET_MISMATCH")
        self.assertEqual(reason_of(dbc_inverse, self.document, 291, "Sample",
                                   self.ledger_with(direction="in")), "TUPLE_DIRECTION_UNSUPPORTED")
        self.assertEqual(reason_of(dbc_inverse, self.document, 291, "Sample",
                                   self.ledger_with(datatype="uint8")), "TUPLE_DATATYPE_MISMATCH")
        self.assertEqual(reason_of(dbc_inverse, self.document, 291, "Sample",
                                   self.ledger_with(selector="292:0:16")), "TUPLE_UNBOUND")
        self.assertEqual(dbc_inverse(self.document, 291, "Sample",
                                     self.ledger_with(unit="1"))["unit"], self.row["unit"])

    def test_duplicate_declarations_refuse(self):
        cases = (
            (CANONICAL.replace("BO_ 100 MotorMessage", "BO_ 291 MotorMessage"), "DUPLICATE_MESSAGE_ID"),
            (CANONICAL.replace("BO_ 100 MotorMessage", "BO_ 100 SampleMessage"), "DUPLICATE_MESSAGE_NAME"),
            (CANONICAL.replace("SG_ Torque ", "SG_ Speed "), "DUPLICATE_SIGNAL_NAME"),
            (CANONICAL.replace("BU_: VCU Board", "BU_: VCU VCU"), "DUPLICATE_NODE"),
            (CANONICAL.replace("BU_: VCU Board", "BU_: VCU Board Board"), "DUPLICATE_NODE"),
            ('BA_DEF_ BO_ "GenMsgCycleTime" INT 0 1 ;\nBA_DEF_ BO_ "GenMsgCycleTime" INT 0 2 ;\n',
             "DUPLICATE_ATTRIBUTE"),
            (CANONICAL.replace('VAL_ 291 Sample 0 "off" 1 "on" ;', 'VAL_ 291 Sample 0 "off" 0 "on" ;'),
             "DUPLICATE_VALUE_TABLE"),
        )
        for text, token in cases:
            with self.subTest(token=token):
                self.assertEqual(reason_of(parse_dbc, text), token)

    def test_signal_geometry_and_range_refusals(self):
        cases = (
            (CANONICAL.replace("BO_ 291 SampleMessage: 8", "BO_ 291 SampleMessage: 1"),
             "SIGNAL_BEYOND_MESSAGE"),
            (CANONICAL.replace("SG_ Speed : 7|16-@1+", "SG_ Speed : 49|16+@0+"), "SIGNAL_BEYOND_MESSAGE"),
            (CANONICAL.replace("SG_ Count : 56|8+@0+", "SG_ Count : 60|8+@0+"), "SIGNAL_BEYOND_MESSAGE"),
            (CANONICAL.replace("SG_ Speed : 7|16-@1+", "SG_ Speed : 70|8-@1+"), "BIT_INDEX_UNSUPPORTED"),
            (CANONICAL.replace("SG_ Speed : 7|16-@1+", "SG_ Speed : 7|64-@1+"), "NOT_REFUSED"),
            (CANONICAL.replace("SG_ Speed : 7|16", "SG_ Speed : 7|-16"), "NEGATIVE_LENGTH"),
            (CANONICAL.replace("SG_ Speed : 7|16", "SG_ Speed : 7|0"), "NEGATIVE_LENGTH"),
            (CANONICAL.replace("SG_ Speed : 7|16-@1+", "SG_ Speed : 7|16-@0+"), "BYTE_ORDER_CONTRADICTION"),
            (CANONICAL.replace("SG_ Sample : 0|16+@0+ (1,0)", "SG_ Sample : 0|16+@0+ (0.5,0)"),
             "SCALE_NOT_INTEGER"),
            (CANONICAL.replace("SG_ Sample : 0|16+@0+ (1,0)", "SG_ Sample : 0|16+@0+ (1,0.25)"),
             "SCALE_NOT_INTEGER"),
            (CANONICAL.replace("SG_ Sample : 0|16+@0+ (1,0)", "SG_ Sample : 0|16+@0+ (0,0)"),
             "FACTOR_NOT_POSITIVE"),
            (CANONICAL.replace('[0|65535] "1" Board', "[65535|0] \"1\" Board"), "RANGE_INVERTED"),
            (CANONICAL.replace("[0|65535] \"1\" Board", '[70000|80000] "1" Board'), "RANGE_EXCLUDES_RAW"),
            (CANONICAL.replace("[0|65535] \"1\" Board", '[00|65535] "1" Board'), "NUMBER_MALFORMED"),
            (CANONICAL.replace("[0|65535] \"1\" Board", '[0|65535.0] "1" Board'), "NUMBER_MALFORMED"),
            (CANONICAL.replace('"1" Board', '"1" Ghost'), "RECEIVER_UNDEFINED"),
            (CANONICAL.replace('"1" Board', '"1" 9Bad'), "IDENTIFIER_INVALID"),
            (CANONICAL.replace('"1" VCU', '"1" Board'), "RECEIVER_IS_TRANSMITTER"),
            ("VERSION \"1.01\"\nBU_: VCU\n", "NO_MESSAGES"),
            ("BU_: VCU\nBO_ 291 SampleMessage: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) [0|65535] \"1\" VCU\n",
             "VERSION_MISSING"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 8 Ghost\n', "TRANSMITTER_UNDEFINED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 8 VCU\n', "MESSAGE_EMPTY"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 0 VCU\n', "MESSAGE_SIZE_UNSUPPORTED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 9 VCU\n', "MESSAGE_SIZE_UNSUPPORTED"),
            ('VERSION 1.01\nBU_: VCU\n', "VERSION_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nSG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VCU\n',
             "SIGNAL_OWNER_STALE"),
            ('BO_ 291 SampleMessage: 8 VCU\nVERSION "1.01"\nBU_: VCU\n', "STATEMENT_ORDER_INVALID"),
            ('VERSION "1.01"\nBO_ 291 SampleMessage: 8 VCU\nBU_: VCU\n', "STATEMENT_ORDER_INVALID"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage 8 VCU\n', "BO_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 3000 SampleMessage: 8 VCU\n', "BO_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 9bad: 8 VCU\n', "BO_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 8 VCU\n    SG_ Sample 0|16+@0+ (1,0) '
             '[0|65535] "1" VCU\n', "SIGNAL_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) '
             '[0|65535] 1 VCU\n', "SIGNAL_MALFORMED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 SampleMessage: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) '
             '[0|65535] "1" VCU\nCM_ BO_ 291 "x"', "STATEMENT_UNTERMINATED"),
        )
        for text, token in cases:
            with self.subTest(token=token, text=text[-40:]):
                self.assertEqual(reason_of(parse_dbc, text), token)

    def test_subset_markers_and_unsupported_constructs_refuse(self):
        cases = (
            (CANONICAL.replace("BO_ 100 MotorMessage: 8 Board", "BO_ 100 MotorMessage: 8 TX_Board"),
             "BO_TX_UNSUPPORTED"),
            (CANONICAL.replace("BO_ 100 MotorMessage", "BO_ 100 G8_MotorMessage"), "BO_MULTIPLEX_UNSUPPORTED"),
            (CANONICAL.replace("BO_ 100 MotorMessage", "BO_ 100 EV5_MotorMessage"), "BO_MULTIPLEX_UNSUPPORTED"),
            (CANONICAL.replace("SG_ Sample :", "SG_ Sample M :"), "BO_MULTIPLEX_UNSUPPORTED"),
            (CANONICAL.replace("SG_ Sample :", "SG_ Sample m3 :"), "BO_MULTIPLEX_UNSUPPORTED"),
            ('NS_ :\nVERSION "1.01"\n', "CONSTRUCT_UNSUPPORTED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\nSG_MUL_VAL_ 291 Sample Sample 0-0;\n',
             "CONSTRUCT_UNSUPPORTED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VCU\nBA_REL_ "r" BO_ 291 BO_ 100 0 ;\n',
             "CONSTRUCT_UNSUPPORTED"),
            ('VERSION "1.01"\nBU_: VCU\nVAL_TABLE_ Colors 1 "red" ;\n', "CONSTRUCT_UNSUPPORTED"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VCU\nBS_:\n',
             "CONSTRUCT_UNSUPPORTED"),
        )
        for text, token in cases:
            with self.subTest(token=token, text=text[-46:]):
                self.assertEqual(reason_of(parse_dbc, text), token)

    def test_value_table_refusals(self):
        cases = (
            (CANONICAL.replace("VAL_ 291 Sample", "VAL_ 999 Sample"), "NAME_TARGET_MISMATCH"),
            (CANONICAL.replace("VAL_ 291 Sample", "VAL_ 291 Missing"), "NAME_TARGET_MISMATCH"),
            (CANONICAL.replace("VAL_ 291 Sample 0 \"off\" 1 \"on\" ;", 'VAL_ 291 Sample "off" ;'),
             "VALUE_TABLE_MALFORMED"),
            (CANONICAL.replace("VAL_ 291 Sample 0 \"off\" 1 \"on\" ;", 'VAL_ 291 Sample 0 "off" junk 1 ;'),
             "VALUE_TABLE_MALFORMED"),
            (CANONICAL.replace('VAL_ 291 Sample 0 "off" 1 "on" ;', 'VAL_ 100 Speed 70000 "far" ;'),
             "RAW_OUT_OF_CONTAINER"),
            ('VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VCU\nVAL_ 291 Sample 0 "off"',
             "STATEMENT_UNTERMINATED"),
        )
        for text, token in cases:
            with self.subTest(token=token, text=text[-46:]):
                self.assertEqual(reason_of(parse_dbc, text), token)

    def test_attribute_refusals(self):
        cases = (
            ('BA_DEF_ BO_ "GenMsgILSupport" REG_DRAFT 1 2 ;\n', "ATTRIBUTE_TYPE_UNSUPPORTED"),
            ('BA_DEF_ MSG "Odd" STRING ;\n', "ATTRIBUTE_TYPE"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Missing" BO_ 291 1 ;\n', "ATTRIBUTE_UNDEFINED"),
            ('BA_DEF_DEF_ "Missing" 1 ;\n', "ATTRIBUTE_UNDEFINED"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Cycle" BO_ 291 1.5 ;\n', "INTEGER_REQUIRED"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Cycle" BO_ 1 ;\n', "TARGET_ARITY_INVALID"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Cycle" 1 ;\n', "TARGET_ARITY_INVALID"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Cycle" ;\n', "ATTRIBUTE_TYPE"),
            ('BA_DEF_ BO_ "Cycle" INT 0 1 ;\nBA_ "Cycle" SG_ 291 Sample 1 ;\n', "ATTRIBUTE_OWNER_UNSUPPORTED"),
            ('BA_DEF_ BO_ "Cycle" INT x y ;\n', "ATTRIBUTE_VALUE_MALFORMED"),
            ('BA_DEF_ STRING "Odd" STRING ;\n', "ATTRIBUTE_TYPE"),
            ('BA_DEF_ BU_ "Role" STRING ;\nBA_ "Role" BU_ Ghost "x" ;\n', "ATTRIBUTE_TARGET_ABSENT"),
            ('BA_DEF_ "Note" STRING ;\nBA_ "Note" "a"b"c" ;\n', "TEXT_CONTROL_CHARACTER"),
            ('BA_DEF_ "Note" STRING "extra" ;\n', "ATTRIBUTE_VALUE_MALFORMED"),
            ('BA_DEF_ SG_ "S" ENUM "a","b" ;\nBA_ "S" SG_ 291 Sample "c" ;\n', "ATTRIBUTE_VALUE_MALFORMED"),
            ('BA_DEF_ "A" ;\n', "ATTRIBUTE_TYPE"),
            ('BA_ "A" 1 ;\n', "ATTRIBUTE_UNDEFINED"),
        )
        prefix = 'VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\n    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VCU\n'
        for text, token in cases:
            with self.subTest(token=token, text=text[:40]):
                self.assertEqual(reason_of(parse_dbc, prefix + text), token)

    def test_codec_input_and_payload_refusals(self):
        self.assertEqual(reason_of(parse_dbc, 291), "INPUT_TYPE")
        self.assertEqual(reason_of(parse_dbc, ""), "INPUT_BOUNDS")
        self.assertEqual(reason_of(render_dbc, {"schema": "other"}), "INPUT_TYPE")
        self.assertEqual(reason_of(render_dbc, {"schema": "zarc.oaif6-dbc-document/1", "version": "1.01",
                                                 "nodes": [], "messages": [], "comments": [],
                                                 "value_tables": [], "attributes": []}), "BU_MISSING")
        self.assertEqual(reason_of(render_dbc, {"schema": "zarc.oaif6-dbc-document/1", "version": None,
                                                 "nodes": ["a"], "messages": [], "comments": [],
                                                 "value_tables": [], "attributes": []}), "VERSION_MISSING")
        self.assertEqual(reason_of(bit_layout, WIDE_SIGNAL, ), "NOT_REFUSED")
        self.assertEqual(reason_of(bit_layout, dict(WIDE_SIGNAL, byte_order="x")), "BYTE_ORDER_UNSUPPORTED")
        self.assertEqual(reason_of(bit_layout, {"name": "x"}), "SIGNAL_MALFORMED")
        self.assertEqual(reason_of(decode_signal, self.document, 291, "Sample", b"\x00\x00"), "PAYLOAD_SIZE")
        self.assertEqual(reason_of(decode_signal, self.document, 291, "Sample", "f401"), "PAYLOAD_SIZE")
        self.assertEqual(reason_of(encode_signal, self.document, 291, "Sample", raw=65536),
                         "RAW_OUT_OF_CONTAINER")
        self.assertEqual(reason_of(encode_signal, self.document, 291, "Sample", raw=True), "INTEGER_REQUIRED")
        self.assertEqual(reason_of(encode_signal, self.document, 291, "Sample"), "INTEGER_REQUIRED")
        self.assertEqual(reason_of(find_signal, "document", 291, "Sample"), "INPUT_TYPE")
        self.assertEqual(reason_of(dbc_projection, self.document, 70000), "RAW_OUT_OF_CONTAINER")
        self.assertEqual(reason_of(dbc_projection, self.document, 1.5), "VALUE_NOT_IN_SCALE_GRID")
        self.assertEqual(reason_of(dbc_exchange, self.document, 65536), "RAW_OUT_OF_CONTAINER")

    def test_truncation_sweep_refuses_or_reproduces_the_prefix_exactly(self):
        for index in range(1, len(CANONICAL)):
            with self.subTest(index=index):
                try:
                    document = parse_dbc(CANONICAL[:index])
                except DbcRefusal as error:
                    self.assertIn(error.reason, REASON_VOCABULARY)
                except Exception as error:  # a stdlib escape would be a defect in the codec
                    self.fail(f"prefix of {index} characters escaped as {type(error).__name__}: {error}")
                else:
                    self.assertEqual(render_dbc(document).rstrip(), CANONICAL[:index].rstrip())
                    self.assertEqual(parse_dbc(render_dbc(document)), document)

    def test_truncation_mid_statement_names_the_rule(self):
        cut = CANONICAL.index('VAL_ 291 Sample 0 "off" 1 "on" ;')
        for index in (cut + 20, cut + 24, len(CANONICAL) - 6):
            with self.subTest(index=index):
                self.assertIn(reason_of(parse_dbc, CANONICAL[:index]),
                              ("STATEMENT_UNTERMINATED", "TRUNCATED_FILE", "VALUE_TABLE_MALFORMED",
                               "NAME_TARGET_MISMATCH", "DUPLICATE_VALUE_TABLE", "SIGNAL_MALFORMED"))
        prefix = parse_dbc(CANONICAL[:CANONICAL.index('CM_ "document note')])
        self.assertEqual(prefix, {**self.document, "comments": self.document["comments"][:3],
                                  "value_tables": [], "attributes": []})
        self.assertEqual(reason_of(parse_dbc, CANONICAL[:CANONICAL.index("BO_ 100") + 12]), "BO_MALFORMED")
        self.assertEqual(reason_of(parse_dbc, CANONICAL[:CANONICAL.index("VAL_ 291 Sample") + 21]),
                         "TRUNCATED_FILE")
        self.assertEqual(reason_of(parse_dbc, 'VERSION "1.01"\nBU_: VCU\nBO_ 291 M: 8 VCU\n'
                                              '    SG_ Sample : 0|16+@0+ (1,0) [0|65535] "1" VC'),
                         "RECEIVER_UNDEFINED")

    def test_quoted_text_boundaries_and_marker_comments(self):
        # A quote inside quoted text has no DBC escape, so the record is refused rather than guessed at.
        self.assertEqual(reason_of(parse_dbc, CANONICAL.replace('CM_ "document note" ;',
                                                                'CM_ "do"cu"ment" ;')),
                         "COMMENT_MALFORMED")
        self.assertEqual(reason_of(parse_dbc, CANONICAL.replace('CM_ "document note" ;', 'CM_ ;')),
                         "COMMENT_MALFORMED")
        self.assertEqual(reason_of(parse_dbc, CANONICAL.replace('CM_ "document note" ;', 'CM_ 99 "x" ;')),
                         "COMMENT_MALFORMED")
        # Whitespace inside a quoted comment collapses to single spaces, which is what rendering emits.
        spaced = parse_dbc(CANONICAL.replace('CM_ "document note" ;', 'CM_ "doc\tument" ;'))
        self.assertEqual(spaced["comments"][3]["text"], "doc ument")
        self.assertEqual(render_dbc(spaced), CANONICAL.replace('CM_ "document note" ;',
                                                              'CM_ "doc ument" ;'))
        crlf = parse_dbc(CANONICAL.replace('CM_ BU_ Board "second node" ;', 'CM_ BU_ Board "a\rb" ;'))
        self.assertEqual(crlf["comments"][2]["text"], "a b")
        self.assertEqual(reason_of(render_dbc, dict(self.document,
                                                    comments=[{"scope": "FILE", "text": "a\rb"}])),
                         "TEXT_CONTROL_CHARACTER")
        self.assertEqual(reason_of(parse_dbc, CANONICAL.replace('CM_ BU_ Board "second node" ;',
                                                                'CM_ BU_ Ghost "x" ;')),
                         "COMMENT_TARGET_ABSENT")

    def test_admission_probe_reports_the_ledgers_own_answer(self):
        probe = admission_probe()
        self.assertEqual(probe["row"], self.row["id"])
        self.assertEqual(probe["scope"], "LEDGER_ADMISSION_PROBE_ONLY")
        try:
            admitted = require_admitted(self.row["target"], self.row["edition"], self.row["selector"],
                                        self.row["direction"])
        except InteropRefusal as error:
            self.assertFalse(probe["admitted"])
            self.assertEqual(probe["token"], error.reason)
            self.assertTrue(probe["missing_authority"])
            self.assertEqual(probe["ledger_tier"], self.row["evidence_tier"])
        else:
            self.assertTrue(probe["admitted"])
            self.assertEqual(probe["ledger_tier"], admitted["evidence_tier"])
            self.assertNotEqual(probe["token"], "INTEROP_UNSUPPORTED")

    def test_projection_stays_correct_when_the_ledger_row_moves(self):
        # The binding reads the row, so a row with a different unit must refuse rather than convert.
        moved = dict(self.row, unit="km/h")
        self.assertEqual(reason_of(dbc_projection, self.document, 500, moved), "UNIT_MISMATCH")
        renamed = dict(self.row, selector="291:8:16")
        self.assertEqual(reason_of(dbc_signal_for_tuple, self.document, renamed), "LAYOUT_BINDING_ABSENT")


    def test_refusal_vocabulary_is_unique_wired_and_classified(self):
        source = inspect.getsource(oaif6_dbc_codec)
        self.assertEqual(len(REASON_VOCABULARY), len(set(REASON_VOCABULARY)))
        for token in REASON_VOCABULARY:
            self.assertGreaterEqual(source.count(f'"{token}"'), 2,
                                    f"{token} is declared but never raised in the module")
        for token in SUBSET_REFUSALS:
            self.assertIn(token, REASON_VOCABULARY)
        self.assertTrue(DbcRefusal("UNIT_MISMATCH", "detail").subset_only)
        self.assertFalse(DbcRefusal("BO_MALFORMED", "detail").subset_only)
        self.assertTrue(str(DbcRefusal("BO_MALFORMED", "detail")).startswith("BO_MALFORMED:"))


    # -------------------------------------------------- wave B token pinning

    def test_bu_record_without_a_colon_refuses(self):
        # BU_MALFORMED, the first of three raisable sites in `_nodes`: the colon that closes the optional
        # leading transmitter name is the record's only structural marker.
        text = CANONICAL.replace("BU_: VCU Board", "BU_ VCU Board")
        self.assertNotEqual(CANONICAL, text)
        with self.assertRaises(DbcRefusal) as caught:
            parse_dbc(text)
        self.assertEqual("BU_MALFORMED", caught.exception.reason)
        self.assertIn("the colon closing the optional leading transmitter name is missing",
                      str(caught.exception))
        self.assertIn("BU_ record 'VCU Board'", str(caught.exception))

    def test_bu_record_naming_no_node_refuses(self):
        # BU_MALFORMED, the lower bound of `1 <= len(names) <= MAX_NODES`.
        text = CANONICAL.replace("BU_: VCU Board", "BU_:")
        with self.assertRaises(DbcRefusal) as caught:
            parse_dbc(text)
        self.assertEqual("BU_MALFORMED", caught.exception.reason)
        self.assertIn("0 node names; expected 1-64", str(caught.exception))

    def test_bu_record_beyond_the_node_bound_refuses(self):
        # The upper bound of the same require: 65 names, so the count the detail reports is the operand.
        nodes = " ".join(f"Node{i}" for i in range(65))
        text = CANONICAL.replace("BU_: VCU Board", f"BU_: {nodes}")
        with self.assertRaises(DbcRefusal) as caught:
            parse_dbc(text)
        self.assertEqual("BU_MALFORMED", caught.exception.reason)
        self.assertIn("65 node names; expected 1-64", str(caught.exception))
        self.assertEqual(64, oaif6_dbc_codec.MAX_NODES)

    def test_bu_record_with_two_names_before_the_colon_refuses(self):
        # BU_MALFORMED, the third site: text before the colon must be empty or the single transmitter.
        text = CANONICAL.replace("BU_: VCU Board", "BU_ VCU Board: ECUM")
        with self.assertRaises(DbcRefusal) as caught:
            parse_dbc(text)
        self.assertEqual("BU_MALFORMED", caught.exception.reason)
        self.assertIn("text before the colon must be empty or the single leading node name",
                      str(caught.exception))
        self.assertIn("BU_ record 'VCU Board: ECUM'", str(caught.exception))

    def test_unit_law_refuses_a_non_unitary_factor_for_identical_spellings(self):
        # UNIT_INCONSISTENT, dbc:708. `dbc_unit_law` tests equality first, so the only way the factor is
        # not 1 is the ledger's own conversion table disagreeing with itself. The guard is the second line
        # of defence that stops such a factor reaching the encoder, and this stages that disagreement at
        # the seam the module imports (no corpus unit pair produces it -- see the next test and findings).
        signal = {"name": "Sample", "unit": self.row["unit"]}
        with mock.patch.object(oaif6_dbc_codec, "conversion_factor",
                               lambda from_unit, to_unit: Decimal(5) / Decimal(18)):
            with self.assertRaises(DbcRefusal) as caught:
                dbc_unit_law(dict(self.row), signal)
        self.assertEqual("UNIT_INCONSISTENT", caught.exception.reason)
        self.assertIn(f"for two spellings of the unit {self.row['unit']!r}", str(caught.exception))
        self.assertIn("0.2777", str(caught.exception))
        self.assertTrue(caught.exception.subset_only, "UNIT_INCONSISTENT is a subset limit, not a defect")

    def test_equal_unit_spellings_never_reach_the_factor_guard(self):
        # The reachability half: with the real ledger table, equal spellings always return exactly 1, so
        # `require(factor == Decimal(1))` cannot fire from corpus data. Any other token here means the
        # factor guard moved ahead of, or replaced, the equality test it sits behind.
        outcomes = {}
        for unit in ("1", "km/h", "m/s", "kg", "", "%"):
            row = dict(self.row, unit=unit)
            signal = {"name": "Sample", "unit": unit}
            try:
                outcomes[unit] = dbc_unit_law(row, signal)
            except DbcRefusal as error:
                outcomes[unit] = error.reason
        self.assertNotIn("UNIT_INCONSISTENT", set(str(value) for value in outcomes.values()),
                         f"the factor guard became reachable from corpus units: {outcomes}")
        for unit, outcome in outcomes.items():
            with self.subTest(unit=unit):
                if outcome == Decimal(1):
                    continue
                self.assertIn(str(outcome), ("UNIT_MISMATCH", "CONVERSION_UNSUPPORTED", "INPUT_TYPE"),
                              f"unit {unit!r} refused with {outcome!r}")


if __name__ == "__main__":
    unittest.main()
