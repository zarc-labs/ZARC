# SPDX-License-Identifier: Apache-2.0
"""Tests for the ZARC XCDR2 / PL_CDR2 codec keyed to Edition 6 ``E6I-06-DDS-XTYPES``.

Every byte vector below was computed by hand from the layout law the module states in
:data:`engineering.simulation.oaif6_xcdr_codec.ALIGNMENT_LAW`, :data:`.PID_LENGTH_LAW` and
:data:`.DHEADER_LAW`, then pinned, so the codec is pinned rather than self-consistent. No DDS
middleware (Fast DDS, Eclipse Cyclone DDS, OpenDDS) parsed any of these octets in this repository;
the assertions prove ZARC's writer agrees with ZARC's reader and with the written layout, and nothing
more. ``service_ipc``/``service_native`` interop tests name the exact point where the two framing
surfaces diverge.
"""
from decimal import Decimal
import inspect
import re
import unittest

from engineering.simulation import oaif6_xcdr_codec as cdr
from engineering.simulation import service_ipc as ipc
from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import (InteropRefusal, catalogue_rows,
                                                                load_ledger)

# The codec reaches the Edition 6 ledger through a bound authority instead of a static
# simulation -> integration import, which the generated layering register does not admit. The
# binding is the real module, so every row, type name and unit law below is the ledger's own.
cdr.bind_ledger_authority(ledger_module)

# The mixed-width struct used by the pinned vectors, in declaration order.
MIXED_MEMBERS = (("flags", "uint8"), ("speed", "uint16"), ("count", "uint32"), ("stamp", "uint64"))
MIXED_VALUES = {"flags": 0x5a, "speed": 1000, "count": 70000, "stamp": 2**40 + 1}
# Hand computation, plain XCDR2 little endian. Encapsulation `00 00 00 06` = options 0x0000 then
# kind 0x0006. Member region offsets are counted from the octet after that header:
#   flags (uint8, align 1) at 0  -> `5a`                      (0x5a = 90)
#   speed (uint16, align 2) at 2 -> 1 pad `00`, 1000 = 0x03e8 -> `e8 03`
#   count (uint32, align 4) at 4 -> 70000 = 0x00011170        -> `70 11 01 00`
#   stamp (uint64, align 8) at 8 -> 2**40+1 = 0x0000010000000001 -> `01 00 00 00 00 01 00 00`
MIXED_PLAIN_LITTLE = "00000006" + "5a" + "00" + "e803" + "70110100" + "0100000000010000"
# Same struct, big endian: kind 0x0007, identical offsets, every multi-octet value reversed.
MIXED_PLAIN_BIG = "00000007" + "5a" + "00" + "03e8" + "00011170" + "0000010000000001"


def mixed_plain(extensibility="FINAL"):
    return cdr.make_type("MixedPlain", MIXED_MEMBERS, extensibility=extensibility, style="plain")


def mixed_parameterized(extensibility="FINAL", extra=()):
    members = [{"name": name, "type": mtype, "pid": index + 1}
               for index, (name, mtype) in enumerate(MIXED_MEMBERS)]
    return cdr.make_type("MixedParam", members + list(extra), extensibility=extensibility,
                         style="parameterized")


class EncapsulationHeader(unittest.TestCase):
    """The 4-octet ``octet2 options`` + ``octet2 kind`` header and its refusal set."""

    def test_kind_table_both_styles_both_endian(self):
        self.assertEqual(cdr.encap_header(0x0006), bytes.fromhex("00000006"))
        self.assertEqual(cdr.encap_header(0x0007), bytes.fromhex("00000007"))
        self.assertEqual(cdr.encap_header(0x0008), bytes.fromhex("00000008"))
        self.assertEqual(cdr.encap_header(0x0009), bytes.fromhex("00000009"))
        self.assertEqual(cdr.kind_for("plain", "little"), 0x0006)
        self.assertEqual(cdr.kind_for("plain", "big"), 0x0007)
        self.assertEqual(cdr.kind_for("parameterized", "little"), 0x0008)
        self.assertEqual(cdr.kind_for("parameterized", "big"), 0x0009)
        opened = cdr.open_encap(bytes.fromhex("00000009") + b"\x00" * 8)
        self.assertEqual((opened["style"], opened["endianness"], opened["kind_hex"]),
                         ("parameterized", "big", "0x0009"))
        self.assertEqual(len(opened["body"]), 8)

    def test_options_field_and_short_header_refuse(self):
        for raw, reason in ((b"", "ENCAP_TRUNCATED"), (b"\x00\x00\x00", "ENCAP_TRUNCATED"),
                            (bytes.fromhex("00010006"), "ENCAP_OPTIONS_UNKNOWN"),
                            (bytes.fromhex("ffff0006"), "ENCAP_OPTIONS_UNKNOWN")):
            with self.subTest(raw=raw), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.open_encap(raw)
            self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.open_encap("00000006")
        self.assertEqual(caught.exception.reason, "ENCAP_TYPE_INVALID")

    def test_unimplemented_kinds_refuse_instead_of_being_parsed(self):
        for kind in (0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x000a, 0x000b):
            with self.subTest(kind=kind), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.open_encap(struct4(kind) + bytes(12))
            self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNSUPPORTED")
            self.assertIn("ZARC implements the XCDR2 and PL_CDR2 kinds only", caught.exception.detail)
        for kind in (0x0000, 0x000c, 0x1234):
            with self.subTest(kind=kind), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.open_encap(struct4(kind) + bytes(12))
            self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNKNOWN")

    def test_encap_kind_argument_bounds(self):
        for bad in (-1, 0x10000, "0006"):
            with self.subTest(bad=bad), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.encap_header(bad)
            self.assertEqual(caught.exception.reason, "ENCAP_KIND_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.kind_for("plain", "middle")
        self.assertEqual(caught.exception.reason, "ENDIAN_INVALID")


def struct4(kind):
    """An encapsulation header carrying ``kind`` with options 0."""
    return bytes([0x00, 0x00, (kind >> 8) & 0xFF, kind & 0xFF])


class PlainXcdr2Vectors(unittest.TestCase):
    """Hand-computed plain XCDR2 bytes: alignment 1/2/4/8 and both endiannesses."""

    def test_mixed_width_struct_little_endian_is_pinned(self):
        raw = cdr.encode_plain(mixed_plain(), MIXED_VALUES, "little")
        self.assertEqual(raw.hex(), MIXED_PLAIN_LITTLE)
        self.assertEqual(len(raw), 20)

    def test_mixed_width_struct_big_endian_is_pinned(self):
        raw = cdr.encode_plain(mixed_plain(), MIXED_VALUES, "big")
        self.assertEqual(raw.hex(), MIXED_PLAIN_BIG)
        self.assertEqual(len(raw), 20)

    def test_round_trip_both_endian(self):
        for endianness in ("little", "big"):
            raw = cdr.encode_plain(mixed_plain(), MIXED_VALUES, endianness)
            sample = cdr.decode(raw, mixed_plain())
            with self.subTest(endianness=endianness):
                self.assertEqual(sample["values"], MIXED_VALUES)
                self.assertEqual(sample["style"], "plain")
                self.assertEqual(sample["endianness"], endianness)
                self.assertEqual(sample["loss_policy"], "NONE")
                self.assertEqual(sample["unknown_tail_hex"], "")
                self.assertIsNone(sample["dheader"])
                self.assertEqual(sample["scope"], "IN_PROCESS_ENCODE_DECODE_ZARC_READER_ONLY")
                self.assertEqual(sample["acceptance"], "NOT RUN")

    def test_string_and_bytes_vectors(self):
        schema = cdr.make_type("Text", (("label", "string"), ("blob", "bytes")),
                               extensibility="FINAL", style="plain")
        values = {"label": "hi", "blob": b"\xde\xad"}
        raw = cdr.encode_plain(schema, values, "little")
        # Encapsulation `00 00 00 06`; label at offset 0: octet4 count 3 (two chars + NUL) ->
        # `03 00 00 00`, then `68 69 00`; blob needs 4-octet alignment (its count field) so 1 pad
        # byte -> `00`, count 2 -> `02 00 00 00`, payload `de ad`, then 2 pad octets are NOT written
        # in the plain style (the next member aligns itself).
        expected = "00000006" + "03000000" + "686900" + "00" + "02000000" + "dead"
        self.assertEqual(raw.hex(), expected)
        self.assertEqual(cdr.decode(raw, schema)["values"], values)
        big = cdr.encode_plain(schema, values, "big")
        self.assertEqual(big.hex(), "00000007" + "00000003" + "686900" + "00"
                         + "00000002" + "dead")
        self.assertEqual(cdr.decode(big, schema)["values"], values)

    def test_bool_and_float_widths(self):
        schema = cdr.make_type("Wide", (("on", "bool"), ("ratio", "float32"), ("big", "float64")),
                               extensibility="FINAL", style="plain")
        raw = cdr.encode_plain(schema, {"on": True, "ratio": 0.5, "big": -1.0}, "little")
        # `00 00 00 06` | bool 1 octet `01` | 3 pad to 4-octet alignment | 0.5 as binary32 LE
        # `00 00 00 3f` | -1.0 as binary64 LE `00 00 00 00 00 00 f0 bf`
        self.assertEqual(raw.hex(), "00000006" + "01" + "000000" + "0000003f" + "000000000000f0bf")
        self.assertEqual(cdr.decode(raw, schema)["values"],
                         {"on": True, "ratio": 0.5, "big": -1.0})

    def test_plain_truncation_refuses(self):
        schema = mixed_plain()
        raw = bytes.fromhex(MIXED_PLAIN_LITTLE)
        for cut in (4, 6, 10, 14, 19):
            with self.subTest(cut=cut), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.decode(raw[:cut], schema)
            self.assertEqual(caught.exception.reason, "MEMBER_TRUNCATED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes.fromhex("00000006"), schema)
        self.assertEqual(caught.exception.reason, "MEMBER_TRUNCATED")

    def test_style_and_type_refusals(self):
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mixed_parameterized(), MIXED_VALUES)
        self.assertEqual(caught.exception.reason, "STYLE_MISMATCH")
        # A MUTABLE type may not travel in the plain style even when the schema claims it.
        mutable_plain = cdr.make_type("Mp", MIXED_MEMBERS, extensibility="MUTABLE", style="plain")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mutable_plain, MIXED_VALUES)
        self.assertEqual(caught.exception.reason, "PLAIN_STYLE_FORBIDDEN")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mixed_plain(), MIXED_VALUES, "middle")
        self.assertEqual(caught.exception.reason, "ENDIAN_INVALID")
        # A sample whose kind says parameterized against a plain type.
        other = cdr.encode_parameterized(mixed_parameterized(), MIXED_VALUES)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(other, mixed_plain())
        self.assertEqual(caught.exception.reason, "STYLE_MISMATCH")


class PlCdr2Vectors(unittest.TestCase):
    """Hand-computed PL_CDR2 bytes: DHeader, pid/eid/length triples, sentinel, alignment pad."""

    def test_mixed_struct_parameterized_little_endian(self):
        raw = cdr.encode_parameterized(mixed_parameterized(), MIXED_VALUES, "little")
        # Encapsulation `00 00 00 08`. DHeader: options = EK 0x80000000 | member count 4 ->
        # LE `04 00 00 80`; octet length of the parameter region = 4 headers (8 each) +
        # values (4 + 4 + 4 + 8 = 20) + sentinel 8 = 60 = 0x3c -> `3c 00 00 00`.
        # pid1/eid0/len4 `5a 00 00 00`; pid2 len4 `10 27 00 00`; pid3 len4 `70 11 01 00`;
        # pid4 len8 `08 07 06 05 04 03 02 01`; sentinel `00 00 00 00 00 00 00 00`.
        expected = "".join((
            "00 00 00 08",                          # PL_CDR2 little endian
            "04 00 00 80",                          # DHeader options: EK | member count 4
            "3c 00 00 00",                          # DHeader length: 60 octets of parameters
            "01 00 00 00 04 00 00 00 5a 00 00 00",  # pid 1 uint8 + 3 pad
            "02 00 00 00 04 00 00 00 e8 03 00 00",  # pid 2 uint16 + 2 pad
            "03 00 00 00 04 00 00 00 70 11 01 00",  # pid 3 uint32
            "04 00 00 00 08 00 00 00 01 00 00 00 00 01 00 00",  # pid 4 uint64
            "00 00 00 00 00 00 00 00")).replace(" ", "")  # sentinel pid 0x0000 / eid 0x0000
        self.assertEqual(raw.hex(), expected)
        self.assertEqual(len(raw), 72)

    def test_mixed_struct_parameterized_big_endian(self):
        raw = cdr.encode_parameterized(mixed_parameterized(), MIXED_VALUES, "big")
        expected = "".join((
            "00 00 00 09", "80 00 00 04", "00 00 00 3c",
            "00 01 00 00 00 00 00 04 5a 00 00 00",
            "00 02 00 00 00 00 00 04 03 e8 00 00",
            "00 03 00 00 00 00 00 04 00 01 11 70",
            "00 04 00 00 00 00 00 08 00 00 01 00 00 00 00 01",
            "00 00 00 00 00 00 00 00")).replace(" ", "")
        self.assertEqual(raw.hex(), expected)
        sample = cdr.decode(raw, mixed_parameterized())
        self.assertEqual(sample["values"], MIXED_VALUES)
        self.assertEqual(sample["endianness"], "big")
        self.assertEqual(sample["dheader"]["member_count"], 4)
        self.assertEqual(sample["dheader"]["octet_length"], 60)

    def test_sentinel_and_header_are_present(self):
        raw = cdr.encode_parameterized(mixed_parameterized(), MIXED_VALUES, "little")
        self.assertEqual(raw[-8:], bytes(8))
        sample = cdr.decode(raw, mixed_parameterized())
        self.assertTrue(sample["dheader"]["ek"])
        self.assertEqual(sample["dheader"]["options_hex"], "0x80000004")
        self.assertEqual(sample["loss_policy"], "NONE")

    def test_without_ek_the_member_count_is_not_claimed(self):
        raw = cdr.encode_parameterized(mixed_parameterized(), MIXED_VALUES, "little", ek=False)
        self.assertEqual(raw[4:8], bytes(4))
        sample = cdr.decode(raw, mixed_parameterized())
        self.assertFalse(sample["dheader"]["ek"])
        self.assertIsNone(sample["dheader"]["member_count"])
        self.assertEqual(sample["values"], MIXED_VALUES)

    def test_unknown_member_skip_vector(self):
        """One hand-built unknown parameter: skipped by length, preserved, never dropped."""
        local = mixed_parameterized("MUTABLE")
        # Same four known parameters, plus pid 9 (unknown locally) with a 4-octet value region
        # `de ad be ef`, then the sentinel. Region = 60 + 12 = 72 = 0x48, member count 5.
        raw = bytes.fromhex("".join((
            "00000008",            # PL_CDR2 little endian
            "05000080",            # DHeader options: EK bit plus member count 5
            "48000000",            # DHeader length: 72 octets of parameters
            "0100000004000000 5a000000",
            "0200000004000000 e8030000",
            "0300000004000000 70110100",
            "0900000004000000 deadbeef",
            "0400000008000000 0100000000010000",
            "0000000000000000",     # sentinel pid 0x0000 / eid 0x0000, length 0
        )).replace(" ", ""))
        sample = cdr.decode(raw, local)
        self.assertEqual(sample["values"], MIXED_VALUES)
        self.assertEqual(sample["loss_policy"], "UNKNOWN_PRESERVED")
        self.assertEqual(len(sample["unknown_members"]), 1)
        unknown = sample["unknown_members"][0]
        self.assertEqual(unknown["pid"], 9)
        self.assertEqual(unknown["raw_hex"], "deadbeef")
        self.assertFalse(unknown["long_member_id"])

    def test_truncation_refusals(self):
        schema = mixed_parameterized("MUTABLE")
        raw = cdr.encode_parameterized(schema, MIXED_VALUES, "little")
        self.assertEqual(len(raw), 72)
        # Layout of that sample: encapsulation 0..4, DHeader options 4..8, DHeader length 8..12,
        # parameters from 12: pid 1 at 12, pid 2 at 24, pid 3 at 36, pid 4 at 48, sentinel 64..72.
        for cut, reason in ((4, "DHEADER_TRUNCATED"), (8, "DHEADER_TRUNCATED"),
                            (11, "DHEADER_TRUNCATED"), (12, "TRAILING_TRUNCATED"),
                            (20, "TRAILING_TRUNCATED"), (71, "TRAILING_TRUNCATED")):
            with self.subTest(cut=cut), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.decode(raw[:cut], schema)
            self.assertEqual(caught.exception.reason, reason)
        # A cut that leaves a three-octet fragment where a pid/eid/length triple belongs.
        forged = bytearray(raw[:12 + 55])
        forged[8:12] = (55).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "PID_TRUNCATED")
        # A parameter that claims more octets than the declared region holds: the uint64
        # parameter at 48 says 12 while only 16 octets (its own 8 plus the sentinel) remain.
        forged = bytearray(raw)
        forged[52:56] = (12).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "PARAM_LENGTH_MISMATCH")
        # A parameter that claims more octets than the declared region holds: pid 1 says 60 while
        # only 52 octets follow its own header.
        forged = bytearray(raw)
        forged[16:20] = (60).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "PARAM_TRUNCATED")
        # No sentinel at all: the region stops after the four real parameters.
        forged = bytearray(raw[:-8])
        forged[8:12] = (52).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "SENTINEL_MISSING")
        # A sentinel dropped in the middle of the list still terminates parsing, so the
        # octets behind it are unaccounted for and refused, never read as members.
        broken = bytearray(raw)
        broken[24:32] = bytes(8)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), schema)
        self.assertEqual(caught.exception.reason, "TRAILING_AFTER_SENTINEL")
        # Extra octets after the sentinel.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(raw + b"\x00\x00\x00\x00", schema)
        self.assertEqual(caught.exception.reason, "TRAILING_DATA")
        # Member count disagrees with the parameters actually parsed.
        forged = bytearray(raw)
        forged[4:8] = (0x80000003).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "MEMBER_COUNT_MISMATCH")
        # A DHeader that asks for must-understand handling.
        forged = bytearray(raw)
        forged[4:8] = (0xC0000004).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(forged), schema)
        self.assertEqual(caught.exception.reason, "MUST_UNDERSTAND_UNSUPPORTED")

    def test_malformed_parameter_lists_refuse(self):
        schema = mixed_parameterized("MUTABLE")
        raw = bytearray(cdr.encode_parameterized(schema, MIXED_VALUES, "little"))
        # Sentinel whose length field is not zero.
        broken = bytearray(raw)
        broken[68:72] = (4).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), schema)
        self.assertEqual(caught.exception.reason, "SENTINEL_LENGTH_INVALID")
        # A parameter length that is not a multiple of 4 violates the stated padding law.
        broken = bytearray(raw)
        broken[16:20] = (3).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), schema)
        self.assertEqual(caught.exception.reason, "PID_LENGTH_LAW_VIOLATED")
        # A must-understand pid is refused, never quietly discarded: the pid high octet is 13.
        broken = bytearray(raw)
        broken[13] |= 0x80
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), schema)
        self.assertEqual(caught.exception.reason, "MUST_UNDERSTAND_UNSUPPORTED")
        # A parameter whose own value region does not match the member it declares: pid 1 is a
        # uint8 that needs one value octet plus three pad, so a length of 8 is a lie.
        broken = bytearray(raw)
        broken[16:20] = (8).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), schema)
        self.assertEqual(caught.exception.reason, "PARAM_LENGTH_MISMATCH")
        # An extended member id the reader cannot resolve is preserved as unknown, not guessed:
        # rewrite pid 1 into the long form so the value is kept, never attributed to `flags`.
        probe = cdr.make_type(
            "MixedProbe", [{"name": name, "type": mtype, "pid": index + 1, "optional": True}
                           for index, (name, mtype) in enumerate(MIXED_MEMBERS)],
            extensibility="MUTABLE", style="parameterized")
        broken = bytearray(raw)
        broken[12:16] = (cdr.PID_EXTENDED_MEMBER_ID_FIRST).to_bytes(4, "little")
        sample = cdr.decode(bytes(broken), probe)
        self.assertEqual(sample["unknown_members"][0]["pid"], cdr.PID_EXTENDED_MEMBER_ID_FIRST)
        self.assertTrue(sample["unknown_members"][0]["long_member_id"])
        self.assertEqual(sample["unknown_members"][0]["raw_hex"], "5a000000")
        self.assertEqual(sample["loss_policy"], "UNKNOWN_PRESERVED")
        self.assertNotIn("flags", sample["values"])


class ExtensibilityLossPolicy(unittest.TestCase):
    """APPENDABLE skips and preserves, MUTABLE keys on pids, TERMINAL and FINAL refuse."""

    def peer_bytes(self, extensibility):
        extra = [{"name": "extra", "type": "uint16", "pid": 20}]
        peer = mixed_parameterized(extensibility, extra=extra)
        return cdr.encode_parameterized(peer, {**MIXED_VALUES, "extra": 0x1234}, "little")

    def test_appendable_preserves_unknown_parameter(self):
        raw = self.peer_bytes("APPENDABLE")
        sample = cdr.decode(raw, mixed_parameterized("APPENDABLE"))
        self.assertEqual(sample["values"], MIXED_VALUES)
        self.assertEqual(sample["loss_policy"], "UNKNOWN_PRESERVED")
        self.assertEqual([u["pid"] for u in sample["unknown_members"]], [20])
        self.assertEqual(sample["unknown_members"][0]["raw_hex"], "3412 00 00".replace(" ", ""))

    def test_mutable_relies_on_pids_not_order(self):
        members = [{"name": name, "type": mtype, "pid": pid}
                   for (name, mtype), pid in zip(MIXED_MEMBERS, (7, 3, 11, 5))]
        peer = cdr.make_type("Shuffled", members, extensibility="MUTABLE", style="parameterized")
        local = cdr.make_type("Local", members, extensibility="MUTABLE", style="parameterized")
        raw = cdr.encode_parameterized(peer, MIXED_VALUES, "little")
        self.assertEqual(cdr.decode(raw, local)["values"], MIXED_VALUES)
        # The same octets read by a type that assigns different pids must not silently yield values.
        other = mixed_parameterized("MUTABLE")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(raw, other)
        self.assertEqual(caught.exception.reason, "MISSING_REQUIRED_MEMBER")

    def test_optional_member_may_be_omitted_only_when_declared(self):
        members = [{"name": "flags", "type": "uint8", "pid": 1},
                   {"name": "spare", "type": "uint16", "pid": 2, "optional": True}]
        schema = cdr.make_type("Opt", members, extensibility="MUTABLE", style="parameterized")
        raw = cdr.encode_parameterized(schema, {"flags": 3}, "little")
        self.assertEqual(cdr.decode(raw, schema)["values"], {"flags": 3})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_parameterized(cdr.make_type(
                "Req", [{"name": "flags", "type": "uint8", "pid": 1},
                        {"name": "spare", "type": "uint16", "pid": 2}],
                extensibility="MUTABLE", style="parameterized"), {"flags": 3})
        self.assertEqual(caught.exception.reason, "MEMBER_OMITTED")

    def test_terminal_and_final_refuse_additive_members(self):
        raw = self.peer_bytes("TERMINAL")
        for extensibility, reason in (("TERMINAL", "UNKNOWN_MEMBER_REFUSED"),
                                      ("FINAL", "ADDITIVE_REFUSED")):
            with self.subTest(extensibility=extensibility):
                with self.assertRaises(cdr.XcdrRefusal) as caught:
                    cdr.decode(raw, mixed_parameterized(extensibility))
                self.assertEqual(caught.exception.reason, reason)
                self.assertIn("only APPENDABLE and MUTABLE types may skip", caught.exception.detail)

    def test_plain_appendable_preserves_additive_tail(self):
        peer = cdr.make_type("Tail", MIXED_MEMBERS + (("spare", "uint16"),),
                             extensibility="APPENDABLE", style="plain")
        local = mixed_plain("APPENDABLE")
        raw = cdr.encode_plain(peer, {**MIXED_VALUES, "spare": 0x1234}, "little")
        # ECM header: options = EK | 5 -> `05 00 00 80`, region length 18 -> `12 00 00 00`,
        # then the four known members (16 octets) and the additive `34 12`.
        self.assertEqual(raw.hex(), "00000006" + "05000080" + "12000000"
                         + MIXED_PLAIN_LITTLE[8:] + "3412")
        sample = cdr.decode(raw, local)
        self.assertEqual(sample["values"], MIXED_VALUES)
        self.assertEqual(sample["unknown_tail_hex"], "3412")
        self.assertEqual(sample["loss_policy"], "UNKNOWN_PRESERVED")
        self.assertEqual(sample["ecm_header"], {"declared_members": 5, "declared_length": 18})
        for extensibility, reason in (("TERMINAL", "UNKNOWN_MEMBER_REFUSED"),
                                      ("FINAL", "ADDITIVE_REFUSED")):
            with self.subTest(extensibility=extensibility):
                with self.assertRaises(cdr.XcdrRefusal) as caught:
                    cdr.decode(raw, mixed_plain(extensibility))
                self.assertEqual(caught.exception.reason, reason)
                self.assertNotEqual(sample["loss_policy"], "NONE")

    def test_plain_final_refuses_a_missing_member(self):
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mixed_plain(), {"flags": 1, "speed": 2, "count": 3})
        self.assertEqual(caught.exception.reason, "MEMBER_OMITTED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mixed_plain(), {**MIXED_VALUES, "nope": 1})
        self.assertEqual(caught.exception.reason, "UNKNOWN_MEMBER")


class TypeAndValueRefusals(unittest.TestCase):
    """Every malformed input arrives as a typed refusal, not a stdlib exception."""

    def test_unwritten_types_refuse_naming_the_gap(self):
        for mtype in ("timestamp", "duration", "void", "float128", "int128"):
            with self.subTest(mtype=mtype):
                with self.assertRaises(cdr.XcdrRefusal) as caught:
                    cdr.encode_scalar(mtype, 1, "little")
                self.assertEqual(caught.exception.reason, "TYPE_UNSUPPORTED")
        for mtype in ("timestamp", "duration", "void"):
            with self.subTest(schema=mtype), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.make_type("Bad", [{"name": "m", "type": mtype, "pid": 1}],
                              extensibility="MUTABLE", style="parameterized")
            self.assertEqual(caught.exception.reason, "TYPE_UNSUPPORTED")

    def test_value_domain_refusals(self):
        for mtype, value, reason in (
                ("uint16", 70000, "RANGE_EXCEEDED"),
                ("uint16", -1, "RANGE_EXCEEDED"),
                ("int8", 200, "RANGE_EXCEEDED"),
                ("bool", 1, "VALUE_TYPE_INVALID"),
                ("uint8", True, "VALUE_TYPE_INVALID"),
                ("float32", float("nan"), "RANGE_NOT_FINITE"),
                ("float64", float("inf"), "RANGE_NOT_FINITE"),
                ("float16", 0.1, "PRECISION_LOSS_REFUSED"),
                ("string", b"bytes", "VALUE_TYPE_INVALID"),
                ("bytes", "text", "VALUE_TYPE_INVALID")):
            with self.subTest(mtype=mtype, value=value):
                with self.assertRaises(cdr.XcdrRefusal) as caught:
                    cdr.encode_scalar(mtype, value, "little")
                self.assertEqual(caught.exception.reason, reason)

    def test_non_canonical_bool_and_unterminated_string_refuse(self):
        schema = cdr.make_type("B", [{"name": "on", "type": "bool", "pid": 1}],
                               extensibility="MUTABLE", style="parameterized")
        raw = bytearray(cdr.encode_parameterized(schema, {"on": True}, "little"))
        raw[4 + 8 + 8] = 0x02
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(raw), schema)
        self.assertEqual(caught.exception.reason, "BOOL_NON_CANONICAL")
        text = cdr.make_type("T", [{"name": "s", "type": "string", "pid": 1}],
                             extensibility="MUTABLE", style="parameterized")
        good = cdr.encode_parameterized(text, {"s": "hi"}, "little")
        # Parameter region starts at 12: pid/eid 12:16, length 16:20, value 20:28 holding the
        # long count 3, `68 69` and the NUL terminator at 26, then one pad octet.
        self.assertEqual(good[20:28], bytes.fromhex("03000000" + "68690000"))
        broken = bytearray(good)
        broken[26] = 0x21
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), text)
        self.assertEqual(caught.exception.reason, "STRING_NOT_TERMINATED")
        broken = bytearray(good)
        broken[16:20] = (24).to_bytes(4, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes(broken), text)
        self.assertEqual(caught.exception.reason, "PARAM_TRUNCATED")

    def test_type_description_validation(self):
        for members, reason in (((), "MEMBER_BOUND"),
                                ([{"name": "a", "type": "uint8", "pid": 1},
                                  {"name": "a", "type": "uint8", "pid": 2}], "MEMBER_DUPLICATE"),
                                ([{"name": "a", "type": "uint8", "pid": 1},
                                  {"name": "b", "type": "uint8", "pid": 1}], "PID_DUPLICATE"),
                                ([{"name": "a", "type": "uint8", "bogus": 1}], "MEMBER_KEYS_INVALID"),
                                ([{"name": "a"}], "MEMBER_SHAPE_INVALID")):
            with self.subTest(members=members), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.make_type("V", members, extensibility="MUTABLE", style="parameterized")
            self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", MIXED_MEMBERS, extensibility="OPEN", style="plain")
        self.assertEqual(caught.exception.reason, "EXTENSIBILITY_UNKNOWN")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", MIXED_MEMBERS, extensibility="FINAL", style="json")
        self.assertEqual(caught.exception.reason, "STYLE_UNSUPPORTED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", [{"name": "a", "type": "uint8", "pid": 0x40001}],
                          extensibility="MUTABLE", style="parameterized")
        self.assertEqual(caught.exception.reason, "PID_RANGE_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", [{"name": "a", "type": "uint8", "pid": cdr.SENTINEL_PID + 0}],
                          extensibility="MUTABLE", style="parameterized")
        self.assertEqual(caught.exception.reason, "PID_RANGE_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", [{"name": "a", "type": "uint8", "pid": 0x10, "eid": 0}],
                          extensibility="MUTABLE", style="parameterized")
        self.assertEqual(caught.exception.reason, "PID_RESERVED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", [{"name": "a", "type": "uint8", "pid": 1, "eid": 2}],
                          extensibility="MUTABLE", style="parameterized")
        self.assertEqual(caught.exception.reason, "PID_SHAPE_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.make_type("V", [{"name": "a", "type": "uint8", "pid": 1}],
                          extensibility="FINAL", style="plain")
        self.assertEqual(caught.exception.reason, "PID_NOT_APPLICABLE")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(b"\x00\x00\x00\x06", {"schema": "other"})
        self.assertEqual(caught.exception.reason, "TYPE_DESCRIPTION_INVALID")

    def test_pad_and_ek_marker_parameters_are_recognised_not_data(self):
        schema = mixed_parameterized("MUTABLE")
        # The four data parameters (52 octets) plus a PID_PAD parameter (8 + 4) plus an EK marker
        # parameter (8 + 0) plus the sentinel (8) = 72 octets, six parameters.
        raw = bytes.fromhex("".join((
            "00000008", "06000080", "50000000",
            "0100000004000000 5a000000",
            "0200000004000000 e8030000",
            "0300000004000000 70110100",
            "0400000008000000 0100000000010000",
            "1000000004000000 00000000",
            "1300000000000000",
            "0000000000000000",
        )).replace(" ", ""))
        self.assertEqual(len(raw), 4 + 8 + 80)
        decoded = cdr.decode(raw, schema)
        self.assertEqual(decoded["values"], MIXED_VALUES)
        self.assertEqual(decoded["loss_policy"], "NONE")
        self.assertEqual(decoded["unknown_members"], [])

    def test_alignment_helper_refuses_unknown_widths(self):
        for align, reason in ((3, "ALIGN_UNSUPPORTED"), (0, "ALIGN_UNSUPPORTED"),
                              (16, "ALIGN_UNSUPPORTED")):
            with self.subTest(align=align), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.pad_count(4, align)
            self.assertEqual(caught.exception.reason, "ALIGN_UNSUPPORTED")
        self.assertEqual([cdr.pad_count(o, 8) for o in range(9)], [0, 7, 6, 5, 4, 3, 2, 1, 0])


class EditionSixBinding(unittest.TestCase):
    """The codec is keyed to the ledger row, read at call time, never restated from memory."""

    def test_row_fields_are_read_not_hardcoded(self):
        row = cdr.ledger_row()
        ledger = load_ledger()
        tracked = [r for r in ledger["rows"] if r["id"] == cdr.ROW_ID]
        self.assertEqual(len(tracked), 1)
        self.assertEqual(row["id"], "E6I-06-DDS-XTYPES")
        authority = catalogue_rows()[(row["target"], row["edition"], row["selector"])]
        schema = cdr.speed_type()
        self.assertEqual(schema["row"]["selector"], row["selector"])
        self.assertEqual(schema["row"]["selector"], authority["selector"])
        self.assertEqual(schema["row"]["member"], authority["member"])
        self.assertEqual(schema["row"]["datatype"], authority["datatype"])
        self.assertEqual(schema["row"]["unit"], authority["unit"])
        self.assertEqual(schema["row"]["meaning"], authority["meaning"])
        self.assertEqual(schema["row"]["loss"], ["unit"])
        self.assertEqual(schema["row"]["mandatory"], ["meaning"])
        self.assertEqual(schema["style"], "parameterized")
        self.assertEqual(schema["extensibility"], "MUTABLE")
        self.assertEqual([m["name"] for m in schema["members"]],
                         ["speed", "unit", "meaning", "quality", "datatype"])

    def test_authority_is_bound_and_reaches_the_real_ledger(self):
        # The codec holds no static simulation -> integration import, so the binding is the only
        # route to a row. Prove both halves: a stand-in is refused, and the bound authority is the
        # ledger module whose own row this test then reads independently.
        self.assertIs(cdr.ledger_authority(), ledger_module)
        class StandIn:
            load_ledger = staticmethod(lambda: {"rows": []})

        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.bind_ledger_authority(StandIn())
        self.assertEqual(caught.exception.reason, "AUTHORITY_CAPABILITY_ABSENT")
        saved = cdr.unbind_ledger_authority()
        self.addCleanup(cdr.bind_ledger_authority, saved)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.ledger_row()
        self.assertEqual(caught.exception.reason, "LEDGER_UNBOUND")
        self.assertIn("bind_ledger_authority", caught.exception.detail)
        cdr.bind_ledger_authority(ledger_module)
        self.assertEqual(cdr.ledger_row()["selector"], "Speed")

    def test_the_codec_module_imports_no_integration_or_other_lane_package(self):
        # Layering evidence, measured from the codec's own text: the Edition 6 authority arrives by
        # binding, so this lane adds no edge the generated register does not already document.
        source = inspect.getsource(cdr)
        static = re.findall(r"^\s*(?:from|import)\s+([a-zA-Z0-9_.]+)", source, re.M)
        self.assertEqual(sorted(static), ["__future__", "decimal", "math", "struct"])
        self.assertNotIn("engineering.integration.oaif.edition6_interop_ledger", static)
        for module in static:
            self.assertFalse(module.startswith("engineering."),
                             f"undeclared layering edge: {module}")

    def test_meaning_unit_type_quality_survive_round_trip(self):
        projected = cdr.project_speed(1000)
        reconciliation = cdr.reconcile_speed(projected)
        self.assertEqual(reconciliation["survived"], {"meaning": True, "quality": True,
                                                      "datatype": True, "unit": True, "value": True})
        self.assertEqual(reconciliation["carried_attributes"],
                         ["datatype", "meaning", "quality", "unit"])
        self.assertEqual(reconciliation["sample"]["values"]["speed"], 1000)
        # The row declares the unit lost, so the codec must say which channel carried it.
        self.assertEqual(projected["declared_loss"], ["unit"])
        self.assertEqual(projected["unit_channel"], cdr.UNIT_CHANNEL)
        self.assertEqual(reconciliation["row_declared_loss"], ["unit"])
        self.assertIn("OUT_OF_BAND", reconciliation["unit_note"])
        self.assertEqual(reconciliation["scope"], "ZARC_READER_VS_ZARC_WRITER_NOT_TARGET_INTERCHANGE")
        self.assertEqual(reconciliation["acceptance"], "NOT RUN")

    def test_value_and_type_survive_both_endian_and_both_widths(self):
        authority = catalogue_rows()[("DDS-XTypes", "1.3", "Speed")]
        self.assertEqual(authority["datatype"], "uint16")
        for endianness in ("little", "big"):
            for value in (0, 65535, 4660):
                with self.subTest(endianness=endianness, value=value):
                    projected = cdr.project_speed(value, endianness=endianness)
                    reconciliation = cdr.reconcile_speed(projected)
                    self.assertEqual(reconciliation["sample"]["values"]["speed"], value)
                    self.assertTrue(reconciliation["survived"]["datatype"])
                    self.assertEqual(reconciliation["sample"]["endianness"], endianness)

    def test_overflow_and_quality_refusals(self):
        for value, reason in ((65536, "RANGE_EXCEEDED"), (-1, "RANGE_EXCEEDED"),
                              (1.5, "VALUE_TYPE_INVALID"), (True, "VALUE_TYPE_INVALID")):
            with self.subTest(value=value), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.project_speed(value)
            self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.project_speed(1, quality="fresh")
        self.assertEqual(caught.exception.reason, "QUALITY_UNDECLARED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.project_speed(1, quality="stale")
        self.assertEqual(caught.exception.reason, "QUALITY_PROMOTION_REFUSED")
        # An acknowledged degraded state is carried verbatim and never promoted.
        carried = cdr.reconcile_speed(cdr.project_speed(1, quality="stale", degraded_ack="stale"))
        self.assertEqual(carried["sample"]["values"]["quality"], "stale")
        self.assertTrue(carried["survived"]["quality"])

    def test_ledger_type_refusal_is_surfaced_not_bypassed(self):
        for datatype, ledger_token in (("uint128", "TYPE_UNSUPPORTED"),
                                       ("@ZarcSpeedType", "TYPE_UNRESOLVED"),
                                       ("", "TYPE_NAME_INVALID"),
                                       (None, "TYPE_NAME_INVALID")):
            with self.subTest(datatype=datatype):
                with self.assertRaises(cdr.XcdrRefusal) as caught:
                    cdr.resolved_primitive(datatype)
                self.assertEqual(caught.exception.reason, "LEDGER_TYPE_REFUSED")
                self.assertEqual(caught.exception.ledger_reason, ledger_token)
        self.assertEqual(cdr.resolved_primitive("uint16"), "uint16")
        self.assertEqual(cdr.resolved_primitive("float32"), "float32")

    def test_unit_law_follows_the_ledger(self):
        row = cdr.ledger_row()
        self.assertEqual(row["unit"], "1")
        self.assertEqual(cdr.unit_factor("1", "1"), Decimal(1))
        self.assertEqual(cdr.unit_factor("km/h", "m/s"), Decimal(5) / Decimal(18))
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.unit_factor("1", "m/s")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_UNSUPPORTED")
        self.assertEqual(caught.exception.ledger_reason, "CONVERSION_UNSUPPORTED")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.unit_factor("km/h", "mph")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_UNSUPPORTED")

    def test_admission_verdict_is_carried_by_every_projection(self):
        verdict = cdr.admission_verdict()
        self.assertIn(verdict["status"], ("ADMITTED", "REFUSED"))
        if verdict["status"] == "REFUSED":
            self.assertTrue(verdict["reason"])
            self.assertIsInstance(InteropRefusal("X", "y"), ValueError)
            self.assertEqual(verdict["row_tier"], cdr.ledger_row()["evidence_tier"])
            self.assertIsNone(verdict["admitted_row_id"])
        else:
            # Admitting the projection row must not re-grade the authority row it was decided beside.
            # Re-pinned 2026-12-30 (interoperability wave A): the equality this test used to assert held
            # only because the pinned row was the sole row for the tuple, so the refused branch was the
            # only one that ever ran. Both rows are now pinned separately.
            pinned = cdr.ledger_row()
            admitted = next(row for row in cdr.ledger_authority().load_ledger()["rows"]
                            if row["id"] == verdict["admitted_row_id"])
            self.assertEqual(verdict["admitted_row_id"], "E6I-S-DDS-XTYPES-FWD")
            self.assertEqual(verdict["row_tier"], admitted["evidence_tier"])
            self.assertEqual(admitted["evidence_tier"], "SYNTHETIC_EXCHANGE")
            self.assertEqual(verdict["authority_row_id"], pinned["id"])
            self.assertEqual(verdict["authority_tier"], pinned["evidence_tier"])
            self.assertEqual(verdict["authority_tier"], "DECLARATION",
                             "the catalogue authority for this tuple stopped saying DECLARATION")
            self.assertEqual(verdict["authority_binding_surface"], pinned["binding_surface"])
            self.assertEqual((admitted["target"], admitted["edition"], admitted["selector"]),
                             (pinned["target"], pinned["edition"], pinned["selector"]),
                             "the admitted row is not the same tuple as the pinned authority")
        projected = cdr.project_speed(7)
        self.assertEqual(projected["ledger_admission"], verdict)
        self.assertEqual(projected["scope"], "ZARC_XCDR2_ARTIFACT_NOT_A_DDS_SAMPLE")
        self.assertEqual(projected["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(projected["row_id"], "E6I-06-DDS-XTYPES")
        self.assertEqual(projected["conversion_factor"], "1")
        self.assertTrue(bytes.fromhex(projected["hex"]) == projected["bytes"])
        self.assertEqual(projected["size_octets"], len(projected["bytes"]))

    def test_projection_refuses_a_disagreeing_type_name(self):
        # The row's datatype is uint16; a wider value must not be quietly truncated.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.project_speed(2**16)
        self.assertEqual(caught.exception.reason, "RANGE_EXCEEDED")
        self.assertIn("uint16", caught.exception.detail)


class ServiceNativeFrameInterop(unittest.TestCase):
    """Where the existing ``service_native``/``service_ipc`` framing genuinely meets XCDR2.

    Measured, not assumed: ``service_native`` writes no CDR of its own. Its DDS leg hands a JSON
    string to an external ``cyclonedds`` ``IdlStruct`` (``src/engineering/simulation/service_native.py:54``),
    and the only in-tree framing is ``service_ipc.encode`` -- an ``octet4`` big-endian payload
    length with no encapsulation kind at all. So the representations do NOT overlap at the header,
    and these tests say exactly which part diverges rather than claiming an interchange.
    """

    def test_service_ipc_frame_is_not_an_encapsulation_header(self):
        frame = ipc.encode({"wire": 1, "op": "hello"})
        self.assertEqual(frame[:4], (23).to_bytes(4, "big"))
        self.assertEqual(int.from_bytes(frame[:4], "big"), len(frame) - 4)
        # Those first four octets read as options 0x0000 + kind 0x0017, which is no kind at all.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.open_encap(frame)
        self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNKNOWN")
        schema = cdr.make_type("Carry", [{"name": "payload", "type": "bytes", "pid": 1}],
                               extensibility="MUTABLE", style="parameterized")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(frame, schema)
        self.assertEqual(caught.exception.reason, "ENCAP_KIND_UNKNOWN")

    def test_short_service_ipc_frame_collides_with_a_kind_octet_and_still_refuses(self):
        # A 6-octet payload yields the octet4 `00 00 00 06`, which IS a real XCDR2 kind. This is the
        # precise divergence: the two surfaces share the first four octet positions and mean
        # different things by them, so a length-prefixed frame can look like a CDR header. ZARC's
        # reader survives it because the DHeader and member region that follow are not JSON.
        frame = ipc.encode({"a": 10})
        self.assertEqual(len(frame) - 4, 8)
        opened = None
        schema = cdr.make_type("Carry", [{"name": "payload", "type": "bytes", "pid": 1}],
                               extensibility="MUTABLE", style="parameterized")
        try:
            opened = cdr.open_encap(frame)
        except cdr.XcdrRefusal as exc:
            self.fail("unexpected refusal: " + exc.reason)
        self.assertEqual((opened["style"], opened["endianness"]), ("parameterized", "little"))
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(frame, schema)
        self.assertIn(caught.exception.reason, ("MUST_UNDERSTAND_UNSUPPORTED", "LENGTH_OVERSIZE",
                                                "TRAILING_TRUNCATED", "PID_LENGTH_LAW_VIOLATED",
                                                "DHEADER_OPTIONS_UNKNOWN"))

    def test_xcdr2_sample_carries_service_ipc_payload_and_back(self):
        request = {"wire": 1, "op": "discover"}
        body = ipc.encode(request)[4:]
        schema = cdr.make_type("Carry", [{"name": "payload", "type": "bytes", "pid": 1}],
                               extensibility="MUTABLE", style="parameterized")
        sample = cdr.decode(cdr.encode_parameterized(schema, {"payload": body}, "little"), schema)
        self.assertEqual(sample["values"]["payload"], body)
        self.assertEqual(ipc.decode(sample["values"]["payload"]), request)

    def test_service_ipc_frame_carries_xcdr2_sample_byte_for_byte(self):
        schema = cdr.speed_type()
        payload = cdr.project_speed(4660)["bytes"]
        frame = ipc.encode({"cdr_hex": payload.hex()})
        inner = ipc.decode(frame[4:])["cdr_hex"]
        self.assertEqual(bytes.fromhex(inner), payload)
        recovered = cdr.decode(bytes.fromhex(inner), schema)
        self.assertEqual(recovered["values"]["speed"], 4660)

    def test_plain_style_frame_is_not_swapped_in_for_parameterized(self):
        plain = cdr.encode_plain(mixed_plain(), MIXED_VALUES, "little")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(plain, mixed_parameterized("MUTABLE"))
        self.assertEqual(caught.exception.reason, "STYLE_MISMATCH")


class AuthorityStandIn:
    """A bound ledger authority whose answers are wrong on purpose.

    Only the named capability is replaced; everything else is delegated to the real
    :mod:`engineering.integration.oaif.edition6_interop_ledger`, so a refusal below proves the
    codec's own surfacing path rather than a hand-written exception.
    """

    def __init__(self, **behaviours):
        self._behaviours = behaviours
        self.InteropRefusal = ledger_module.InteropRefusal

    def __getattr__(self, name):
        behaviour = self._behaviours.get(name)
        if behaviour is not None:
            return behaviour
        return getattr(ledger_module, name)


def ecm_forged(sample, options=None, length=None):
    """The pinned plain APPENDABLE sample with its 8-octet ECM header rewritten by hand."""
    head = bytearray(sample)
    if options is not None:
        head[4:8] = options.to_bytes(4, "little")
    if length is not None:
        head[8:12] = length.to_bytes(4, "little")
    return bytes(head)


class ResidualRefusalCoverage(unittest.TestCase):
    """Refusal classes the pinned vectors above did not reach: guards, ECM header, authority errors.

    Each case asserts the codec's own token, so the refusal surface is executable rather than prose.
    Two emitted classes are deliberately absent here: ``MEMBER_COUNT_OVERFLOW`` and
    ``LENGTH_OVERFLOW`` guard the 28-bit DHeader fields and need a parameter region above 268
    million octets, which :data:`engineering.simulation.oaif6_xcdr_codec.MAX_INPUT` makes
    unreachable through any call this test can make. They are recorded as defensive-only branches,
    not skipped.
    """

    def test_encapsulation_options_argument_guard(self):
        for options in (-1, 0x10000, "0", True):
            with self.subTest(options=options), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.encap_header(0x0006, options)
            self.assertEqual(caught.exception.reason, "ENCAP_OPTIONS_INVALID")

    def test_encode_argument_shape_guards(self):
        schema = mixed_parameterized("MUTABLE")
        for values in (None, [("speed", 1)], "speed", MIXED_VALUES["speed"]):
            with self.subTest(values=values), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.encode_parameterized(schema, values, "little")
            self.assertEqual(caught.exception.reason, "VALUE_SHAPE_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_plain(mixed_plain(), ["flags"], "little")
        self.assertEqual(caught.exception.reason, "VALUE_SHAPE_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_parameterized(schema, MIXED_VALUES, "little", ek="yes")
        self.assertEqual(caught.exception.reason, "EK_FLAG_INVALID")

    def test_string_member_encode_guard(self):
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.encode_scalar("string", "hi\x00there", "little")
        self.assertEqual(caught.exception.reason, "STRING_HAS_NUL")
        self.assertEqual(cdr.encode_scalar("string", "hi", "little"),
                         bytes.fromhex("03000000") + b"hi\x00")

    def test_decoder_refuses_bad_count_and_bad_utf8(self):
        schema = cdr.make_type("S", (("s", "string"),), extensibility="FINAL", style="plain")
        # Encapsulation, then the octet4 count `03 00 00 00`, then two non-UTF-8 octets plus the NUL.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(bytes.fromhex("00000006" + "03000000" + "fffe00"), schema)
        self.assertEqual(caught.exception.reason, "STRING_NOT_UTF8")
        for count in (0, 0xFFFFFFFF, 0x20000):
            forged = bytes.fromhex("00000006") + count.to_bytes(4, "little") + bytes(8)
            with self.subTest(count=count), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.decode(forged, schema)
            self.assertEqual(caught.exception.reason, "LENGTH_INVALID")

    def test_plain_appendable_ecm_header_refusals(self):
        schema = mixed_plain("APPENDABLE")
        real = cdr.encode_plain(schema, MIXED_VALUES, "little")
        self.assertEqual(len(real), 28)
        self.assertEqual(real[4:8], (0x80000004).to_bytes(4, "little"))
        self.assertEqual(real[8:12], (16).to_bytes(4, "little"))
        cases = (
            (real[:8], "ECM_HEADER_TRUNCATED"),
            (ecm_forged(real, options=0x00000004), "ECM_HEADER_INVALID"),
            (ecm_forged(real, options=0x40000004), "MUST_UNDERSTAND_UNSUPPORTED"),
            (ecm_forged(real, length=0x0FFFFFFF), "LENGTH_OVERSIZE"),
            (ecm_forged(real, length=20), "TRAILING_TRUNCATED"),
            (ecm_forged(real, length=12), "TRAILING_DATA"),
            (ecm_forged(real, options=0x80000003), "MEMBER_COUNT_SHORT"),
            (ecm_forged(real, options=0x80000005), "ADDITIVE_TAIL_UNPARSEABLE"))
        for raw, reason in cases:
            with self.subTest(reason=reason, size=len(raw)), self.assertRaises(cdr.XcdrRefusal) as caught:
                cdr.decode(raw, schema)
            self.assertEqual(caught.exception.reason, reason)
        # A mid-member cut whose declared region length is kept honest: the header passes and the
        # member read is what refuses, which is the case a self-consistent encoder would hide.
        sliced = ecm_forged(real[:4 + 8 + 3], options=0x80000004, length=3)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(sliced, schema)
        self.assertEqual(caught.exception.reason, "MEMBER_TRUNCATED")
        # A cut that leaves the declared region longer than the buffer is a region-level refusal.
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.decode(real[:4 + 8 + 3], schema)
        self.assertEqual(caught.exception.reason, "TRAILING_TRUNCATED")

    def test_ledger_read_refusals_are_surfaced(self):
        def refuse_load():
            raise ledger_module.InteropRefusal("LEDGER_ABSENT", "the ledger file is not readable")

        self._rebind(load_ledger=refuse_load)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.ledger_row()
        self.assertEqual(caught.exception.reason, "LEDGER_UNAVAILABLE")
        self.assertEqual(caught.exception.ledger_reason, "LEDGER_ABSENT")
        self._rebind(load_ledger=lambda: {"rows": []})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.ledger_row()
        self.assertEqual(caught.exception.reason, "LEDGER_ROW_UNRESOLVED")

    def test_corpus_refusals_are_surfaced(self):
        row = cdr.ledger_row()

        def refuse_rows():
            raise ledger_module.InteropRefusal("CORPUS_ABSENT", "the pinned corpus is not readable")

        def refuse_mandatory(authority, where):
            raise ledger_module.InteropRefusal("MANDATORY_DROPPED", "meaning is not preserved")

        self._rebind(catalogue_rows=lambda: {})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.authority_row(row)
        self.assertEqual(caught.exception.reason, "MAPPING_ROW_ABSENT")
        self._rebind(catalogue_rows=refuse_rows)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.authority_row(row)
        self.assertEqual(caught.exception.reason, "CORPUS_UNREADABLE")
        self._rebind(assert_no_mandatory_loss=refuse_mandatory)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.authority_row(row)
        self.assertEqual(caught.exception.reason, "MANDATORY_LOSS")

    def test_projection_guards_against_a_disagreeing_authority(self):
        key = ("DDS-XTypes", "1.3", "Speed")
        disagree = dict(ledger_module.catalogue_rows()[key], unit="km/h")
        self._rebind(catalogue_rows=lambda: {key: disagree})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.speed_type()
        self.assertEqual(caught.exception.reason, "ROW_DISAGREES_WITH_CORPUS")
        self._rebind(resolve_named_type=lambda scope, name, *, where=None: {"primitive": "float64"})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.speed_type()
        self.assertEqual(caught.exception.reason, "TYPE_NOT_PRESERVED")
        self._rebind(resolve_named_type=lambda scope, name, *, where=None: {"primitive": None})
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.resolved_primitive("uint16")
        self.assertEqual(caught.exception.reason, "TYPE_NAMED_UNSUPPORTED")
        self.assertEqual(caught.exception.ledger_reason, "TYPE_NAMED")
        self._rebind(conversion_factor=lambda from_unit, to_unit: 1.0)
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.unit_factor("1", "1")
        self.assertEqual(caught.exception.reason, "UNIT_CONVERSION_INVALID")
        with self.assertRaises(cdr.XcdrRefusal) as caught:
            cdr.reconcile_speed({"schema": "something-else"})
        self.assertEqual(caught.exception.reason, "PROJECTION_SHAPE_INVALID")

    def _rebind(self, **behaviours):
        saved = cdr.unbind_ledger_authority()
        self.addCleanup(cdr.bind_ledger_authority, saved)
        cdr.bind_ledger_authority(AuthorityStandIn(**behaviours))


if __name__ == "__main__":
    unittest.main()
