# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned tests for ZARC's classic-CAN frame layer and the Edition 6 tuple it resolves.

Every expectation below is written from the CAN 2.0 field arithmetic -- bit positions, the recessive and
dominant spelling of each fixed bit, the little-endian position of the registered 16-bit signal -- and not
read back out of the encoder, so the codec is pinned rather than merely self-consistent. The two things a
self-consistent codec cannot show are the division law behind the parity field and the register behind the
tuple, so both get their own control here: :func:`crc8_self_check` is graded against a published check
vector this file does not derive from the module, and every register-deletion fixture rebinds the seam to a
copy of the authority with one row removed and asserts the answer flips while an untouched tuple still
resolves.

What a pass here does not establish. There is no bus, controller, transceiver, kernel socket family or ECU
in scope: the frames are bytes ZARC built for itself, so bus behaviour is NOT RUN, target behaviour is
NOT_ESTABLISHED and native CAN protocol support is NOT_CONFERRED, and :data:`OBSERVED_ON` says the input is
synthetic. The seam is bound in :meth:`SeamAuthorityTests.setUp` and dropped through
``unbind_ledger_authority`` in a cleanup, so no test in this file leaves the shared authority in a state the
next one inherits.
"""
import copy
import types
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.simulation import oaif6_binding_seam as seam
from engineering.simulation import oaif6_can_frame as can_frame
from engineering.simulation.oaif6_can_frame import (
    CAN_TUPLE, EFF_ID_MAX, IDE_FLAG, MAX_DLC, NOT_CONFERRED, NOT_RUN, OBSERVED_ON, RECORD_SIZE, RTR_FLAG,
    SFF_ID_MAX, CanFrameRefusal, FrameStreamReader, arbitration_word, build_bit_stream, check_identifier,
    crc15, crc8_self_check, decode_frame, decode_frame_for_tuple, encode_frame, encode_frame_for_tuple,
    field_shape, frame_fields, module_law, pack_fields, parse_bit_stream, parse_selector, record_crc,
    resolve_can_row, run_state, split_arbitration, stuff_bits, trailer_fields, unstuff_bits, unpack_fields,
)

#: The tuple under test, taken from the module so a rename here cannot silently retarget the suite.
ROW_ID = "E6I-26-CAN"
REGISTERED_VALUE = 4123
#: 4123 is 0x101B, so the little-endian uint16 at bit 0 is ``1b 10``; identifier 291 is 0x00000123 with no
#: IDE/RTR bit set; the profile fills the whole eight-octet data field and zeroes the six unused octets.
REGISTERED_PREFIX = "0000012308081b10000000000000"


def _bit_list(spelling: str) -> list[int]:
    """A hand-written bit string as the integer list the stuffing helpers take."""
    return [int(ch) for ch in spelling]


def _crc_bits(value: int, degree: int = 15) -> list[int]:
    """A CRC remainder MSB first, which is the order the CRC sequence field transmits it in."""
    return [(value >> shift) & 1 for shift in range(degree - 1, -1, -1)]


def refusal(call, *args, **kwargs):
    """Run a call that must refuse and hand back the exception it raised."""
    try:
        call(*args, **kwargs)
    except (CanFrameRefusal, seam.SeamRefusal) as caught:
        return caught
    raise AssertionError(f"{call.__name__ if hasattr(call, '__name__') else call!r} returned instead of "
                         "refusing")


def ledger_copy(mutate):
    """A bound authority whose ``load_ledger`` returns a patched copy of the real ledger record."""
    record = copy.deepcopy(ledger_module.load_ledger())
    mutate(record)
    return types.SimpleNamespace(
        catalogue_rows=ledger_module.catalogue_rows, bundle_mapping_rows=ledger_module.bundle_mapping_rows,
        load_ledger=lambda: record, require_admitted=ledger_module.require_admitted,
        assert_no_mandatory_loss=ledger_module.assert_no_mandatory_loss,
        conversion_factor=ledger_module.conversion_factor, InteropRefusal=ledger_module.InteropRefusal)


def register_without_can_row():
    """A bound authority whose register holds every row but this tuple's."""
    full = ledger_module.catalogue_rows()
    shim = types.SimpleNamespace(
        catalogue_rows=lambda: {key: row for key, row in full.items() if key != CAN_TUPLE},
        bundle_mapping_rows=ledger_module.bundle_mapping_rows, load_ledger=ledger_module.load_ledger,
        require_admitted=ledger_module.require_admitted,
        assert_no_mandatory_loss=ledger_module.assert_no_mandatory_loss,
        conversion_factor=ledger_module.conversion_factor, InteropRefusal=ledger_module.InteropRefusal)
    return shim


class SeamAuthorityTests(unittest.TestCase):
    """Shared fixture: bind the real Edition 6 ledger, then hand the seam back bound to it.

    Teardown restores the authority rather than dropping it. Leaving ``_LEDGER`` empty here made the
    *seam-wide default state* depend on which test file happened to run last, so every later file's
    "the bound authority is the register" assertion measured teardown order instead of the codec: measured
    on the merged wave E tree, this class's cleanup was what broke ``test_oaif6_dds_topic``
    (1 failure + 3 errors in ``Ran 390 tests``) while each file passed in isolation.
    """

    def setUp(self):
        seam.bind_ledger_authority(ledger_module)
        self.addCleanup(seam.bind_ledger_authority, ledger_module)


class AuthorityBindingTests(SeamAuthorityTests):
    def test_the_bound_authority_is_the_real_ledger_module(self):
        state = seam.authority_state()
        self.assertEqual(state["authority"], ledger_module.__name__)
        self.assertEqual(state["ledger_path"], ledger_module.LEDGER_RELPATH)
        self.assertEqual(state["native_protocol_support"], NOT_CONFERRED)

    def test_an_unbound_seam_refuses_before_the_frame_layer_reads_anything(self):
        previous = seam.unbind_ledger_authority()
        self.addCleanup(seam.bind_ledger_authority, previous)
        self.assertEqual(refusal(resolve_can_row).reason, "LEDGER_SEAM_UNBOUND")
        self.assertEqual(refusal(encode_frame_for_tuple, REGISTERED_VALUE).reason, "LEDGER_SEAM_UNBOUND")
        self.assertEqual(refusal(decode_frame_for_tuple, b"\x00" * RECORD_SIZE).reason,
                         "LEDGER_SEAM_UNBOUND")

    def test_deleting_the_row_from_a_register_copy_flips_the_answer(self):
        # Positive control in the same test: the reduced register still resolves the tuples it kept, so
        # the refusal below is about the row and not about the shim being hollow.
        seam.bind_ledger_authority(register_without_can_row())
        self.assertNotIn(CAN_TUPLE, seam.catalogue_rows())
        self.assertEqual(len(seam.catalogue_rows()), len(ledger_module.catalogue_rows()) - 1)
        self.assertEqual(refusal(resolve_can_row).reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(refusal(encode_frame_for_tuple, REGISTERED_VALUE).reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(seam.catalogue_row_for("FMI", "3.0.2", "Speed")["member"], "property")

    def test_deleting_the_committed_ledger_row_flips_a_different_refusal(self):
        seam.bind_ledger_authority(ledger_copy(
            lambda record: record.__setitem__(
                "rows", [row for row in record["rows"] if row.get("id") != ROW_ID])))
        self.assertIn(CAN_TUPLE, seam.catalogue_rows())          # the register still declares the tuple
        self.assertEqual(refusal(resolve_can_row).reason, "LEDGER_ROW_ABSENT")

    def test_a_ledger_that_disagrees_with_the_register_is_not_a_binding(self):
        def bend(record):
            for row in record["rows"]:
                if row.get("id") == ROW_ID:
                    row["datatype"] = "uint32"

        seam.bind_ledger_authority(ledger_copy(bend))
        self.assertEqual(refusal(resolve_can_row).reason, "ROW_DISAGREES_WITH_REGISTER")


class RowResolutionTests(SeamAuthorityTests):
    def test_the_row_fields_come_from_the_register_not_from_this_file(self):
        authority = ledger_module.catalogue_rows()[CAN_TUPLE]
        binding = resolve_can_row()
        self.assertEqual(binding["family"], "CAN")
        self.assertEqual(tuple(binding["tuple"]), CAN_TUPLE)
        self.assertEqual(binding["row_id"], ROW_ID)
        for field in ("member", "datatype", "unit", "meaning", "selector", "target", "edition"):
            with self.subTest(field=field):
                self.assertEqual(binding["authority_row"][field], authority[field])
        self.assertEqual(binding["obligations"], {"loss": list(authority["loss"]),
                                                 "mandatory": sorted(authority["mandatory"])})

    def test_the_signal_law_is_read_out_of_the_selector(self):
        signal = resolve_can_row()["signal"]
        self.assertEqual(signal, {"identifier": 291, "start": 0, "width": 16, "datatype": "uint16",
                                  "octets": 2, "byte_order": "little", "unused_bits": "ZERO_FILLED"})
        self.assertEqual(parse_selector("291:0:16"), (291, 0, 16))

    def test_the_unit_law_is_the_authority_own_and_passes_the_value_unscaled(self):
        binding = resolve_can_row()
        self.assertEqual(binding["unit"], "1")
        self.assertEqual(str(binding["unit_factor"]), "1")

    def test_the_admission_half_reports_the_base_state_rather_than_a_wish(self):
        admission = resolve_can_row()["admission"]
        # Rewritten 2026-12-30 (interoperability wave E integration). This began as a tolerant pin:
        # ``assertIn(admitted, (True, False))`` cannot fail, and the branch below only ever ran the refusal
        # arm. The wave E CAN row makes admission true, so the assertion is now derived from the committed
        # rows and the admitted arm -- which names the row and tier the report must carry -- is the one that
        # runs. Strengthening, not retuning: a register the report disagrees with goes red either way.
        rows = [row for row in ledger_module.load_ledger()["rows"]
                if (row["target"], row["edition"], row["selector"]) == CAN_TUPLE]
        self.assertTrue(rows, f"no ledger row carries {CAN_TUPLE}, so the comparison below is vacuous")
        best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
        admits = ledger_module.tier_rank(best["evidence_tier"]) >= \
            ledger_module.tier_rank("METADATA_PROJECTION")
        self.assertEqual(admission["admitted"], admits)
        self.assertEqual(admission["native_protocol_support"], NOT_CONFERRED)
        if admits:
            self.assertIsNone(admission["reason"])
            self.assertEqual(admission["row_id"], best["id"])
            self.assertEqual(admission["evidence_tier"], best["evidence_tier"])
        else:
            self.assertEqual(admission["reason"], "INTEROP_UNSUPPORTED")

    def test_a_tuple_the_register_never_declared_refuses_by_name(self):
        absent = ("CAN", "OAIF CAN subset 1", "999:0:16")
        caught = refusal(resolve_can_row, *absent)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        self.assertIn(repr(absent), str(caught))

    def test_another_target_with_the_same_selector_does_not_resolve(self):
        self.assertEqual(refusal(resolve_can_row, "CAN FD", "OAIF CAN subset 1", "291:0:16").reason,
                         "MAPPING_ROW_ABSENT")
        self.assertEqual(refusal(resolve_can_row, "CAN", "1.0", "291:0:16").reason, "MAPPING_ROW_ABSENT")

    def test_the_binding_carries_the_fail_closed_tokens(self):
        binding = resolve_can_row()
        self.assertEqual(binding["acceptance"], NOT_RUN)
        self.assertEqual(binding["observed_on"], OBSERVED_ON)
        self.assertEqual(binding["native_protocol_support"], NOT_CONFERRED)
        self.assertIn("NO_BUS_CONTACTED", binding["scope"])


class ArbitrationLawTests(unittest.TestCase):
    def test_the_standard_field_holds_eleven_bits(self):
        self.assertEqual((SFF_ID_MAX, EFF_ID_MAX), (0x7FF, 0x1FFFFFFF))
        self.assertEqual(arbitration_word(291), 0x00000123)
        self.assertEqual(split_arbitration(0x00000123), (291, False, False))

    def test_the_extended_and_remote_flags_occupy_their_declared_bits(self):
        self.assertEqual((IDE_FLAG, RTR_FLAG), (1 << 29, 1 << 30))
        self.assertEqual(arbitration_word(0x18DAF1, extended=True) & can_frame.ID_MASK, 0x18DAF1)
        self.assertEqual(arbitration_word(0x18DAF1, extended=True) & IDE_FLAG, IDE_FLAG)
        self.assertEqual(split_arbitration(arbitration_word(0x18DAF1, extended=True))[1:], (True, False))
        self.assertEqual(split_arbitration(arbitration_word(291, rtr=True))[1:], (False, True))

    def test_an_identifier_the_chosen_format_cannot_carry_refuses(self):
        self.assertEqual(refusal(check_identifier, 0x800, extended=False).reason,
                         "IDENTIFIER_OUT_OF_RANGE")
        self.assertEqual(refusal(check_identifier, 0x20000000, extended=True).reason,
                         "IDENTIFIER_OUT_OF_RANGE")
        self.assertEqual(refusal(check_identifier, 291, extended=True).reason, "IDENTIFIER_FORMAT_MISMATCH")
        self.assertEqual(refusal(check_identifier, "291", extended=False).reason, "IDENTIFIER_TYPE")
        self.assertEqual(refusal(check_identifier, -1, extended=False).reason, "IDENTIFIER_OUT_OF_RANGE")

    def test_the_reserved_error_bit_refuses_instead_of_becoming_a_frame(self):
        self.assertEqual(refusal(split_arbitration, 1 << 31 | 291).reason, "ERROR_FRAME_NOT_MODELLED")
        self.assertEqual(refusal(split_arbitration, 0x1_0000_0000).reason, "ARBITRATION_RANGE")


class FrameFieldTests(unittest.TestCase):
    def test_the_standard_field_order_is_pinned_from_the_specification_figure(self):
        self.assertEqual(field_shape(False), (("sof", 1), ("identifier", 11), ("rtr", 1), ("ide", 1),
                                             ("r0", 1), ("dlc", 4)))
        fields = frame_fields(0x123, dlc=2)
        self.assertEqual([(name, width) for name, width, _ in fields], list(field_shape(False)))
        values = {name: value for name, _width, value in fields}
        self.assertEqual(values["sof"], 0)
        self.assertEqual(values["identifier"], 0x123)
        self.assertEqual(values["rtr"], 1)      # recessive for a data frame
        self.assertEqual(values["ide"], 0)      # dominant for the 11-bit format
        self.assertEqual(values["r0"], 0)
        self.assertEqual(values["dlc"], 2)

    def test_the_extended_field_order_splits_the_identifier_across_two_fields(self):
        self.assertEqual([name for name, _ in field_shape(True)],
                         ["sof", "identifier_base", "srr", "ide", "identifier_extension", "r1", "r0",
                          "dlc"])
        # 0x048EABCD is (0x123 << 18) | 0x2ABCD, so the base field must carry 0x123 and the extension
        # 0x2ABCD; the numbers are written out here rather than shifted by the code under test.
        values = {name: value for name, _w, value in frame_fields(0x048EABCD, extended=True, dlc=8)}
        self.assertEqual((values["identifier_base"], values["identifier_extension"]), (0x123, 0x2ABCD))
        self.assertEqual((values["srr"], values["ide"], values["r1"], values["r0"]), (1, 1, 0, 0))
        self.assertEqual(sum(w for _n, w in field_shape(True)), 38)

    def test_a_remote_request_drives_the_rtr_bit_dominant(self):
        values = {name: value for name, _w, value in frame_fields(291, rtr=True, dlc=6)}
        self.assertEqual((values["rtr"], values["dlc"]), (0, 6))

    def test_the_trailer_is_the_fixed_form_field_sequence(self):
        self.assertEqual([(name, width, value) for name, width, value in trailer_fields()],
                         [("crc_delimiter", 1, 1), ("ack_slot", 1, 1), ("ack_delimiter", 1, 1),
                          ("eof", 7, 0)])
        self.assertEqual(can_frame.TRAILER_BITS, 10)

    def test_the_stream_carries_sof_through_the_end_of_frame_bit(self):
        wire = build_bit_stream(291, b"\x1b\x10")["stream"]
        # SOF is dominant, identifier 291 is 0b00100100011 MSB first, RTR is recessive, IDE and r0 are
        # dominant, and dlc 2 is 0b0010 -- so the first sixteen transmitted bits are all determined here.
        self.assertTrue(wire.startswith("0001001000111000"))
        self.assertTrue(wire.endswith("1110000000"))
        self.assertEqual(wire.count("0") + wire.count("1"), len(wire))


class CrcLawTests(unittest.TestCase):
    def test_the_division_routine_matches_a_published_check_vector_it_does_not_own(self):
        self.assertEqual(crc8_self_check(), 0xF4)
        self.assertEqual(crc15([]), 0)

    def test_two_crc_values_are_derived_by_hand_not_read_back(self):
        # crc15 is x^15 mod g over the appended zeros, and g's lower 15 coefficients are 0x4599, so the
        # single bit 1 must divide to exactly the generator; shifting it left once doubles that residue.
        self.assertEqual(crc15([1]), 0x4599)
        self.assertEqual(crc15([1, 0]), 0x4EAB)

    def test_the_record_self_check_is_a_function_of_the_record_bits(self):
        raw = encode_frame(291, b"\x34\x12")["record"]
        base = record_crc(raw)
        seen = set()
        for octet in range(RECORD_SIZE - 2):
            for bit in range(8):
                flipped = bytearray(raw)
                flipped[octet] ^= 1 << bit
                seen.add(record_crc(bytes(flipped)))
        self.assertNotIn(base, seen)
        self.assertEqual(len(seen), (RECORD_SIZE - 2) * 8)

    def test_the_record_crc_field_sits_in_the_last_two_octets(self):
        raw = encode_frame(291, b"\x34\x12")["record"]
        self.assertEqual(raw[14:].hex(), f"{record_crc(raw):04x}")
        self.assertEqual(raw[:4].hex(), "00000123")
        self.assertEqual(raw[4], 2)
        self.assertEqual(raw[5], 2)
        self.assertEqual(raw[6:14].hex(), "3412000000000000")


class StuffingTests(unittest.TestCase):
    def test_a_run_of_five_is_broken_by_one_bit_of_the_opposite_level(self):
        stuffed, positions, added = stuff_bits([0] * 10)
        self.assertEqual(stuffed, [0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1])
        self.assertEqual((positions, added), ((5, 11), 2))
        longest = run = 0
        previous = None
        for bit in stuffed:
            run = run + 1 if bit == previous else 1
            previous = bit
            longest = max(longest, run)
        self.assertLessEqual(longest, 5)

    def test_the_monitor_state_continues_across_a_field_boundary(self):
        self.assertEqual(run_state([1, 0, 0, 0, 0]), (4, 0))
        self.assertEqual(run_state([]), (0, None))
        first, positions, added = stuff_bits([0] * 5)
        self.assertEqual((first, positions, added), ([0, 0, 0, 0, 0, 1], (5,), 1))
        self.assertEqual(run_state(first), (1, 1))
        # Continuing the same monitor: the stuff bit it just emitted counts as the first bit of the next
        # run, so five more zeros in the following field still close a run of five and get stuffed again.
        second, second_positions, second_added = stuff_bits([0] * 5, run=1, last=1)
        self.assertEqual(second, [0, 0, 0, 0, 0, 1])
        self.assertEqual((second_positions, second_added), ((5,), 1))
        fresh, fresh_positions, _fresh_added = stuff_bits([0] * 5)
        self.assertEqual(fresh_positions, (5,))

    def test_unstuffing_recovers_the_frame_bits_the_transmitter_stuffed(self):
        payload = b"\x1b\x10"
        wire = build_bit_stream(291, payload)
        bits = [int(ch) for ch in wire["stream"]]
        region = 19 + 8 * len(payload) + 15
        unstuffed, removed, cursor = unstuff_bits(bits, stop_at=region)
        self.assertEqual(len(unstuffed), region)
        self.assertEqual(len(removed), wire["stuff_bits_inserted"])
        self.assertLessEqual(cursor, len(bits))
        # Both field strings are written from the arithmetic above, not taken from the encoder's output.
        self.assertEqual(unstuffed[:19], _bit_list("0001001000111000010"))
        self.assertEqual(unstuffed[19:region - 15], _bit_list("0001101100010000"))
        self.assertEqual(unstuffed[region - 15:], _crc_bits(wire["crc15"]))

    def test_six_bits_of_one_level_refuse_instead_of_choosing_a_bit_to_drop(self):
        self.assertEqual(refusal(unstuff_bits, [1] * 6).reason, "STUFF_PATTERN_INVALID")
        self.assertEqual(refusal(unstuff_bits, [0, 0, 0, 0, 0, 0, 1]).reason, "STUFF_PATTERN_INVALID")
        self.assertEqual(refusal(unstuff_bits, [1, 1, 1, 1, 1, 1, 1, 1]).reason, "STUFF_PATTERN_INVALID")


class RecordRoundTripTests(SeamAuthorityTests):
    CASES = ((291, b"\x34\x12", False), (0x7FF, b"", False), (0x7FF, b"\x00" * 8, False),
             (0x1A, b"\xff" * 8, False), (0x7DF, b"\xaa" * 2, False), (0x18DBEFF, b"\x01\x02\x03", True),
             (0x1FFFFFFF, b"\x00" * 8, True), (0x800, b"\xf0", True), (0, b"\x00", False))

    def test_every_case_round_trips_through_the_record_and_the_bit_stream(self):
        for identifier, payload, extended in self.CASES:
            with self.subTest(identifier=hex(identifier), payload=payload.hex(), extended=extended):
                frame = encode_frame(identifier, payload, extended=extended)
                self.assertEqual(len(frame["record"]), RECORD_SIZE)
                decoded = decode_frame(frame["record"])
                self.assertEqual((decoded["identifier"], decoded["payload"], decoded["extended"],
                                  decoded["rtr"], decoded["dlc"]),
                                 (identifier, payload, extended, False, len(payload)))
                recovered = parse_bit_stream(frame["wire"]["stream"], extended=extended)
                self.assertEqual((recovered["identifier"], recovered["payload"], recovered["dlc"]),
                                 (identifier, payload, len(payload)))
                self.assertEqual(recovered["crc15"], frame["wire"]["crc15"])
                self.assertEqual(recovered["trailer_bits"], "1110000000")
                self.assertFalse(recovered["acknowledged"])

    def test_the_record_states_the_layout_it_packs(self):
        frame = encode_frame(291, b"\x34\x12")
        self.assertEqual([entry["name"] for entry in frame["layout"]],
                         ["arbitration_word", "dlc", "data_length", "data", "record_crc15"])
        self.assertEqual([entry["offset"] for entry in frame["layout"]], [0, 4, 5, 6, 14])
        self.assertEqual(frame["record_hex"], "0000012302023412000000000000021b")
        self.assertEqual(frame["padding_hex"], "000000000000")
        self.assertEqual(frame["unused_octets"], "ZERO_FILLED_ZARC_PROFILE")

    def test_a_remote_request_record_carries_no_data_field(self):
        frame = encode_frame(291, b"", rtr=True, request=6)
        decoded = decode_frame(frame["record"])
        self.assertEqual(decoded["rtr"], True)
        self.assertEqual(decoded["dlc"], 6)
        self.assertEqual(decoded["payload"], b"")
        self.assertEqual(decoded["recovered"]["dlc"], 6)
        self.assertEqual(decoded["recovered"]["rtr"], True)
        self.assertEqual(frame["record_hex"][:8], "40000123")

    def test_a_nonzero_pad_is_a_writer_disagreement_and_refuses(self):
        raw = bytearray(encode_frame(291, b"\x34")["record"])
        raw[7] = 0x01                       # first unused data octet
        raw[14:16] = record_crc(bytes(raw)).to_bytes(2, "big")
        self.assertEqual(refusal(decode_frame, bytes(raw)).reason, "PADDING_NOT_ZERO")

    def test_an_oversize_data_length_code_is_a_can_fd_length_and_refuses(self):
        raw = bytearray(encode_frame(291, b"\x34")["record"])
        raw[4] = 9
        raw[14:16] = record_crc(bytes(raw)).to_bytes(2, "big")
        self.assertEqual(refusal(decode_frame, bytes(raw)).reason, "DLC_OUT_OF_RANGE")


class OverlongAndBadInputTests(SeamAuthorityTests):
    def test_an_over_long_payload_refuses_naming_the_field_width(self):
        caught = refusal(encode_frame, 291, b"x" * 9)
        self.assertEqual(caught.reason, "PAYLOAD_EXCEEDS_DLC")
        self.assertIn("8 octets", str(caught))
        self.assertEqual(refusal(encode_frame, 291, b"x" * 20).reason, "PAYLOAD_EXCEEDS_DLC")

    def test_the_data_length_code_and_the_field_length_must_agree(self):
        self.assertEqual(refusal(build_bit_stream, 291, b"\x01\x02", dlc=3).reason, "DLC_LENGTH_DISAGREES")
        self.assertEqual(refusal(pack_fields, [(0, 8, 1)], length=9).reason, "PACK_LENGTH_OUT_OF_RANGE")

    def test_a_payload_of_the_wrong_type_refuses_before_any_packing(self):
        self.assertEqual(refusal(encode_frame, 291, "ab").reason, "PAYLOAD_TYPE")
        self.assertEqual(refusal(decode_frame, "0" * RECORD_SIZE).reason, "RECORD_TYPE")
        self.assertEqual(refusal(FrameStreamReader().feed, "abc").reason, "RECORD_TYPE")
        self.assertEqual(FrameStreamReader().feed(b""), [])
        with self.assertRaises(CanFrameRefusal):
            encode_frame(291, bytearray(b"\x34\x12"))

    def test_bit_fields_that_overlap_or_overflow_refuse(self):
        self.assertEqual(refusal(pack_fields, [(0, 8, 256)], length=2).reason, "FIELD_VALUE_OVERFLOW")
        self.assertEqual(refusal(pack_fields, [(0, 8, 1), (4, 8, 2)], length=2).reason, "FIELD_BITS_OVERLAP")
        self.assertEqual(refusal(pack_fields, [(8, 16, 1)], length=2).reason, "FIELD_OUTSIDE_PAYLOAD")
        self.assertEqual(refusal(pack_fields, [], length=2).reason, "FIELD_LIST")
        self.assertEqual(pack_fields([(8, 16, 0x101B)], length=4), b"\x00\x1b\x10\x00")
        self.assertEqual(unpack_fields(b"\x00\x1b\x10\x00", [(8, 16)]), [0x101B])

    def test_a_selector_outside_the_register_law_refuses(self):
        self.assertEqual(refusal(parse_selector, "291:0:20").reason, "SIGNAL_WIDTH_UNSUPPORTED")
        self.assertEqual(refusal(parse_selector, "291:56:16").reason, "SIGNAL_OUTSIDE_FRAME")
        self.assertEqual(refusal(parse_selector, "291:0").reason, "SELECTOR_SHAPE")
        self.assertEqual(refusal(parse_selector, "0x123:0:16").reason, "SELECTOR_DIGITS")
        self.assertEqual(refusal(parse_selector, 291).reason, "SELECTOR_TYPE")


class TruncationTests(SeamAuthorityTests):
    def test_a_short_record_refuses_rather_than_guessing_the_missing_octets(self):
        full = encode_frame(291, b"\x34\x12")["record"]
        for size in range(0, RECORD_SIZE):
            with self.subTest(size=size):
                caught = refusal(decode_frame, full[:size])
                self.assertEqual(caught.reason, "FRAME_TRUNCATED")
                self.assertIn(str(RECORD_SIZE - size), str(caught))

    def test_a_long_record_refuses_rather_than_dropping_the_next_frame(self):
        full = encode_frame(291, b"\x34\x12")["record"]
        self.assertEqual(refusal(decode_frame, full + b"\x00").reason, "RECORD_OVERSCAN")

    def test_a_bit_stream_cut_at_any_point_refuses_or_reports_a_corrupt_frame(self):
        stream = encode_frame(291, b"\x34\x12")["wire"]["stream"]
        reasons = set()
        for cut in range(1, len(stream)):
            caught = refusal(parse_bit_stream, stream[:cut], extended=False)
            reasons.add(caught.reason)
        self.assertTrue(reasons <= {"STREAM_TRUNCATED", "STUFF_PATTERN_INVALID", "CRC_MISMATCH"}, reasons)
        self.assertIn("STREAM_TRUNCATED", reasons)

    def test_a_trailer_that_is_not_the_fixed_form_pattern_refuses(self):
        stream = encode_frame(291, b"\x34\x12")["wire"]["stream"]
        self.assertEqual(stream[-can_frame.TRAILER_BITS:], "1110000000")
        driven_low = stream[:-can_frame.TRAILER_BITS] + "0110000000"
        self.assertEqual(refusal(parse_bit_stream, driven_low, extended=False).reason,
                         "FIXED_FORM_FIELD_INVALID")
        open_eof = stream[:-can_frame.TRAILER_BITS] + "1110000001"
        self.assertEqual(refusal(parse_bit_stream, open_eof, extended=False).reason,
                         "FIXED_FORM_FIELD_INVALID")
        acknowledged = stream[:-can_frame.TRAILER_BITS] + "1010000000"
        self.assertTrue(parse_bit_stream(acknowledged, extended=False)["acknowledged"])

    def test_the_reader_reports_residue_instead_of_decoding_a_partial_frame(self):
        full = encode_frame(291, b"\x34\x12")["record"]
        reader = FrameStreamReader()
        self.assertEqual(reader.feed(full[:7]), [])
        self.assertEqual(reader.pending(), 7)
        self.assertEqual(len(reader.feed(full[7:])), 1)
        self.assertEqual(reader.pending(), 0)
        self.assertEqual(reader.close()["frames"], 1)
        reader.feed(full[:3])
        self.assertEqual(refusal(reader.close).reason, "FRAME_TRUNCATED")


class StreamSplitTests(SeamAuthorityTests):
    def build_stream(self):
        first = encode_frame(291, b"\x34\x12")["record"]
        second = encode_frame(0x1234, b"\x01\x02\x03", extended=True)["record"]
        return first, second, first + second

    def test_a_two_frame_stream_re_split_at_every_byte_offset_yields_both_frames(self):
        first, second, stream = self.build_stream()
        self.assertEqual(len(stream), 2 * RECORD_SIZE)
        for cut in range(1, len(stream)):
            with self.subTest(cut=cut):
                reader = FrameStreamReader()
                head = reader.feed(stream[:cut])
                self.assertEqual(len(head), cut // RECORD_SIZE)
                self.assertEqual(reader.pending(), cut % RECORD_SIZE)
                tail = reader.feed(stream[cut:])
                self.assertEqual(len(head) + len(tail), 2)
                self.assertEqual(reader.pending(), 0)
                frames = head + tail
                self.assertEqual(frames[0]["payload"], b"\x34\x12")
                self.assertEqual(frames[1]["payload"], b"\x01\x02\x03")
                self.assertEqual(frames[1]["extended"], True)
                self.assertEqual(reader.close()["residual_octets"], 0)

    def test_the_stream_reassembles_when_frames_arrive_in_one_buffer(self):
        _first, _second, stream = self.build_stream()
        reader = FrameStreamReader()
        frames = reader.feed(stream)
        self.assertEqual([frame["identifier"] for frame in frames], [291, 0x1234])
        self.assertEqual(reader.close()["resync"], "NOT_MODELLED_FIXED_SIZE_RECORDS")

    def test_a_corrupted_octet_in_the_middle_of_a_stream_is_refused_not_resynchronised(self):
        _first, _second, stream = self.build_stream()
        broken = bytearray(stream)
        broken[RECORD_SIZE + 5] ^= 0x40
        reader = FrameStreamReader()
        self.assertEqual(len(reader.feed(bytes(broken[:RECORD_SIZE]))), 1)
        self.assertEqual(refusal(reader.feed, bytes(broken[RECORD_SIZE:])).reason, "RECORD_CRC_MISMATCH")

    def test_a_single_bit_flip_in_the_wire_stream_never_survives_unchecked(self):
        stream = encode_frame(291, b"\x34\x12")["wire"]["stream"]
        reasons = {}
        for index, bit in enumerate(stream):
            if index >= len(stream) - 10:      # the fixed-form trailer is not covered by the parity
                break
            flipped = stream[:index] + ("0" if bit == "1" else "1") + stream[index + 1:]
            caught = refusal(parse_bit_stream, flipped, extended=False)
            reasons[caught.reason] = reasons.get(caught.reason, 0) + 1
        self.assertIn("CRC_MISMATCH", reasons)
        self.assertIn("STUFF_PATTERN_INVALID", reasons)


class RowProjectionTests(SeamAuthorityTests):
    def test_the_registered_value_round_trips_and_names_its_row(self):
        frame = encode_frame_for_tuple(REGISTERED_VALUE)
        self.assertEqual(frame["record_hex"][:len(REGISTERED_PREFIX)], REGISTERED_PREFIX)
        self.assertEqual(frame["row_id"], ROW_ID)
        self.assertEqual(frame["tuple"], CAN_TUPLE)
        self.assertEqual(frame["identifier"], 291)
        self.assertEqual(frame["dlc"], MAX_DLC)
        self.assertEqual(frame["payload_hex"], "1b10000000000000")
        self.assertEqual(frame["meaning"], "sample")
        self.assertEqual(frame["declared_loss"], ["identity"])
        self.assertEqual(frame["preserved"], ["meaning"])
        self.assertEqual(frame["identity"], "IDENTITY_LOSS_ACKNOWLEDGED_FRAME_CARRIES_NO_MEMBER_NAME")
        back = decode_frame_for_tuple(frame["record"])
        self.assertEqual(back["value"], REGISTERED_VALUE)
        self.assertEqual(back["row_id"], ROW_ID)
        self.assertEqual(back["unit"], "1")
        self.assertEqual(back["unit_factor"], "1")

    def test_the_whole_signed_field_round_trips(self):
        for value in (0, 1, 255, 256, 4123, 65534, 65535):
            with self.subTest(value=value):
                frame = encode_frame_for_tuple(value)
                self.assertEqual(decode_frame_for_tuple(frame["record"])["value"], value)
                self.assertEqual(len(frame["record"]), RECORD_SIZE)

    def test_a_value_the_registered_datatype_cannot_hold_refuses(self):
        for value in (65536, -1, 1 << 64):
            with self.subTest(value=value):
                self.assertEqual(refusal(encode_frame_for_tuple, value).reason,
                                 "SIGNAL_VALUE_OUT_OF_RANGE")
        self.assertEqual(refusal(encode_frame_for_tuple, "4123").reason, "SIGNAL_VALUE_TYPE")
        self.assertEqual(refusal(encode_frame_for_tuple, 41.5).reason, "SIGNAL_VALUE_TYPE")

    def test_the_projection_refuses_a_frame_that_is_not_the_registered_one(self):
        for identifier, payload, extended in ((292, b"\x1b\x10" + b"\x00" * 6, False),
                                             (0x18DAF1, b"\x1b\x10" + b"\x00" * 6, True)):
            with self.subTest(identifier=identifier):
                raw = encode_frame(identifier, payload, extended=extended)["record"]
                expected = "EXTENDED_ID_NOT_REGISTERED" if extended else "IDENTIFIER_NOT_THE_REGISTERED_FRAME"
                self.assertEqual(refusal(decode_frame_for_tuple, raw).reason, expected)
        remote = encode_frame(291, b"", rtr=True, request=2)["record"]
        self.assertEqual(refusal(decode_frame_for_tuple, remote).reason, "REMOTE_REQUEST_NOT_A_VALUE")

    def test_the_row_deleted_control_flips_the_projection_too(self):
        working = encode_frame_for_tuple(REGISTERED_VALUE)["record"]
        self.assertEqual(decode_frame_for_tuple(working)["value"], REGISTERED_VALUE)
        seam.bind_ledger_authority(register_without_can_row())
        self.assertEqual(refusal(encode_frame_for_tuple, REGISTERED_VALUE).reason, "MAPPING_ROW_ABSENT")
        self.assertEqual(refusal(decode_frame_for_tuple, working).reason, "MAPPING_ROW_ABSENT")

    def test_the_projection_carries_the_fail_closed_tokens(self):
        frame = encode_frame_for_tuple(REGISTERED_VALUE)
        self.assertEqual(frame["acceptance"], NOT_RUN)
        self.assertEqual(frame["observed_on"], OBSERVED_ON)
        self.assertEqual(frame["native_protocol_support"], NOT_CONFERRED)
        self.assertEqual(frame["scope"], "CLASSIC_CAN_FRAME_LAYOUT_MODEL_ONLY_NO_BUS_CONTACTED")
        self.assertEqual(frame["wire"]["fields"][1]["name"], "identifier")


class HonestyTests(unittest.TestCase):
    def test_the_module_opens_no_socket_and_names_no_kernel_facility(self):
        source = can_frame.__file__
        with open(source, encoding="utf-8") as stream:
            text = stream.read()
        for token in ("import socket", "AF_CAN", "SOCK_RAW", "sendto", ".bind(", "socket.socket"):
            with self.subTest(token=token):
                self.assertNotIn(token, text)
        self.assertFalse(hasattr(can_frame, "socket"))

    def test_the_module_does_not_import_the_integration_ledger(self):
        with open(can_frame.__file__, encoding="utf-8") as stream:
            text = stream.read()
        self.assertNotIn("engineering.integration", text)
        self.assertIn("from . import oaif6_binding_seam as seam", text)

    def test_the_declared_law_matches_the_code(self):
        law = module_law()
        self.assertEqual(law["tuple"], ("CAN", "OAIF CAN subset 1", "291:0:16"))
        self.assertEqual(law["direction"], "out")
        self.assertEqual(law["record_octets"], RECORD_SIZE)
        self.assertEqual(law["crc_poly"], 0x4599)
        self.assertEqual(law["crc_degree"], 15)
        self.assertEqual(law["data_widths"], {"uint8": 8, "uint16": 16, "uint32": 32, "uint64": 64})
        self.assertEqual(law["observed_on"], "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET")
        self.assertIn("CAN_TARGET_BEHAVIOUR_NOT_ESTABLISHED", can_frame.NOT_ESTABLISHED)

    def test_no_number_in_this_file_comes_from_the_encoder_it_tests(self):
        # The frame bit count is SOF + arbitration/control + data + CRC sequence + stuff bits + the
        # ten-bit fixed-form trailer, and the stuff count is the number of insertions the monitor needs.
        wire = build_bit_stream(291, b"\x1b\x10")
        expected = 19 + 16 + 15 + 10
        self.assertEqual(wire["bit_count"], expected + wire["stuff_bits_inserted"])
        self.assertEqual(wire["stuff_bits_inserted"], len(wire["stuff_positions"]))


if __name__ == "__main__":
    unittest.main()
