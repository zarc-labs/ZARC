# SPDX-License-Identifier: Apache-2.0
"""Executes ZARC's MDF 4.x subset against real bytes on disk and against the Edition 6 tuple.

Every byte expectation below is computed by hand in the test, not by calling the writer, so the
codec is pinned rather than self-consistent. Nothing here opens a socket or runs ASAM tooling: the
only reader of these bytes is ZARC's own reader, which is exactly why the evidence tier of the
binding stays at a synthetic exchange.

The subset is two modules since the size census: :mod:`engineering.simulation.oaif6_mdf_record_data`
holds the record data layer (channel spec, sample law, bit layout, record codec, refusal surface)
and :mod:`engineering.simulation.oaif6_mdf_records` holds the block chain, the reader and the
Edition 6 binding. Names are imported from where they now live; ``mdf.`` and ``mdfdata.`` attribute
accesses reach the private block-shape tables on their own side of the seam.
"""
from __future__ import annotations

import builtins
import datetime
import hashlib
import io
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.integration.oaif import edition6_interop_ledger as ledger
from engineering.simulation.oaif6_mdf_records import (
    CC_SIZE, CG_SIZE, CN_SIZE, DG_SIZE, HEADER_SIZE, ID_SIZE, MAX_BYTES, SUPPORTED_VERSIONS,
    bind_edition6_channel, edition6_tuple, plan_document, read_file, serialize_document,
    write_edition6_file, write_file,
)
from engineering.simulation.oaif6_mdf_record_data import (
    DTYPE_BOOL, DTYPE_DOUBLE, DTYPE_FLOAT, DTYPE_INT, DTYPE_TEXT, DTYPE_UINT, LAW_AFFINE,
    LAW_IDENTITY, MDFRefusal, channel_spec, pack_record, physical_value, raw_for_physical,
    unpack_record,
)
from engineering.simulation import oaif6_mdf_records as mdf
from engineering.simulation import oaif6_mdf_record_data as mdfdata

#: uint16 0x1234 little-endian at bit 0 is the bytes 34 12, big-endian is 12 34.
UINT16_LITTLE = b"\x34\x12"
UINT16_BIG = b"\x12\x34"

#: The record bit layout for the seven-channel document, worked out by hand: multi-byte fields start
#: on a byte boundary, a 1-bit boolean may sit anywhere, and the affine int16 follows the uint16.
HAND_LAYOUT = {"Speed": (0, 16), "Torque": (16, 16), "Temp": (32, 32), "Batt": (64, 64),
               "Key": (128, 8), "Alive": (136, 1), "Mode": (144, 32)}


class BlockShapeTests(unittest.TestCase):
    def test_documented_block_sizes_match_the_serializers(self):
        self.assertEqual(ID_SIZE, 64)
        self.assertEqual(HEADER_SIZE, 32)
        self.assertEqual(DG_SIZE, 64)
        self.assertEqual(CG_SIZE, 72)
        self.assertEqual(struct.calcsize(mdf._CN_FORMAT), CN_SIZE)
        self.assertEqual(struct.calcsize(mdf._CC_FORMAT), CC_SIZE)
        self.assertEqual(struct.calcsize(mdf._CG_FORMAT), 44)
        self.assertEqual(struct.calcsize(mdf._DG_FORMAT), 44)
        self.assertEqual(struct.calcsize(mdf._HEADER_FORMAT), HEADER_SIZE)

    def test_version_subset_is_a_single_validated_release(self):
        self.assertEqual(SUPPORTED_VERSIONS, ("4.20",))

    def test_channel_fields_sit_where_the_docstring_says(self):
        spec = channel_spec("Speed", DTYPE_UINT, 16, [4], unit="1")
        spec["bit_offset"] = 0
        block = mdf._cn_block(spec, next_addr=0, tx_addr=0, cc_addr=0, flags=0)
        self.assertEqual(len(block), CN_SIZE)
        self.assertEqual(struct.unpack_from("<H", block, 2)[0], mdf.TAG_CN)
        self.assertEqual(block[52:57], b"Speed")
        self.assertEqual(struct.unpack_from("<64s", block, 148)[0].rstrip(b"\x00"), b"1")
        self.assertEqual(struct.unpack_from("<H", block, 216)[0], 16)
        self.assertEqual(block[219], DTYPE_UINT)
        # The seam is one codec, not two: the block emitter builds from the data half's own
        # channel-spec function and the data half's own refusal type.
        self.assertIs(mdf.channel_spec, mdfdata.channel_spec)
        self.assertIs(mdf.MDFRefusal, mdfdata.MDFRefusal)
        self.assertTrue(mdfdata.pack_record.__module__.endswith("oaif6_mdf_record_data"))
        self.assertTrue(mdf.serialize_document.__module__.endswith("oaif6_mdf_records"))


class PackTests(unittest.TestCase):
    def test_unsigned_integers_at_every_width(self):
        rows = [(8, 0x5A, b"\x5a"), (16, 0x1234, b"\x34\x12"),
                (32, 0x1369A100, b"\x00\xa1\x69\x13"),
                (64, 0x0102030405060708, b"\x08\x07\x06\x05\x04\x03\x02\x01")]
        for bits, value, expected in rows:
            spec = channel_spec("U", DTYPE_UINT, bits, [value])
            spec["bit_offset"] = 0
            packed = pack_record([spec], 0, bits // 8)
            self.assertEqual(packed, expected, f"uint{bits}")
            self.assertEqual(unpack_record(packed, [spec], bits // 8)["U"], value)

    def test_signed_integer_is_twos_complement(self):
        spec = channel_spec("S", DTYPE_INT, 16, [-3])
        spec["bit_offset"] = 0
        packed = pack_record([spec], 0, 2)
        self.assertEqual(packed, b"\xfd\xff")
        self.assertEqual(unpack_record(packed, [spec], 2)["S"], -3)
        self.assertEqual(pack_record([channel_spec("M", DTYPE_INT, 8, [-128])], 0, 1), b"\x80")

    def test_big_endian_places_the_most_significant_byte_first(self):
        spec = channel_spec("B", DTYPE_UINT, 16, [0x1234], byte_order=mdfdata.BYTE_ORDER_BIG)
        spec["bit_offset"] = 0
        self.assertEqual(pack_record([spec], 0, 2), UINT16_BIG)
        self.assertNotEqual(pack_record([spec], 0, 2), UINT16_LITTLE)
        self.assertEqual(unpack_record(UINT16_BIG, [spec], 2)["B"], 0x1234)

    def test_float_storage_bits_are_hand_computed(self):
        spec = channel_spec("F", DTYPE_FLOAT, 32, [3.5])
        spec["bit_offset"] = 0
        self.assertEqual(pack_record([spec], 0, 4), struct.pack("<f", 3.5))
        self.assertEqual(unpack_record(struct.pack("<f", 3.5), [spec], 4)["F"], 3.5)
        dbl = channel_spec("D", DTYPE_DOUBLE, 64, [-2.25])
        dbl["bit_offset"] = 0
        self.assertEqual(pack_record([dbl], 0, 8), struct.pack("<d", -2.25))
        self.assertEqual(unpack_record(struct.pack("<d", -2.25), [dbl], 8)["D"], -2.25)

    def test_boolean_occupies_the_named_bit_only(self):
        spec = channel_spec("Flag", DTYPE_BOOL, 1, [True])
        spec["bit_offset"] = 3
        self.assertEqual(pack_record([spec], 0, 1), b"\x08")
        self.assertEqual(unpack_record(b"\x08", [spec], 1)["Flag"], True)
        off = channel_spec("Off", DTYPE_BOOL, 1, [False])
        off["bit_offset"] = 7
        self.assertEqual(pack_record([off], 0, 1), b"\x00")

    def test_fixed_length_text_is_ascii_padded_with_nuls(self):
        spec = channel_spec("T", DTYPE_TEXT, 64, ["ab"])
        spec["bit_offset"] = 0
        self.assertEqual(pack_record([spec], 0, 8), b"ab\x00\x00\x00\x00\x00\x00")
        self.assertEqual(unpack_record(b"ab\x00\x00\x00\x00\x00\x00", [spec], 8)["T"], "ab")

    def test_packed_bit_fields_share_one_byte_without_overlap(self):
        low = channel_spec("Lo", DTYPE_UINT, 3, [5])
        low["bit_offset"] = 0
        high = channel_spec("Hi", DTYPE_UINT, 5, [0x11])
        high["bit_offset"] = 3
        self.assertEqual(pack_record([low, high], 0, 1), b"\x8d")
        decoded = unpack_record(b"\x8d", [low, high], 1)
        self.assertEqual((decoded["Lo"], decoded["Hi"]), (5, 0x11))


class RoundTripTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.clock = datetime.datetime(2026, 12, 30, 7, 42, 9)
        self.channels = [
            channel_spec("Speed", DTYPE_UINT, 16, [0, 1, 255, 65535], unit="1"),
            channel_spec("Torque", DTYPE_INT, 16, [-32768, -1, 0, 4], unit="Nm",
                         law=LAW_AFFINE, offset=-1024.0, factor=0.5),
            channel_spec("Temp", DTYPE_FLOAT, 32, [0.0, 20.5, -3.25, 100.0], unit="degC"),
            channel_spec("Batt", DTYPE_DOUBLE, 64, [12.75, 14.4, 0.5, -1.0], unit="V"),
            channel_spec("Key", DTYPE_UINT, 8, [104, 101, 108, 111], unit="1"),
            channel_spec("Alive", DTYPE_BOOL, 1, [True, False, True, True], unit="1"),
            channel_spec("Mode", DTYPE_TEXT, 32, ["idle", "run", "run", "stop"], unit="1"),
        ]

    def test_round_trip_preserves_metadata_and_raw_values(self):
        path = self.dir / "loop.mf4"
        manifest = write_file(path, [dict(c) for c in self.channels], clock=self.clock)
        self.assertTrue(path.is_file())
        self.assertGreater(manifest["byte_length"], ID_SIZE)
        self.assertEqual(path.stat().st_size, manifest["byte_length"])
        with path.open("rb") as stream:
            self.assertEqual(stream.read(8), mdf.FILE_MAGIC)
        read = read_file(path)
        self.assertEqual(read["mdf_version"], "4.20")
        self.assertEqual(read["date"], "20261230")
        self.assertEqual(read["time"], "07:42:09")
        self.assertEqual(read["program_id"], "ZARC OAIF6 MDF/1")
        self.assertEqual(read["records"], 4)
        self.assertEqual([c["name"] for c in read["channels"]],
                         [c["name"] for c in self.channels])
        for expected, got in zip(self.channels, read["channels"]):
            self.assertEqual(got["dtype"], expected["dtype"], expected["name"])
            self.assertEqual(got["bit_count"], expected["bit_count"], expected["name"])
            self.assertEqual(got["unit"], expected["unit"], expected["name"])
            self.assertEqual(got["long_name"], expected["long_name"], expected["name"])
            self.assertEqual(got["description"], expected["description"], expected["name"])
            self.assertEqual((got["bit_offset"], got["bit_count"]),
                             HAND_LAYOUT[expected["name"]], expected["name"])
            self.assertEqual(got["law"], expected["law"], expected["name"])
            self.assertEqual(got["raw_values"], expected["values"], expected["name"])

    def test_round_trip_recomputes_physical_values_through_the_law(self):
        path = self.dir / "law.mf4"
        write_file(path, [dict(c) for c in self.channels])
        read = read_file(path)
        torque = next(c for c in read["channels"] if c["name"] == "Torque")
        self.assertEqual(torque["law_name"], "affine")
        self.assertEqual(torque["raw_values"], [-32768, -1, 0, 4])
        self.assertEqual(torque["physical_values"], [-17408.0, -1024.5, -1024.0, -1022.0])
        speed = next(c for c in read["channels"] if c["name"] == "Speed")
        self.assertEqual(speed["law_name"], "identity")
        self.assertEqual(speed["physical_values"], speed["raw_values"])

    def test_bit_layout_matches_the_hand_computed_table(self):
        copies = [dict(c, bit_offset=0) for c in self.channels]
        extent = mdfdata.assign_offsets(copies)
        self.assertEqual({c["name"]: (c["bit_offset"], c["bit_count"]) for c in copies}, HAND_LAYOUT)
        self.assertEqual(extent, 176)
        self.assertEqual((extent + 7) // 8, 22)

    def test_affine_round_trip_is_exact_for_dyadic_vectors(self):
        spec = channel_spec("Angle", DTYPE_INT, 32, [-4000, -7, 0, 7, 4000], unit="deg",
                            law=LAW_AFFINE, offset=-500.0, factor=0.125)
        self.assertEqual([physical_value(v, spec) for v in spec["values"]],
                         [-1000.0, -500.875, -500.0, -499.125, 0.0])
        for value in spec["values"]:
            self.assertEqual(raw_for_physical(physical_value(value, spec), spec), value)
        path = self.dir / "angle.mf4"
        write_file(path, [dict(spec)])
        got = read_file(path)["channels"][0]
        self.assertEqual(got["raw_values"], spec["values"])
        self.assertEqual(got["physical_values"], [physical_value(v, spec) for v in spec["values"]])
        self.assertEqual(got["offset"], -500.0)
        self.assertEqual(got["factor"], 0.125)

    def test_affine_inversion_refuses_a_physical_value_with_no_integer_preimage(self):
        spec = channel_spec("Angle", DTYPE_UINT, 16, [0, 2], unit="1",
                            law=LAW_AFFINE, offset=0.0, factor=0.5)
        self.assertEqual(raw_for_physical(1.5, spec), 3)
        with self.assertRaises(MDFRefusal) as caught:
            raw_for_physical(1.25, spec)
        self.assertEqual(caught.exception.reason, "PHYSICAL_NOT_REPRESENTABLE")

    def test_record_bytes_and_offsets_come_from_the_written_file(self):
        path = self.dir / "links.mf4"
        write_file(path, [dict(c) for c in self.channels])
        blob = path.read_bytes()
        read = read_file(path)
        # ID block links to the header, the header to the data group: both are byte counts, not guesses.
        self.assertEqual(struct.unpack_from("<H", blob, 40)[0], ID_SIZE)
        self.assertEqual(struct.unpack_from("<H", blob, ID_SIZE)[0], HEADER_SIZE)
        self.assertEqual(struct.unpack_from("<H", blob, ID_SIZE + 2)[0], mdf.TAG_HEADER)
        self.assertEqual(struct.unpack_from("<Q", blob, ID_SIZE + 4)[0], ID_SIZE + HEADER_SIZE)
        self.assertEqual(read["block_map"]["header"], ID_SIZE)
        self.assertEqual(read["block_map"]["dg"], ID_SIZE + HEADER_SIZE)
        self.assertEqual(read["block_map"]["cg"], ID_SIZE + HEADER_SIZE + DG_SIZE)
        self.assertEqual(read["block_map"]["data"] + read["records"]
                         * (read["record_bytes"] + read["record_id_bytes"]), len(blob))
        for entry in read["block_map"]["cn"]:
            self.assertEqual(struct.unpack_from("<H", blob, entry + 2)[0], mdf.TAG_CN)
        self.assertEqual(read["record_bytes"], 22)

    def test_truncating_the_data_block_refuses_as_sample_count_disagreement(self):
        path = self.dir / "short.mf4"
        write_file(path, [dict(c) for c in self.channels])
        blob = path.read_bytes()
        path.write_bytes(blob[:-1])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path)
        self.assertEqual(caught.exception.reason, "SAMPLE_COUNT_MISMATCH")

    def test_file_is_binary_not_json(self):
        path = self.dir / "real.mf4"
        write_file(path, [dict(c) for c in self.channels])
        blob = path.read_bytes()
        self.assertNotIn(b"\"schema\"", blob)
        self.assertIn(b"\x00\x00\x00\x00", blob)
        self.assertLessEqual(MAX_BYTES, 64 * 1024 * 1024)


class EditionSixBindingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_tuple_is_read_from_the_pinned_catalogue(self):
        row = edition6_tuple("ASAM MDF")
        self.assertEqual(row["target"], "ASAM MDF")
        self.assertEqual(row["edition"], "4.20")
        self.assertEqual(row["selector"], "Speed")
        self.assertEqual(row["member"], "stream")
        self.assertEqual(row["datatype"], "uint16")
        self.assertEqual(row["unit"], "1")
        self.assertEqual(row["meaning"], "sample")
        self.assertTrue(row["unit_is_placeholder"])
        self.assertEqual(row["row_id"], "E6I-16-ASAM-MDF")
        self.assertIn("clock", row["loss"])
        self.assertIn("meaning", row["mandatory"])
        self.assertEqual(row["direction"], "out")

    def test_tuple_survives_write_then_read(self):
        row = edition6_tuple("ASAM MDF")
        values = [0, 1, 42, 1000, 65535]
        path = self.dir / "e6.mf4"
        manifest = write_edition6_file(path, values)
        read = read_file(path, expected_unit=row["unit"], channel_name=row["selector"],
                         expect_law=LAW_IDENTITY)
        channel = read["channels"][0]
        self.assertEqual(read["mdf_version"], row["edition"])
        self.assertEqual(channel["name"], row["selector"])
        self.assertEqual(channel["unit"], row["unit"])
        self.assertEqual(channel["dtype"], DTYPE_UINT)
        self.assertEqual(channel["bit_count"], 16)
        self.assertEqual(channel["law"], LAW_IDENTITY)
        self.assertEqual(channel["raw_values"], values)
        # The tuple's member survives as real MDF text: the CN description field, re-read from TX.
        self.assertEqual(channel["description"], f"oaif6 member={row['member']}"[:31])
        self.assertEqual(manifest["channels"][0], row["selector"])
        self.assertEqual(manifest["mdf_version"], row["edition"])

    def test_placeholder_unit_is_reported_as_a_placeholder(self):
        row = edition6_tuple("ASAM MDF")
        self.assertEqual(row["unit"], "1")
        self.assertTrue(row["unit_convention"])
        self.assertNotIn(row["unit"], ("m/s", "km/h"))

    def test_bound_channel_carries_the_identity_law_only(self):
        row = edition6_tuple("ASAM MDF")
        spec = bind_edition6_channel([1, 2, 3], row)
        self.assertEqual(spec["law"], LAW_IDENTITY)
        self.assertEqual(spec["unit"], "1")
        self.assertEqual(spec["dtype"], DTYPE_UINT)
        with self.assertRaises(MDFRefusal) as caught:
            bind_edition6_channel([1, 2, 3], row, unit="m/s")
        self.assertEqual(caught.exception.reason, "UNIT_CONFLICT")

    def test_reader_refuses_a_unit_that_conflicts_with_the_tuple(self):
        row = edition6_tuple("ASAM MDF")
        path = self.dir / "conflict.mf4"
        write_file(path, [channel_spec("Speed", DTYPE_UINT, 16, [1, 2], unit="km/h")])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path, expected_unit=row["unit"], channel_name=row["selector"])
        self.assertEqual(caught.exception.reason, "UNIT_CONFLICT")

    def test_unknown_target_has_no_tuple(self):
        with self.assertRaises(MDFRefusal) as caught:
            edition6_tuple("No Such Target")
        self.assertEqual(caught.exception.reason, "TUPLE_UNRESOLVED")

    def test_governance_half_names_the_catalogue_row_of_a_shared_tuple(self):
        """The tuple now has two ledger rows, so the returned identity is a measured fact.

        ``E6I-S-ASAM-MDF-FWD`` was recorded against the same ("ASAM MDF", "4.20", "Speed") tuple on
        2026-12-30, which is what made the old tuple-only match return nothing. The declaration
        supplies the identity and the unit convention; the evidence row's tier is not this tuple's
        authority and must not leak in as ``row_id``.
        """
        rows = [r for r in ledger.load_ledger()["rows"] if r.get("target") == "ASAM MDF"]
        self.assertEqual(len(rows), 2, "the test assumes the two-row tuple it was written against")
        self.assertEqual({r["kind"] for r in rows}, {"catalogue", "scoped_subset"})
        row = edition6_tuple("ASAM MDF")
        self.assertEqual(row["governance_source"], "LEDGER")
        self.assertEqual(row["row_id"], "E6I-16-ASAM-MDF")
        self.assertEqual(row["evidence_tier"], "DECLARATION")
        self.assertEqual(row["binding_surface"], "FIXTURE_ONLY")
        self.assertTrue(row["external_owner"])
        self.assertNotIn("E6I-S-ASAM-MDF-FWD", row["row_id"])

    def test_two_catalogue_rows_refuse_instead_of_blanking_the_provenance(self):
        """A projection with no nameable authority is a refusal, not a silent empty field."""
        doubled = ledger.load_ledger()
        original = next(r for r in doubled["rows"] if r["id"] == "E6I-16-ASAM-MDF")
        clone = dict(original, id="E6I-16-ASAM-MDF-DUPLICATE")
        doubled["rows"].append(clone)
        with patch.object(ledger, "load_ledger", return_value=doubled):
            with self.assertRaises(MDFRefusal) as caught:
                edition6_tuple("ASAM MDF")
        self.assertEqual(caught.exception.reason, "TUPLE_AUTHORITY_AMBIGUOUS")
        self.assertIn("2", str(caught.exception))

    def test_no_catalogue_row_refuses_rather_than_inventing_one(self):
        stripped = ledger.load_ledger()
        stripped["rows"] = [r for r in stripped["rows"]
                           if not (r.get("target") == "ASAM MDF" and r.get("kind") == "catalogue")]
        with patch.object(ledger, "load_ledger", return_value=stripped):
            with self.assertRaises(MDFRefusal) as caught:
                edition6_tuple("ASAM MDF")
        self.assertEqual(caught.exception.reason, "TUPLE_AUTHORITY_AMBIGUOUS")

    def test_an_unreadable_ledger_is_labelled_not_mistaken_for_a_declaration(self):
        """Graceful degradation stays visible: the tuple still writes, and says where it came from."""
        with patch.object(ledger, "load_ledger",
                          side_effect=ledger.InteropRefusal("LEDGER_UNREADABLE", "digest pinned")):
            row = edition6_tuple("ASAM MDF")
        self.assertEqual(row["governance_source"], "LEDGER_UNREADABLE")
        self.assertEqual(row["row_id"], "")
        self.assertEqual(row["unit"], "1")
        self.assertTrue(row["unit_is_placeholder"])

    def test_a_name_filling_the_field_is_refused_because_the_reader_needs_a_terminator(self):
        """The writer's bound and the reader's requirement are one law, measured from both sides."""
        self.assertEqual(mdfdata.NAME_LIMIT, 32)
        fits = "S" * (mdfdata.NAME_LIMIT - 1)
        spec = channel_spec(fits, DTYPE_UINT, 16, [1, 2])
        path = self.dir / "boundary.mf4"
        write_file(path, [spec])
        read = read_file(path)
        self.assertEqual(read["channels"][0]["name"], fits)
        # The stored span is the name plus at least one NUL, which is what the reader insists on.
        blob = path.read_bytes()
        self.assertIn(fits.encode("ascii") + b"\x00", blob)
        self.assertNotIn(b"S" * mdfdata.NAME_LIMIT, blob)
        full = "S" * mdfdata.NAME_LIMIT
        with self.assertRaises(MDFRefusal) as caught:
            write_file(self.dir / "over.mf4", [channel_spec(full, DTYPE_UINT, 16, [1, 2])])
        self.assertEqual(caught.exception.reason, "NAME_INVALID")


class RefusalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "corrupt.mf4"
        write_file(self.path, [channel_spec("Speed", DTYPE_UINT, 16, [7, 8], unit="1"),
                              channel_spec("Temp", DTYPE_FLOAT, 32, [1.5, 2.5], unit="degC")])
        self.clean = self.path.read_bytes()

    def patch(self, at: int, raw: bytes) -> None:
        self.path.write_bytes(self.clean[:at] + raw + self.clean[at + len(raw):])

    def assert_refusal(self, reason: str, **kwargs) -> None:
        with self.assertRaises(MDFRefusal) as caught:
            read_file(self.path, **kwargs)
        self.assertEqual(caught.exception.reason, reason,
                         f"expected {reason}, saw {caught.exception.reason}: {caught.exception}")

    def test_truncated_id_block(self):
        self.path.write_bytes(self.clean[:40])
        self.assert_refusal("ID_TRUNCATED")

    def test_file_signature_mismatch(self):
        self.patch(0, b"MF4!!!!")
        self.assert_refusal("SIGNATURE_MISMATCH")

    def test_version_outside_the_claimed_subset(self):
        self.patch(8, b"3.30\x00\x00\x00\x00")
        self.assert_refusal("VERSION_UNSUPPORTED")
        for bad in ("4.10", "4.00", "5.00", "6.00", ""):
            self.patch(8, bad.encode("ascii").ljust(8, b"\x00"))
            self.assert_refusal("VERSION_UNSUPPORTED")
        self.patch(8, b"4.20\x00\x00\x00\x00")
        self.assertEqual(len(read_file(self.path)["channels"]), 2)

    def test_block_offset_outside_the_file(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["dg"] + 4, struct.pack("<Q", len(self.clean) + 4096))
        self.assert_refusal("OFFSET_OUT_OF_RANGE")

    def test_link_into_the_id_block_is_refused(self):
        self.patch(ID_SIZE + HEADER_SIZE + 4, struct.pack("<Q", 8))
        self.assert_refusal("OFFSET_OUT_OF_RANGE")

    def test_block_signature_mismatch(self):
        read = read_file(self.path)
        cn_at = read["block_map"]["cn"][1]
        self.patch(cn_at + 2, struct.pack("<H", mdf.TAG_TX))
        self.assert_refusal("BLOCK_SIGNATURE_MISMATCH")

    def test_record_length_inconsistent_with_channel_bit_layout(self):
        read = read_file(self.path)
        cn_at = read["block_map"]["cn"][0]
        self.patch(cn_at + 216, struct.pack("<H", 60000))
        self.assert_refusal("RECORD_LENGTH_MISMATCH")

    def test_cg_buffer_smaller_than_the_layout(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["cg"] + 28, struct.pack("<I", 1))
        self.assert_refusal("RECORD_LENGTH_MISMATCH")

    def test_record_id_prefix_disagrees_with_the_buffer_size(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["data"], struct.pack("<I", read["record_bytes"] + 7))
        self.assert_refusal("RECORD_LENGTH_MISMATCH")

    def test_sample_count_disagrees_with_the_data_block_size(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["cg"] + 20, struct.pack("<Q", 9))
        self.assert_refusal("SAMPLE_COUNT_MISMATCH")

    def test_unsupported_data_type(self):
        read = read_file(self.path)
        for bad in (0, 7, 8, 9, 10, 12, 16, 21, 23, 24, 25, 26, 27):
            self.patch(read["block_map"]["cn"][0] + 219, bytes([bad]))
            self.assert_refusal("DTYPE_UNSUPPORTED")

    def test_unsupported_conversion_law(self):
        read = read_file(self.path)
        cc_at = struct.unpack_from("<Q", self.clean, read["block_map"]["cn"][0] + 36)[0]
        self.patch(cc_at + 109, bytes([2]))
        self.assert_refusal("LAW_CONFLICT")

    def test_writer_refuses_an_unsupported_law(self):
        with self.assertRaises(MDFRefusal) as caught:
            channel_spec("X", DTYPE_UINT, 16, [1], law=3)
        self.assertEqual(caught.exception.reason, "LAW_UNSUPPORTED")
        with self.assertRaises(MDFRefusal) as caught:
            channel_spec("X", DTYPE_TEXT, 16, ["ab"], law=LAW_AFFINE, offset=1.0, factor=2.0)
        self.assertEqual(caught.exception.reason, "LAW_UNSUPPORTED")

    def test_compression_flag_refuses_on_write(self):
        with self.assertRaises(MDFRefusal) as caught:
            plan_document([channel_spec("X", DTYPE_UINT, 8, [1])], flags=mdf.FLAG_COMPRESSED)
        self.assertEqual(caught.exception.reason, mdf.COMPRESSION_REFUSAL)

    def test_compression_flag_refuses_on_read(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["cn"][0] + 220, bytes([mdf.FLAG_COMPRESSED]))
        self.assert_refusal(mdf.COMPRESSION_REFUSAL)

    def test_unit_string_conflict_between_channel_and_conversion_block(self):
        read = read_file(self.path)
        cc_at = struct.unpack_from("<Q", self.clean, read["block_map"]["cn"][0] + 36)[0]
        self.patch(cc_at + 12, mdf._fixed("km/h", mdfdata.UNIT_LIMIT, "unit"))
        self.assert_refusal("UNIT_CONFLICT")

    def test_tx_unit_text_conflicts_with_the_inline_unit(self):
        read = read_file(self.path)
        tx_at = struct.unpack_from("<Q", self.clean, read["block_map"]["cn"][0] + 12)[0]
        third = tx_at
        for _ in range(2):
            third = struct.unpack_from("<q", self.clean, third + 4)[0]
        self.patch(third + 12, b"K\x00\x00")
        self.assert_refusal("UNIT_CONFLICT")

    def test_tx_long_name_conflicts_with_the_inline_mirror(self):
        read = read_file(self.path)
        tx_at = struct.unpack_from("<Q", self.clean, read["block_map"]["cn"][0] + 12)[0]
        self.patch(tx_at + 12, b"Other\x00")
        self.assert_refusal("NAME_INVALID")

    def test_channel_group_flag_compression_refuses(self):
        read = read_file(self.path)
        self.patch(read["block_map"]["cg"] + 32, bytes([mdf.FLAG_COMPRESSED]))
        self.assert_refusal(mdf.COMPRESSION_REFUSAL)

    def test_write_time_refusals(self):
        for bad, reason in (
            (lambda: channel_spec("9bad", DTYPE_UINT, 8, [1]), "NAME_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 65, [1]), "BIT_COUNT_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 12, [4096]), "RAW_OUT_OF_RANGE"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, [256]), "RAW_OUT_OF_RANGE"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, ["1"]), "SAMPLE_TYPE_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_INT, 8, [128]), "RAW_OUT_OF_RANGE"),
            (lambda: channel_spec("Ok", DTYPE_FLOAT, 64, [1.0]), "BIT_COUNT_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_BOOL, 1, [2]), "SAMPLE_TYPE_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_TEXT, 8, ["abc"]), "TEXT_TOO_LONG"),
            (lambda: channel_spec("Ok", DTYPE_TEXT, 8, ["a\x00b"]), "TEXT_TOO_LONG"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, [1], unit="\u00e9"), "UNIT_INVALID"),
            (lambda: channel_spec("Ok", 99, 8, [1]), "DTYPE_UNSUPPORTED"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, []), "SAMPLES_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, [1], law=LAW_AFFINE, offset=0.0, factor=0.0),
             "CONVERSION_INVALID"),
            (lambda: channel_spec("Ok", DTYPE_UINT, 8, [200], raw_min=0, raw_max=100),
             "RAW_LIMIT_INVALID"),
        ):
            with self.assertRaises(MDFRefusal) as caught:
                bad()
            self.assertEqual(caught.exception.reason, reason, f"{reason} for {bad}")
        self.assertEqual(MDFRefusal("X", "y").reason, "X")

    def test_mixed_sample_counts_refuse(self):
        with self.assertRaises(MDFRefusal) as caught:
            write_file(self.dir / "mix.mf4", [channel_spec("A", DTYPE_UINT, 8, [1, 2]),
                                              channel_spec("B", DTYPE_UINT, 8, [1])])
        self.assertEqual(caught.exception.reason, "SAMPLE_COUNT_MISMATCH")

    def test_unsupported_record_id_size_refuses(self):
        with self.assertRaises(MDFRefusal) as caught:
            plan_document([channel_spec("A", DTYPE_UINT, 8, [1])], record_id_size=3)
        self.assertEqual(caught.exception.reason, "REC_ID_UNSUPPORTED")

    def test_unsupported_written_version_refuses(self):
        with self.assertRaises(MDFRefusal) as caught:
            plan_document([channel_spec("A", DTYPE_UINT, 8, [1])], version="4.10")
        self.assertEqual(caught.exception.reason, "VERSION_UNSUPPORTED")

    def test_truncating_the_tail_refuses_before_trusting_a_link(self):
        self.path.write_bytes(self.clean[:len(self.clean) - 40])
        self.assert_refusal("OFFSET_OUT_OF_RANGE")

    def test_big_endian_text_refuses(self):
        with self.assertRaises(MDFRefusal) as caught:
            channel_spec("T", DTYPE_TEXT, 16, ["ab"], byte_order=mdfdata.BYTE_ORDER_BIG)
        self.assertEqual(caught.exception.reason, "BYTE_ORDER_UNSUPPORTED")

    def test_serializer_offset_guard(self):
        plan = plan_document([channel_spec("A", DTYPE_UINT, 8, [1, 2])])
        self.assertTrue(len(serialize_document(plan)) > ID_SIZE)


class CorruptBlockTests(unittest.TestCase):
    """Refusals a single field cannot raise: they need a whole document with a bad block link.

    Every case below writes a real four-channel file, rewinds one absolute byte of it, and asks
    the reader to re-derive the plan from disk. Each method names its refusal token *and* the
    operand the detail is supposed to carry, so a swapped token or a detail that lost its address
    fails the test rather than passing on a generic refusal.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "wave-b.mf4"
        write_file(self.path, [
            channel_spec("Speed", DTYPE_UINT, 16, [0, 1, 255, 65535], unit="1"),
            channel_spec("Torque", DTYPE_INT, 16, [-32768, -1, 0, 4], unit="Nm",
                         law=LAW_AFFINE, offset=-1024.0, factor=0.5),
            channel_spec("Temp", DTYPE_FLOAT, 32, [0.0, 20.5, -3.25, 100.0], unit="degC"),
            channel_spec("Mode", DTYPE_TEXT, 32, ["idle", "run", "run", "stop"], unit="1"),
        ])
        self.clean = self.path.read_bytes()
        read = read_file(self.path)
        self.map = read["block_map"]
        self.cn = self.map["cn"]
        self.cc = [struct.unpack_from("<Q", self.clean, at + 36)[0] for at in self.cn]
        self.tx = [struct.unpack_from("<Q", self.clean, at + 12)[0] for at in self.cn]

    def patch_bytes(self, at: int, raw: bytes) -> None:
        """Rewrite ``raw`` over the current file bytes at absolute offset ``at``."""
        blob = self.path.read_bytes()
        self.path.write_bytes(blob[:at] + raw + blob[at + len(raw):])

    def follow_tx(self, first: int, steps: int) -> int:
        at = first
        for _ in range(steps):
            at = struct.unpack_from("<q", self.clean, at + 4)[0]
        return at

    def assert_refusal(self, reason: str, *needles: str) -> str:
        with self.assertRaises(MDFRefusal) as caught:
            read_file(self.path)
        self.assertEqual(caught.exception.reason, reason, str(caught.exception))
        message = str(caught.exception)
        for needle in needles:
            self.assertIn(needle, message, f"{reason} detail lost its operand: {message}")
        return message

    # --- BLOCK_TRUNCATED: a block that declares a length shorter than the serializer writes -----

    def test_header_block_declaring_a_short_length_is_refused(self):
        self.patch_bytes(ID_SIZE, struct.pack("<H", 16))
        self.assert_refusal("BLOCK_TRUNCATED", "header block", "16", str(HEADER_SIZE))

    def test_channel_group_declaring_a_short_length_is_refused(self):
        self.patch_bytes(self.map["cg"], struct.pack("<H", 40))
        self.assert_refusal("BLOCK_TRUNCATED", "channel group", "40", str(CG_SIZE))

    def test_channel_block_declaring_a_short_length_is_refused(self):
        self.patch_bytes(self.cn[0], struct.pack("<H", 200))
        self.assert_refusal("BLOCK_TRUNCATED", "channel block", str(self.cn[0]), "200", str(CN_SIZE))

    def test_conversion_block_declaring_a_short_length_is_refused(self):
        self.patch_bytes(self.cc[0], struct.pack("<H", 100))
        self.assert_refusal("BLOCK_TRUNCATED", "conversion block", str(self.cc[0]), "100", str(CC_SIZE))

    # --- BLOCK_UNSUPPORTED: a link to a block kind the subset does not encode --------------------

    def test_file_hierarchy_link_is_refused(self):
        self.patch_bytes(ID_SIZE + 12, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "file hierarchy block at 9999")

    def test_second_data_group_link_is_refused(self):
        self.patch_bytes(self.map["dg"] + 12, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "second data group at 9999")

    def test_trigger_block_link_is_refused(self):
        self.patch_bytes(self.map["dg"] + 20, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "trigger block at 9999")

    def test_second_channel_group_link_is_refused(self):
        self.patch_bytes(self.map["cg"] + 12, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "second channel group at 9999")

    def test_channel_source_block_link_is_refused(self):
        self.patch_bytes(self.cn[0] + 20, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "cn_source_addr = 9999")

    def test_channel_data_org_block_link_is_refused(self):
        self.patch_bytes(self.cn[0] + 44, struct.pack("<Q", 9999))
        self.assert_refusal("BLOCK_UNSUPPORTED", "cn_data_org_addr = 9999")

    # --- missing links ---------------------------------------------------------------------------

    def test_header_without_a_data_group_is_refused(self):
        self.patch_bytes(ID_SIZE + 4, struct.pack("<Q", 0))
        self.assert_refusal("DG_MISSING", "header block links to no data group")

    def test_channel_without_a_conversion_block_is_refused(self):
        self.patch_bytes(self.cn[0] + 36, struct.pack("<Q", 0))
        self.assert_refusal("CC_MISSING", "'Speed'", "no conversion block")

    # --- ID block stamp --------------------------------------------------------------------------

    def test_id_block_date_outside_the_written_shape_is_refused(self):
        self.patch_bytes(44, b"--------")
        self.assert_refusal("DATETIME_INVALID", "--------", "YYYYMMDD")

    def test_id_block_time_outside_the_written_shape_is_refused(self):
        self.patch_bytes(52, b"xx")
        self.assert_refusal("DATETIME_INVALID", "xx:00:00", "HH:MM:SS")

    # --- CN chain --------------------------------------------------------------------------------

    def test_data_group_without_a_channel_group_is_refused(self):
        self.patch_bytes(self.map["dg"] + 4, struct.pack("<Q", 0))
        self.assert_refusal("CN_CHAIN_INVALID", "links to no channel group")

    def test_channel_group_without_a_first_channel_is_refused(self):
        self.patch_bytes(self.map["cg"] + 4, struct.pack("<Q", 0))
        self.assert_refusal("CN_CHAIN_INVALID", "links to no channel block")

    def test_channel_chain_cycle_is_refused(self):
        self.patch_bytes(self.cn[1] + 4, struct.pack("<Q", self.cn[0]))
        self.assert_refusal("CN_CHAIN_INVALID", str(self.cn[0]), "cycle")

    # --- record layout disagreements --------------------------------------------------------------

    def test_unaligned_multi_byte_channel_is_refused(self):
        self.patch_bytes(self.cn[2] + 212, struct.pack("<I", 33))
        self.assert_refusal("ALIGNMENT_UNSUPPORTED", "'Temp'", "not byte-aligned")

    def test_overlapping_channel_bit_ranges_are_refused(self):
        self.patch_bytes(self.cn[1] + 212, struct.pack("<I", 8))
        self.assert_refusal("BIT_OVERLAP", "overlap", "Speed", "Torque")

    # --- TX chain ---------------------------------------------------------------------------------

    def test_short_tx_chain_is_refused(self):
        second = self.follow_tx(self.tx[0], 1)
        self.patch_bytes(second + 4, struct.pack("<q", 0))
        self.assert_refusal("TX_CHAIN_INVALID", "'Speed'", "yields 2 blocks", "long_name")

    def test_tx_block_length_beyond_the_file_is_refused(self):
        self.patch_bytes(self.tx[0], struct.pack("<H", 60000))
        self.assert_refusal("TX_CHAIN_INVALID", str(self.tx[0]), "60000")

    def test_tx_text_without_a_nul_terminator_is_refused(self):
        self.patch_bytes(self.tx[0] + 17, b"!x")
        self.assert_refusal("TX_CHAIN_INVALID", str(self.tx[0]), "not NUL-terminated")

    def test_tx_chain_cycle_is_refused(self):
        second = self.follow_tx(self.tx[0], 1)
        self.patch_bytes(second + 4, struct.pack("<q", self.tx[0]))
        self.assert_refusal("TX_CHAIN_INVALID", "revisits", str(self.tx[0]))

    # --- compression ------------------------------------------------------------------------------

    def test_channel_compression_flag_is_refused_on_read(self):
        self.patch_bytes(self.cn[0] + 220, bytes([mdf.FLAG_COMPRESSED]))
        message = self.assert_refusal("COMPRESSION_UNSUPPORTED", "'Speed'", "0x01")
        self.assertIn("LZ4", message)
        self.assertEqual(mdf.COMPRESSION_REFUSAL, "COMPRESSION_UNSUPPORTED")

    def test_channel_group_compression_flag_is_refused_on_read(self):
        self.patch_bytes(self.map["cg"] + 32, bytes([mdf.FLAG_COMPRESSED]))
        self.assert_refusal("COMPRESSION_UNSUPPORTED", "channel-group flags 0x01", "compressed record")


class RecordLayoutWriteRefusalTests(unittest.TestCase):
    """The writer-side guards that only a full plan (not one field) can reach."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def assert_refusal(self, reason: str, call, *needles: str) -> str:
        with self.assertRaises(MDFRefusal) as caught:
            call()
        self.assertEqual(caught.exception.reason, reason, str(caught.exception))
        message = str(caught.exception)
        for needle in needles:
            self.assertIn(needle, message, f"{reason} detail lost its operand: {message}")
        return message

    def test_plan_refuses_an_empty_channel_list(self):
        self.assert_refusal("CHANNELS_INVALID", lambda: plan_document([]),
                            f"1..{mdfdata.CHANNEL_LIMIT}", "got 0")

    def test_plan_refuses_channels_that_are_not_a_list(self):
        spec = channel_spec("A", DTYPE_UINT, 8, [1], unit="1")
        self.assert_refusal("CHANNELS_INVALID", lambda: plan_document((spec,)), "got tuple")

    def test_plan_refuses_an_entry_that_is_not_a_channel_spec(self):
        half_built = {"name": "B", "dtype": DTYPE_UINT, "bit_count": 8, "bit_offset": 0,
                      "values": [1, 2]}
        self.assert_refusal(
            "CHANNELS_INVALID",
            lambda: plan_document([channel_spec("A", DTYPE_UINT, 8, [1, 2], unit="1"), half_built]),
            "'B'", "not a channel_spec result")

    def test_plan_refuses_a_compression_flag_before_writing(self):
        self.assert_refusal(
            "COMPRESSION_UNSUPPORTED",
            lambda: plan_document([channel_spec("X", DTYPE_UINT, 8, [1], unit="1")],
                                  flags=mdf.FLAG_COMPRESSED),
            "ZARC writes no compressed block")

    def test_big_endian_channel_on_a_bit_offset_is_refused_before_the_bytes_exist(self):
        path = self.dir / "be.mf4"
        write_file(path, [channel_spec("BE", DTYPE_UINT, 16, [1, 2], unit="1",
                                      byte_order=mdfdata.BYTE_ORDER_BIG)], buffer_size=4)
        blob = path.read_bytes()
        cn_at = read_file(path)["block_map"]["cn"][0]
        path.write_bytes(blob[:cn_at + 212] + struct.pack("<I", 4) + blob[cn_at + 216:])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path)
        self.assertEqual(caught.exception.reason, "ALIGNMENT_UNSUPPORTED")
        self.assertIn("'BE'", str(caught.exception))
        self.assertIn("bit offset 4", str(caught.exception))

    def test_physical_value_outside_the_declared_limits_is_refused_on_read(self):
        """The reader refuses a file whose own bytes declare limits their samples violate.

        Retargeted by wave C. Wave B reached this refusal by asking ``write_file`` to emit the
        violating channel, which pinned the asymmetry as the only route to the token. The writer now
        refuses that request (:class:`PhysicalLimitWriteLawTests`), so the limits are rewritten into
        the finished bytes instead -- the hostile-file route the guard exists for -- and the reader
        half of the law keeps its real-bytes pin.
        """
        path = self.dir / "limits.mf4"
        write_file(path, [channel_spec("Temp", DTYPE_FLOAT, 32, [20.5, 21.0], unit="degC")])
        blob = path.read_bytes()
        cn_at = read_file(path)["block_map"]["cn"][0]
        # cn_phys_min and cn_phys_max are the third and fourth doubles of the <4d range field at 224.
        path.write_bytes(blob[:cn_at + 240] + struct.pack("<2d", 100.0, 200.0) + blob[cn_at + 256:])
        message = self.assert_refusal_token(path, "PHYSICAL_OUT_OF_RANGE")
        self.assertIn("'Temp'", message)
        self.assertIn("100.0..200.0", message)

    def assert_refusal_token(self, path, reason: str) -> str:
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path)
        self.assertEqual(caught.exception.reason, reason, str(caught.exception))
        return str(caught.exception)


class WriteVerifyTests(unittest.TestCase):
    """``write_file`` re-reads its own bytes; a disk that disagrees must refuse, not report."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_read_back_that_differs_from_the_produced_bytes_is_refused(self):
        real_open = builtins.open
        path = self.dir / "verify.mf4"
        spec = channel_spec("A", DTYPE_UINT, 8, [1, 2], unit="1")

        def lying_open(file, mode="r", *args, **kwargs):
            if mode == "rb":
                return io.BytesIO(b"\x00" * 4)
            return real_open(file, mode, *args, **kwargs)

        with patch.object(builtins, "open", lying_open):
            with self.assertRaises(MDFRefusal) as caught:
                write_file(path, [spec])
        self.assertEqual(caught.exception.reason, "WRITE_VERIFY_FAILED")
        self.assertIn("bytes read back from disk differ", str(caught.exception))
        self.assertTrue(path.is_file(), "the writer must have produced the file it then verifies")

    def test_honest_write_returns_a_manifest_without_refusing(self):
        path = self.dir / "clean.mf4"
        manifest = write_file(path, [channel_spec("A", DTYPE_UINT, 8, [1, 2], unit="1")])
        self.assertEqual(manifest["records"], 2)
        self.assertEqual(manifest["byte_length"], path.stat().st_size)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest["sha256"],
                         "the manifest digests the same bytes the verification read accepted")


class EditionSixSubsetRefusalTests(unittest.TestCase):
    """The tuple guard refuses a catalogue row the MDF subset cannot carry."""

    def test_edition_outside_the_written_subset_is_refused(self):
        original = ledger.catalogue_rows()
        keys = [key for key in original if key[0] == "ASAM MDF"]
        self.assertEqual(len(keys), 1, "the test assumes the one-row MDF tuple it was written for")
        shifted = {}
        for key, row in original.items():
            if key[0] == "ASAM MDF":
                shifted[key[:1] + ("5.10",) + key[2:]] = dict(row, edition="5.10")
            else:
                shifted[key] = row
        with patch.object(ledger, "catalogue_rows", lambda: shifted):
            with self.assertRaises(MDFRefusal) as caught:
                edition6_tuple("ASAM MDF")
        self.assertEqual(caught.exception.reason, "EDITION_OUT_OF_SUBSET")
        message = str(caught.exception)
        self.assertIn("'5.10'", message, "the detail must name the edition it refused")
        self.assertIn("4.20", message, "the detail must name the subset it refused against")

    def test_the_unshifted_tuple_still_resolves(self):
        self.assertEqual(edition6_tuple("ASAM MDF")["edition"], "4.20")


class ChannelChainLimitTests(unittest.TestCase):
    """A channel chain longer than the subset's own limit must refuse instead of trusting links."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_chain_beyond_the_channel_limit_is_refused(self):
        self.assertEqual(mdfdata.CHANNEL_LIMIT, 128)
        path = self.dir / "wide.mf4"
        channels = [channel_spec(f"C{i:03d}", DTYPE_UINT, 8, [i % 251], unit="1")
                    for i in range(mdfdata.CHANNEL_LIMIT)]
        write_file(path, channels)
        clean = path.read_bytes()
        chain = read_file(path)["block_map"]["cn"]
        self.assertEqual(len(chain), mdfdata.CHANNEL_LIMIT)
        last = chain[-1]
        self.assertEqual(struct.unpack_from("<Q", clean, last + 4)[0], 0,
                         "the writer terminates the chain; the test extends it")
        path.write_bytes(clean[:last + 4] + struct.pack("<Q", last + CN_SIZE) + clean[last + 12:])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path)
        self.assertEqual(caught.exception.reason, "CN_CHAIN_INVALID")
        self.assertIn(f"more than {mdfdata.CHANNEL_LIMIT} channel blocks", str(caught.exception))


class RecordDataLayerRefusalTests(unittest.TestCase):
    """The record-data half of the subset: :mod:`engineering.simulation.oaif6_mdf_record_data`.

    These three guards sit in the packer and the unpacker, so the smallest input is a channel
    spec plus a byte vector -- no file, no block chain.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_big_endian_packer_refuses_a_non_whole_byte_field(self):
        spec = dict(channel_spec("BE", DTYPE_UINT, 12, [5], byte_order=mdfdata.BYTE_ORDER_BIG),
                    bit_offset=0)
        with self.assertRaises(MDFRefusal) as caught:
            pack_record([spec], 0, 2)
        self.assertEqual(caught.exception.reason, "ALIGNMENT_UNSUPPORTED")
        self.assertIn("'BE'", str(caught.exception))
        self.assertIn("whole-byte", str(caught.exception))

    def test_big_endian_packer_refuses_a_field_that_starts_mid_byte(self):
        spec = dict(channel_spec("BE", DTYPE_UINT, 16, [5], byte_order=mdfdata.BYTE_ORDER_BIG),
                    bit_offset=4)
        with self.assertRaises(MDFRefusal) as caught:
            pack_record([spec], 0, 4)
        self.assertEqual(caught.exception.reason, "ALIGNMENT_UNSUPPORTED")
        self.assertIn("byte-aligned", str(caught.exception))

    def test_boolean_field_wider_than_one_bit_refuses_a_non_boolean_decoding(self):
        spec = dict(channel_spec("Flag", DTYPE_BOOL, 4, [True]), bit_offset=0)
        self.assertEqual(unpack_record(b"\x01", [spec], 1)["Flag"], True)
        with self.assertRaises(MDFRefusal) as caught:
            unpack_record(b"\x0f", [spec], 1)
        self.assertEqual(caught.exception.reason, "BOOL_OUT_OF_RANGE")
        self.assertIn("'Flag'", str(caught.exception))
        self.assertIn("holds 15", str(caught.exception))

    def test_text_field_with_an_interior_nul_refuses(self):
        spec = dict(channel_spec("T", DTYPE_TEXT, 32, ["abcd"]), bit_offset=0)
        with self.assertRaises(MDFRefusal) as caught:
            unpack_record(b"a\x00bc", [spec], 4)
        self.assertEqual(caught.exception.reason, "TEXT_MALFORMED")
        self.assertIn("'T'", str(caught.exception))
        self.assertIn("interior NUL", str(caught.exception))

    def test_interior_nul_survives_to_the_reader_from_real_record_bytes(self):
        path = self.dir / "text.mf4"
        write_file(path, [
            channel_spec("Speed", DTYPE_UINT, 16, [1, 2], unit="1"),
            channel_spec("Mode", DTYPE_TEXT, 32, ["run", "idle"], unit="1"),
        ])
        clean = path.read_bytes()
        read = read_file(path)
        mode = next(c for c in read["channels"] if c["name"] == "Mode")
        where = (read["block_map"]["data"] + read["record_id_bytes"]
                 + mode["bit_offset"] // 8 + 1)
        self.assertEqual(clean[where:where + 1], b"u", "record 0 of Mode is the sample 'run'")
        path.write_bytes(clean[:where] + b"\x00" + clean[where + 1:])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(path)
        self.assertEqual(caught.exception.reason, "TEXT_MALFORMED")
        self.assertIn("'Mode'", str(caught.exception))


class PhysicalLimitWriteLawTests(unittest.TestCase):
    """Wave C: the physical-limit law binds the writer, not only the reader.

    ``read_file`` refuses a decoded physical value outside the limits that file declares
    (``oaif6_mdf_records.py:409-413``) and nothing on the write side ever did. Measured at the
    unfixed tree with ``findings/probe-wc-mdf.py``::

        WRITE: accepted, produced 699 bytes at limits.mf4
        READ: refused PHYSICAL_OUT_OF_RANGE | PHYSICAL_OUT_OF_RANGE: channel 'Temp' physical 20.5
              is outside 100.0..200.0

    -- so ``write_file`` could emit a document its own reader rejects. These methods pin the repaired
    law: the same token, the offending channel *and value* named, and refusal before a single byte
    exists. The write-side half is deliberately the broader of the two (it covers every numeric dtype
    and a declared bound on either side, where the reader only checks float storage with a lower
    bound), which is the direction soundness requires: nothing a writer may emit is something its
    reader refuses.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def assert_refusal(self, reason: str, call, *needles: str) -> str:
        with self.assertRaises(MDFRefusal) as caught:
            call()
        self.assertEqual(caught.exception.reason, reason, str(caught.exception))
        message = str(caught.exception)
        for needle in needles:
            self.assertIn(needle, message, f"{reason} detail lost its operand: {message}")
        return message

    def test_write_file_refuses_rather_than_emitting_a_document_its_reader_rejects(self):
        path = self.dir / "limits.mf4"
        message = self.assert_refusal(
            "PHYSICAL_OUT_OF_RANGE",
            lambda: write_file(path, [channel_spec("Temp", DTYPE_FLOAT, 32, [20.5, 21.0],
                                                   unit="degC", phys_min=100.0, phys_max=200.0)]),
            "'Temp'", "20.5", "100.0..200.0")
        self.assertIn("sample 0", message, "the refusal must say which sample violated the limit")
        self.assertFalse(path.exists(), "the refusal must come before a byte is written")

    def test_limits_the_samples_respect_still_write_and_read_back_through_the_round_trip(self):
        path = self.dir / "respected.mf4"
        write_file(path, [channel_spec("Temp", DTYPE_FLOAT, 32, [100.0, 200.0], unit="degC",
                                      phys_min=100.0, phys_max=200.0)])
        read = read_file(path)
        self.assertEqual(read["channels"][0]["physical_values"], [100.0, 200.0],
                         "the bounds are inclusive: a sample on a limit is inside it")
        self.assertEqual(read["channels"][0]["phys_min"], 100.0)
        self.assertEqual(read["channels"][0]["phys_max"], 200.0)

    def test_plan_document_refuses_a_limit_attached_after_the_channel_was_built(self):
        spec = dict(channel_spec("Temp", DTYPE_FLOAT, 32, [150.0, 21.0], unit="degC"),
                    phys_min=100.0, phys_max=200.0)
        message = self.assert_refusal("PHYSICAL_OUT_OF_RANGE", lambda: plan_document([spec]),
                                      "'Temp'", "21.0", "100.0..200.0")
        self.assertIn("sample 1", message, "the first sample is inside the limits; name the one that "
                                          "is not")

    def test_an_upper_bound_alone_is_checked_though_the_reader_never_looks_at_one(self):
        spec = dict(channel_spec("Temp", DTYPE_FLOAT, 32, [300.0], unit="degC"), phys_max=200.0)
        self.assert_refusal("PHYSICAL_OUT_OF_RANGE", lambda: plan_document([spec]),
                            "'Temp'", "300.0", "..200.0")

    def test_the_law_is_checked_in_physical_units_after_the_conversion_law(self):
        good = channel_spec("Torque", DTYPE_INT, 16, [1990, 2010], unit="Nm", law=LAW_AFFINE,
                            offset=-1024.0, factor=0.5, phys_min=-30.0, phys_max=-15.0)
        self.assertEqual([physical_value(v, good) for v in good["values"]], [-29.0, -19.0])
        out_of_scale = dict(good, values=[4000])
        self.assert_refusal("PHYSICAL_OUT_OF_RANGE", lambda: plan_document([out_of_scale]),
                            "'Torque'", "976.0", "-30.0..-15.0")

    def test_an_integer_channel_cannot_write_limits_its_raw_storage_already_violates(self):
        spec = dict(channel_spec("Speed", DTYPE_UINT, 16, [5000], unit="1"),
                    phys_min=0.0, phys_max=1000.0)
        self.assert_refusal("PHYSICAL_OUT_OF_RANGE", lambda: plan_document([spec]),
                            "'Speed'", "5000", "0.0..1000.0")

    def test_a_non_numeric_physical_limit_refuses_instead_of_escaping_the_serializer(self):
        spec = dict(channel_spec("Temp", DTYPE_FLOAT, 32, [20.5], unit="degC"),
                    phys_min="hot", phys_max=200.0)
        self.assert_refusal("PHYS_LIMIT_INVALID", lambda: plan_document([spec]),
                            "'Temp'", "phys_min")

    def test_a_text_channel_cannot_declare_a_numeric_scale_it_has_no_storage_for(self):
        spec = dict(channel_spec("Mode", DTYPE_TEXT, 32, ["run"], unit="1"),
                    phys_min=0.0, phys_max=99.0)
        self.assert_refusal("PHYS_LIMIT_INVALID", lambda: plan_document([spec]),
                            "'Mode'", "text")

    def test_the_reader_still_refuses_a_file_the_writer_never_saw(self):
        path = self.dir / "rewritten.mf4"
        write_file(path, [channel_spec("Temp", DTYPE_FLOAT, 32, [20.5], unit="degC")])
        blob = path.read_bytes()
        cn_at = read_file(path)["block_map"]["cn"][0]
        path.write_bytes(blob[:cn_at + 240] + struct.pack("<2d", 100.0, 200.0) + blob[cn_at + 256:])
        self.assert_refusal("PHYSICAL_OUT_OF_RANGE", lambda: read_file(path), "'Temp'", "20.5")


class BlockLengthInvariantTests(unittest.TestCase):
    """Wave C: the two ``BLOCK_TRUNCATED`` sites wave B measured as unreachable, stated honestly.

    Wave B reported ``oaif6_mdf_records.py:561`` (``_decode_fixed``) and ``:592`` (``_check_layout``)
    as guards no input the module accepts can make false. Wave C keeps both -- deleting a guard is
    forbidden, and each states a precondition its helper depends on -- and pins what is actually true
    around them: a file truncated inside a block *is* refused, by :func:`_read` and :func:`_tag`,
    with ``OFFSET_OUT_OF_RANGE`` and the address and width in the detail, so the short-final-block
    law is enforced on the public route by a live guard; and each kept condition can still differ,
    which the direct-helper methods below falsify by turning the guard off.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "truncate.mf4"
        write_file(self.path, [
            channel_spec("Speed", DTYPE_UINT, 16, [1, 2], unit="1"),
            channel_spec("Temp", DTYPE_FLOAT, 32, [1.5, 2.5], unit="degC"),
        ])
        self.map = read_file(self.path)["block_map"]

    def test_a_file_cut_inside_a_channel_block_refuses_as_an_out_of_range_read(self):
        first = self.map["cn"][0]
        self.path.write_bytes(self.path.read_bytes()[:first + 100])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(self.path)
        self.assertEqual(caught.exception.reason, "OFFSET_OUT_OF_RANGE", str(caught.exception))
        self.assertIn(f"the block at {first}", str(caught.exception))
        self.assertIn(f"for {CN_SIZE} bytes", str(caught.exception))

    def test_a_file_cut_before_a_block_tag_refuses_as_an_out_of_range_link(self):
        last = self.map["cn"][-1]
        self.path.write_bytes(self.path.read_bytes()[:last + 2])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(self.path)
        self.assertEqual(caught.exception.reason, "OFFSET_OUT_OF_RANGE", str(caught.exception))
        self.assertIn("past the end of a", str(caught.exception))

    def test_decode_fixed_refuses_a_field_span_running_past_the_buffer_it_is_given(self):
        spec = channel_spec("Speed", DTYPE_UINT, 16, [4], unit="1")
        block = mdf._cn_block(spec, next_addr=0, tx_addr=0, cc_addr=0, flags=0)
        self.assertEqual(mdf._decode_fixed(block, 52, mdf.NAME_LIMIT, 700, "short name"), "Speed")
        with self.assertRaises(MDFRefusal) as caught:
            mdf._decode_fixed(block[:90], 84, mdf.LONG_LIMIT, 700, "long name")
        self.assertEqual(caught.exception.reason, "BLOCK_TRUNCATED", str(caught.exception))
        self.assertIn("long name", str(caught.exception))
        self.assertIn("115", str(caught.exception), "the detail must name the byte the span needs")
        self.assertIn("90", str(caught.exception), "and the buffer it was actually handed")

    def test_check_layout_refuses_a_channel_group_shorter_than_the_block_it_describes(self):
        channels = [dict(channel_spec("Speed", DTYPE_UINT, 16, [4], unit="1"), bit_offset=0)]
        mdf._check_layout(channels, 4, CG_SIZE)
        with self.assertRaises(MDFRefusal) as caught:
            mdf._check_layout(channels, 4, CG_SIZE - 1)
        self.assertEqual(caught.exception.reason, "BLOCK_TRUNCATED", str(caught.exception))
        self.assertIn(str(CG_SIZE - 1), str(caught.exception))
        self.assertIn(str(CG_SIZE), str(caught.exception))

    def test_the_reader_route_still_refuses_the_length_disagreement_it_can_reach(self):
        """``read_file``'s exact-length law is the live half; it is untouched by wave C.

        The needle is the phrase only that guard writes. Wave B's pin of the same refusal matched
        ``channel group``/``40``/``72``, which the dominated layout-check guard also emitted, so turning
        the live guard off left its test green; this one names the exact-law wording so the site the
        reader actually runs is falsifiable on its own.
        """
        blob = self.path.read_bytes()
        self.path.write_bytes(blob[:self.map["cg"]] + struct.pack("<H", 40)
                              + blob[self.map["cg"] + 2:])
        with self.assertRaises(MDFRefusal) as caught:
            read_file(self.path)
        self.assertEqual(caught.exception.reason, "BLOCK_TRUNCATED", str(caught.exception))
        self.assertIn("the channel group declares length 40, ZARC writes 72", str(caught.exception))


class NoArtifactTests(unittest.TestCase):
    def test_nothing_is_written_inside_the_repository(self):
        root = Path(mdf.__file__).resolve().parents[3]
        before = {p for p in (root / "build").glob("**/*")} if (root / "build").is_dir() else set()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.mf4"
            write_file(path, [channel_spec("A", DTYPE_UINT, 8, [1])])
            read_file(path)
        self.assertEqual({p for p in (root / "build").glob("**/*")}
                         if (root / "build").is_dir() else set(), before)
        self.assertNotIn(os.sep + "build" + os.sep, str(Path(mdf.__file__)))


if __name__ == "__main__":
    unittest.main()
