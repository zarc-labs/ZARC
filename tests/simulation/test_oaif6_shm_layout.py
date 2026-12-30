# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned tests for the OAIF-style SHM stream layout and its Edition 6 register key.

Every expectation below is written from the header/slot arithmetic in the module docstring, not read
back out of the encoder, so the layout is pinned rather than merely self-consistent. There is no peer
process and no shared-memory attach: the buffer is a bytearray or an anonymous mmap region inside the
test process, which is why the honest tier stops at SYNTHETIC_EXCHANGE and why ``ownership`` stays a
declared loss. The register-deletion control rebinds the seam authority to a copy with this lane's
row removed and asserts the answer flips, so a pass here is keyed to the real register.
"""
import struct
import unittest

from engineering.simulation import oaif6_binding_seam as binding_seam
from engineering.simulation.oaif6_shm_layout import (
    ENTRY_STRIDE, HEADER_SIZE, LAYOUT_VERSION, QUALITY_GOOD, SHM_TUPLE, STREAM_MAGIC,
    ShmLayoutRefusal, advance_sequences, allocate_stream, decode_header, decode_sample,
    encode_header, encode_sample, layout_report, read_sample, slot_offset, stream_layout_for_tuple,
    write_sample,
)
from engineering.integration.oaif import edition6_interop_ledger as ledger_module

# The layout resolves its tuple through the wave D seam; bind the real ledger module as the authority
# exactly the way tests/simulation/test_oaif6_amqp_frames.py:37 does, so every register read below is
# the pinned Edition 6 catalogue's own answer and not a table this file remembers.
binding_seam.bind_ledger_authority(ledger_module)

MAGIC = b"OAIF"
VERSION = 1
STRIDE = 12
HSIZE = 24


def expect_header(element_count, producer=0, consumer=0):
    """The 24-octet header spelled from the documented offsets, independent of the module."""
    return struct.pack("!4sHHHHHHII", MAGIC, VERSION, STRIDE, element_count, HSIZE, 6, 0,
                       producer, consumer)


def expect_slot(slot_sequence, value, quality=QUALITY_GOOD, timestamp_us=0):
    """The 12-octet element record spelled from the documented offsets."""
    return struct.pack("!IHBBI", slot_sequence, value, quality, 0, timestamp_us)


def reason_of(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except (ShmLayoutRefusal, binding_seam.SeamRefusal) as caught:
        return caught
    raise AssertionError(f"{call!r} returned instead of refusing")


def fresh_stream(element_count=4):
    buffer = bytearray(HEADER_SIZE + ENTRY_STRIDE * element_count)
    buffer[0:HEADER_SIZE] = expect_header(element_count)
    return buffer


class RegisterKeyTests(unittest.TestCase):
    def setUp(self):
        # The deletion control below swaps the authority and restores what it captured, so the state it
        # captures has to be the real register regardless of which suite ran earlier in this process.
        binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)

    def test_the_registered_tuple_resolves_a_layout_through_the_seam(self):
        binding = stream_layout_for_tuple(*SHM_TUPLE, element_count=4)
        self.assertEqual(binding["tuple"], list(SHM_TUPLE))
        self.assertEqual(binding["alignment"], 4)
        self.assertEqual(binding["header_size"], HEADER_SIZE)
        self.assertEqual(binding["entry_stride"], ENTRY_STRIDE)
        self.assertEqual(binding["buffer_size"], HEADER_SIZE + 4 * ENTRY_STRIDE)
        self.assertEqual(binding["declared_loss"], ["ownership"])
        self.assertEqual(binding["mandatory"], ["meaning"])
        self.assertEqual(binding["native_protocol_support"], "NOT_CONFERRED")
        self.assertEqual(binding["cross_process_delivery"], "NOT_RUN")

    def test_the_admission_half_is_the_registers_own_answer(self):
        """Added 2026-12-30 (interoperability wave E integration).

        The row this module earns moves SHM from refusing to admitting, so the binding's admission half is
        compared against the strongest ledger row for the tuple instead of against a constant either side
        could outlive. The layout itself stays byte-pinned by the tests below; this only pins whose verdict
        the report carries.
        """
        rows = [row for row in ledger_module.load_ledger()["rows"]
                if (row["target"], row["edition"], row["selector"]) == SHM_TUPLE]
        self.assertTrue(rows, f"no ledger row carries {SHM_TUPLE}, so the comparison is vacuous")
        best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
        admits = ledger_module.tier_rank(best["evidence_tier"]) >= \
            ledger_module.tier_rank("METADATA_PROJECTION")
        admission = stream_layout_for_tuple(*SHM_TUPLE, element_count=4)["admission"]
        self.assertEqual(admission["admitted"], admits)
        self.assertEqual(admission["native_protocol_support"], "NOT_CONFERRED")
        if admits:
            self.assertIsNone(admission["reason"])
            self.assertEqual(admission["row_id"], best["id"])
            self.assertEqual(admission["evidence_tier"], best["evidence_tier"])
        else:
            self.assertEqual(admission["reason"], "INTEROP_UNSUPPORTED")

    def test_the_header_template_is_the_documented_bytes(self):
        binding = stream_layout_for_tuple(*SHM_TUPLE, element_count=8)
        self.assertEqual(bytes(binding["header_template"]), expect_header(8))

    def test_an_unregistered_tuple_refuses_naming_the_tuple(self):
        caught = reason_of(stream_layout_for_tuple, "SHM", "OAIF SHM subset 1", "Speedling",
                           element_count=4)
        self.assertEqual(caught.reason, "TUPLE_NOT_REGISTERED")
        self.assertIn("Speedling", str(caught))
        self.assertIn("no SHM mapping row", str(caught))

    def test_a_foreign_tuple_from_another_register_row_refuses_by_member(self):
        # (AMQP, 1.0, vehicle/speed) is a real register row whose member is "event": the register
        # answers, and the SHM family law in this module refuses it, not the seam.
        caught = reason_of(stream_layout_for_tuple, "AMQP", "1.0", "vehicle/speed", element_count=4)
        self.assertEqual(caught.reason, "MEMBER_UNSUPPORTED")

    def test_the_register_deletion_control_flips_the_answer(self):
        """Rebind the authority to a copy with our row removed; the resolution must refuse."""
        self.assertIn(SHM_TUPLE, binding_seam.catalogue_rows())
        shorn_rows = {key: row for key, row in ledger_module.catalogue_rows().items()
                      if key != SHM_TUPLE}
        self.assertNotIn(SHM_TUPLE, shorn_rows)
        shim = type("Shorn", (), {
            "catalogue_rows": staticmethod(lambda: dict(shorn_rows)),
            "bundle_mapping_rows": staticmethod(ledger_module.bundle_mapping_rows),
            "load_ledger": staticmethod(ledger_module.load_ledger),
            "require_admitted": staticmethod(ledger_module.require_admitted),
            "assert_no_mandatory_loss": staticmethod(ledger_module.assert_no_mandatory_loss),
            "conversion_factor": staticmethod(ledger_module.conversion_factor),
            "InteropRefusal": ledger_module.InteropRefusal,
            "__name__": "shorn_edition6_ledger_copy",
        })
        previous = binding_seam.unbind_ledger_authority()
        self.addCleanup(binding_seam.bind_ledger_authority, previous)
        binding_seam.bind_ledger_authority(shim)
        caught = reason_of(stream_layout_for_tuple, *SHM_TUPLE, element_count=4)
        self.assertEqual(caught.reason, "TUPLE_NOT_REGISTERED")
        self.assertIn("shorn", str(binding_seam.authority_state()["authority"]).lower())
        # Restore the real authority and show the same call succeeds again: the answer tracks the
        # register, not a remembered row.
        binding_seam.bind_ledger_authority(previous)
        self.assertEqual(stream_layout_for_tuple(*SHM_TUPLE, element_count=4)["entry_stride"],
                         ENTRY_STRIDE)


class HeaderLawTests(unittest.TestCase):
    def test_encoder_and_documented_arithmetic_agree_octet_for_octet(self):
        self.assertEqual(encode_header(element_count=4, producer_sequence=1,
                                       consumer_sequence=2),
                         expect_header(4, producer=1, consumer=2))
        self.assertEqual(len(encode_header(element_count=1)), HEADER_SIZE)

    def test_decode_reads_back_every_field(self):
        header = decode_header(expect_header(6, producer=7, consumer=9))
        self.assertEqual(header["magic"], STREAM_MAGIC)
        self.assertEqual(header["layout_version"], LAYOUT_VERSION)
        self.assertEqual(header["entry_stride"], ENTRY_STRIDE)
        self.assertEqual(header["element_count"], 6)
        self.assertEqual(header["header_size"], HEADER_SIZE)
        self.assertEqual(header["dtype_code"], 6)
        self.assertEqual(header["producer_sequence"], 7)
        self.assertEqual(header["consumer_sequence"], 9)
        self.assertEqual(header["stream_bytes"], HSIZE + 6 * STRIDE)

    def test_a_truncated_buffer_refuses_rather_than_guesses(self):
        full = expect_header(4)
        for cut in range(0, HEADER_SIZE):
            with self.subTest(cut=cut):
                caught = reason_of(decode_header, bytearray(full[:cut]))
                self.assertEqual(caught.reason, "BUFFER_TRUNCATED")

    def test_a_bad_magic_refuses_by_name(self):
        buffer = bytearray(expect_header(4))
        buffer[0:4] = b"XXXX"
        caught = reason_of(decode_header, buffer)
        self.assertEqual(caught.reason, "BAD_MAGIC")

    def test_a_disagreed_stride_refuses(self):
        buffer = bytearray(expect_header(4))
        buffer[6:8] = struct.pack("!H", 16)
        caught = reason_of(decode_header, buffer)
        self.assertEqual(caught.reason, "STRIDE_MISMATCH")
        self.assertIn("different element record", str(caught))

    def test_a_disagreed_header_size_refuses(self):
        buffer = bytearray(expect_header(4))
        buffer[10:12] = struct.pack("!H", 32)
        self.assertEqual(reason_of(decode_header, buffer).reason, "HEADER_SIZE_MISMATCH")

    def test_an_unknown_version_and_foreign_dtype_refuse(self):
        buffer = bytearray(expect_header(4))
        buffer[4:6] = struct.pack("!H", 2)
        self.assertEqual(reason_of(decode_header, buffer).reason, "UNSUPPORTED_LAYOUT_VERSION")
        buffer = bytearray(expect_header(4))
        buffer[12:14] = struct.pack("!H", 9)
        self.assertEqual(reason_of(decode_header, buffer).reason, "DTYPE_MISMATCH")

    def test_field_range_guards_refuse_before_packing(self):
        self.assertEqual(reason_of(encode_header, element_count=0).reason,
                         "ELEMENT_COUNT_INVALID")
        self.assertEqual(reason_of(encode_header, element_count=1 << 16).reason,
                         "ELEMENT_COUNT_INVALID")
        self.assertEqual(reason_of(encode_header, element_count=4, producer_sequence=-1).reason,
                         "SEQUENCE_OUT_OF_RANGE")


class SlotCodingTests(unittest.TestCase):
    def test_one_sample_round_trips_through_the_encoder(self):
        entry = encode_sample(value=4211, slot_sequence=3, timestamp_us=99)
        self.assertEqual(entry, expect_slot(3, 4211, timestamp_us=99))
        decoded = decode_sample(entry)
        self.assertEqual(decoded["value"], 4211)
        self.assertEqual(decoded["slot_sequence"], 3)
        self.assertEqual(decoded["timestamp_us"], 99)
        self.assertEqual(decoded["unit"], "1")

    def test_uint16_domain_is_enforced_not_wrapped(self):
        self.assertEqual(reason_of(encode_sample, value=0x10000).reason, "VALUE_OUT_OF_RANGE")
        self.assertEqual(reason_of(encode_sample, value=-1).reason, "VALUE_OUT_OF_RANGE")
        self.assertEqual(encode_sample(value=0xFFFF)[4:6], b"\xff\xff")

    def test_a_short_element_record_refuses(self):
        self.assertEqual(reason_of(decode_sample, b"\x00" * 11).reason, "BUFFER_TRUNCATED")

    def test_slot_offsets_follow_the_alignment_law(self):
        header = decode_header(expect_header(4))
        offsets = [slot_offset(header, i) for i in range(4)]
        self.assertEqual(offsets, [24, 36, 48, 60])
        self.assertTrue(all(o % 4 == 0 for o in offsets))
        self.assertEqual(reason_of(slot_offset, header, 4).reason, "SLOT_OUT_OF_RANGE")
        self.assertEqual(reason_of(slot_offset, header, -1).reason, "SLOT_OUT_OF_RANGE")


class StreamRoundTripTests(unittest.TestCase):
    def test_two_samples_write_and_read_back(self):
        buffer = allocate_stream(4)
        first = write_sample(buffer, 0, 1234, slot_sequence=7, timestamp_us=11)
        second = write_sample(buffer, 2, 55, slot_sequence=8, timestamp_us=22)
        self.assertEqual(first["offset"], 24)
        self.assertEqual(second["offset"], 48)
        self.assertEqual(first["producer_sequence"], 1)
        self.assertEqual(second["producer_sequence"], 2)
        self.assertEqual(read_sample(buffer, 0)["value"], 1234)
        self.assertEqual(read_sample(buffer, 2)["value"], 55)
        self.assertEqual(read_sample(buffer, 1)["value"], 0)
        self.assertEqual(decode_header(buffer)["producer_sequence"], 2)
        # The bytes are exactly what the documented arithmetic says, at the documented offsets.
        self.assertEqual(bytes(buffer[24:36]), expect_slot(7, 1234, timestamp_us=11))
        self.assertEqual(bytes(buffer[48:60]), expect_slot(8, 55, timestamp_us=22))
        self.assertEqual(bytes(buffer[16:20]), struct.pack("!I", 2))

    def test_every_byte_offset_cut_either_refuses_or_reads_the_same_values(self):
        """The wave D lesson: cut the buffer at every offset; no cut may yield a wrong sample."""
        buffer = allocate_stream(4)
        write_sample(buffer, 0, 1234, slot_sequence=7)
        write_sample(buffer, 1, 55, slot_sequence=8)
        whole = bytes(buffer)
        self.assertEqual(len(whole), HEADER_SIZE + 4 * ENTRY_STRIDE)
        for cut in range(len(whole) + 1):
            fragment = bytearray(whole[:cut])
            for slot, value in ((0, 1234), (1, 55)):
                end = HEADER_SIZE + (slot + 1) * ENTRY_STRIDE
                with self.subTest(cut=cut, slot=slot):
                    if cut >= end:
                        self.assertEqual(read_sample(fragment, slot)["value"], value)
                    else:
                        caught = reason_of(read_sample, fragment, slot)
                        self.assertEqual(caught.reason, "BUFFER_TRUNCATED")

    def test_write_into_a_region_shorter_than_its_own_header_refuses(self):
        buffer = bytearray(expect_header(4))  # claims 4 slots, holds only the header
        caught = reason_of(write_sample, buffer, 3, 7)
        self.assertEqual(caught.reason, "BUFFER_TRUNCATED")

    def test_out_of_range_slot_refuses_without_touching_the_buffer(self):
        buffer = allocate_stream(2)
        before = bytes(buffer)
        self.assertEqual(reason_of(write_sample, buffer, 2, 7).reason, "SLOT_OUT_OF_RANGE")
        self.assertEqual(reason_of(read_sample, buffer, 5).reason, "SLOT_OUT_OF_RANGE")
        self.assertEqual(bytes(buffer), before)

    def test_an_mmap_backed_stream_behaves_identically(self):
        region = allocate_stream(3, use_mmap=True)
        self.addCleanup(region.close)
        try:
            write_sample(region, 2, 6400, slot_sequence=4)
            self.assertEqual(read_sample(region, 2)["value"], 6400)
            self.assertEqual(decode_header(region)["element_count"], 3)
            advance_sequences(region, consumer=4)
            self.assertEqual(decode_header(region)["consumer_sequence"], 4)
        finally:
            # anonymous mmap: closed above via addCleanup; there is no named segment to unlink.
            pass

    def test_advance_sequences_reports_ownership_as_not_run(self):
        buffer = allocate_stream(1)
        report = advance_sequences(buffer, producer=10, consumer=3)
        self.assertEqual(report, {"producer_sequence": 10, "consumer_sequence": 3,
                                  "ownership_enforced": "NOT_RUN"})
        self.assertEqual(reason_of(advance_sequences, buffer, producer=1 << 32).reason,
                         "SEQUENCE_OUT_OF_RANGE")

    def test_layout_report_partitions_the_honest_scope(self):
        report = layout_report()
        self.assertEqual(report["target_behaviour"], "NOT_ESTABLISHED")
        self.assertEqual(report["lease_discipline"], "NOT_RUN")
        self.assertEqual(report["observed_on"], "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET")
        self.assertEqual([s["offset"] for s in report["slots"]], [24, 36, 48, 60])
        self.assertEqual(report["declared_loss"], ["ownership"])
        self.assertEqual(report["acceptance"], "NOT_RUN_LAYOUT_ENCODED_IN_PROCESS_NO_PEER_ATTACHED")


if __name__ == "__main__":
    unittest.main()
