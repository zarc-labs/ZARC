# SPDX-License-Identifier: Apache-2.0
"""Executes the LIN frame, signal, schedule and Edition 6 tuple model in this repository.

Every byte asserted here was computed by hand from the laws the module states, not read back
from the module, so a codec that merely agrees with itself cannot pass. The Edition 6 numbers
come from the ledger and the pinned catalogue at call time; no selector, unit or meaning in
this file is a remembered literal. Nothing here touches a bus, a clock or a transceiver: the
model's whole claim is that ZARC wrote bytes and ZARC read them back, which is why the tier is
in-process exchange and not target behavior.
"""
from decimal import Decimal
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import (
    catalogue_rows, check_frame_selector, load_ledger, schema_target_vocabulary)
from engineering.platform import automotive_binding
from engineering.simulation import lin as legacy_lin
from engineering.simulation import oaif6_lin_frame as model
from engineering.simulation import oaif6_lin_projection as projection_model
from engineering.simulation.oaif6_lin_frame import run_schedule, tuple_row
from engineering.simulation.oaif6_lin_projection import (
    decode_projection, encode_projection, register_tuple_row, registered_round_trip,
    registered_tuple, round_trip)

ROW_ID = "E6I-04-LIN"

#: The projection layer reaches the Edition 6 register through an adopted authority rather than an
#: import, because ``docs/architecture/package-layering.json`` pins the ``simulation->integration``
#: edge at the eight statements the tree measures. This is the moment the real register is handed over;
#: :class:`EditionSixRegisterSeamTests` unbinds it to prove the refusal that follows is a real branch.
projection_model.bind_mapping_register(ledger_module)


def ledger_row(row_id: str) -> dict:
    """The ledger's own row for `row_id`, read at call time from the committed document."""
    return next(row for row in load_ledger()["rows"] if row.get("id") == row_id)


def refusal_token(action) -> str:
    """Run `action`, insist it refused, and hand back the machine token it named."""
    try:
        action()
    except model.LinRefusal as refusal:
        return refusal.reason
    raise AssertionError("expected a LinRefusal and the call returned normally")


def refusal_of(action) -> model.LinRefusal:
    """Run `action`, insist it refused, and hand back the refusal so its operand text is readable.

    The census predicate that counted a token as untested was textual, so a docstring that names a
    token would have satisfied it. Nothing here is satisfied by a name: every case drives an input to
    the guard and then reads the refusal, so a guard that stops firing fails the test and a guard that
    swaps its token for a neighbour's fails the token assertion.
    """
    try:
        action()
    except model.LinRefusal as refusal:
        return refusal
    raise AssertionError("expected a LinRefusal and the call returned normally")


class IdentifierParityTests(unittest.TestCase):
    def test_both_parity_laws_are_computed_separately(self):
        # Identifier 5 is 0b000101: P0 = ID0^ID1^ID2^ID4 = 1^0^1^0 = 0,
        # P1 = ~(ID1^ID3^ID4^ID5) = ~(0^0^0^0) = 1, so PID = 0b10_000101 = 0x85.
        self.assertEqual((model.parity_p0(5), model.parity_p1(5)), (0, 1))
        self.assertEqual(model.protected_identifier(5), 0x85)

    def test_exact_pid_bytes_for_six_identifiers(self):
        expected = {0: 0x80, 1: 0xC1, 2: 0x42, 5: 0x85, 17: 0x11, 34: 0xE2}
        for frame_id, pid in expected.items():
            self.assertEqual(model.protected_identifier(frame_id), pid, f"identifier {frame_id}")

    def test_diagnostic_identifiers_have_legal_parity_images(self):
        self.assertEqual((model.protected_identifier(60), model.protected_identifier(61)),
                         (0x3C, 0x7D))

    def test_no_identifier_maps_to_a_reserved_pid_byte(self):
        produced = {model.protected_identifier(frame_id) for frame_id in range(64)}
        self.assertFalse(produced & set(model.RESERVED_PIDS),
                         "the parity map generated a reserved identifier byte")

    def test_reserved_pid_bytes_refuse_on_reception(self):
        for pid in model.RESERVED_PIDS:
            self.assertEqual(refusal_token(lambda pid=pid: model.identifier_from_pid(pid)),
                             "PID_RESERVED")
            frame = bytes([model.SYNC_FIELD, pid, 0x00, 0x46])
            self.assertEqual(
                refusal_token(lambda frame=frame: model.decode_frame(frame, frame_id=17,
                                                                     mode="classic")),
                "PID_RESERVED")

    def test_a_wrong_parity_byte_refuses_as_parity_not_as_mismatch(self):
        self.assertEqual(refusal_token(lambda: model.identifier_from_pid(0x10)),
                         "PID_PARITY_MISMATCH")

    def test_pid_round_trips_back_to_the_identifier(self):
        for frame_id in range(62):
            self.assertEqual(model.identifier_from_pid(model.protected_identifier(frame_id)),
                             frame_id)

    def test_out_of_domain_identifiers_refuse(self):
        for bad in (64, -1, True, "17"):
            self.assertIn(refusal_token(lambda bad=bad: model.protected_identifier(bad)),
                          {"PID_DOMAIN_INVALID", "SIGNAL_VALUE_OUT_OF_RANGE"})

    def test_the_parity_map_is_total_so_62_and_63_have_bytes_of_their_own(self):
        """Pin the fact that falsified the old comment, so it cannot come back as a claim.

        The module used to say "62 and 63 fall out of the parity map into the reserved PID pair".
        They do not: their parity-correct PIDs are 0xFE and 0xBF, which is why the ``PID_RESERVED``
        guard let them through and why the allocation needs its own law rather than a nicer comment.
        """
        self.assertEqual((model.protected_identifier(62), model.protected_identifier(63)),
                         (0xFE, 0xBF))
        for frame_id in model.RESERVED_FUTURE_FRAME_IDS:
            self.assertNotIn(model.protected_identifier(frame_id), model.RESERVED_PIDS)
        self.assertEqual(model.RESERVED_FUTURE_FRAME_IDS, (62, 63))

    def test_the_allocation_is_the_identifiers_plus_the_diagnostic_pair(self):
        self.assertEqual(model.ALLOCATED_FRAME_IDS,
                         frozenset(range(60)) | frozenset(model.DIAGNOSTIC_FRAME_IDS))
        self.assertNotIn(62, model.ALLOCATED_FRAME_IDS)
        self.assertNotIn(63, model.ALLOCATED_FRAME_IDS)
        self.assertEqual(max(model.ALLOCATED_FRAME_IDS), 61)

    def test_reserved_future_identifiers_refuse_at_every_layer_that_carries_a_frame(self):
        """One law, four layers, four named refusals -- measured, not inherited from the comment."""
        for frame_id in (62, 63):
            pid = model.protected_identifier(frame_id)
            self.assertEqual(refusal_token(
                lambda frame_id=frame_id: model.encode_frame(frame_id, b"\x01")),
                "PID_DOMAIN_INVALID")
            wire = bytes([model.SYNC_FIELD, pid, 0x01, 0x00])
            self.assertEqual(refusal_token(
                lambda frame_id=frame_id, wire=wire: model.decode_frame(
                    wire, frame_id=frame_id, mode="classic")),
                "PID_DOMAIN_INVALID")
            self.assertEqual(refusal_token(
                lambda pid=pid: model.identifier_from_pid(pid)),
                "PID_DOMAIN_INVALID")
            self.assertEqual(refusal_token(
                lambda frame_id=frame_id: model.ScheduleEntry(
                    name="future_slot", slot_index=0, frame_id=frame_id, data_length=8)),
                "PID_DOMAIN_INVALID")

    def test_the_reserved_pair_refuses_as_reserved_before_it_refuses_as_unallocated(self):
        """0x7E and 0x7F carry ids 62/63 too, but the honest reason is the reserved byte itself."""
        for pid in model.RESERVED_PIDS:
            self.assertEqual((pid & 0x3F) in model.RESERVED_FUTURE_FRAME_IDS, True)
            self.assertEqual(refusal_token(lambda pid=pid: model.identifier_from_pid(pid)),
                             "PID_RESERVED")

    def test_the_frame_layer_agrees_with_the_pinned_legacy_implementation_over_the_whole_field(self):
        """``simulation/lin.py`` bounds admitted identifiers at 0..61; this module now says the same.

        Agreement is asserted as same-answer-per-identifier over all 64 values of the identifier
        field: both accept with identical bytes, or both refuse. Anything else is a divergence
        between two ZARC LIN models, which is the defect this test was written to catch.
        """
        accepted, refused = [], []
        for frame_id in range(64):
            try:
                mine = model.protected_identifier(frame_id)
                model_allocated = frame_id in model.ALLOCATED_FRAME_IDS
            except model.LinRefusal:
                self.fail(f"the parity map refused {frame_id}; it is total over 0..63")
            try:
                theirs = legacy_lin.protected_identifier(frame_id)
                legacy_accepted = True
            except ValueError:
                legacy_accepted = False
            if legacy_accepted:
                accepted.append(frame_id)
                self.assertEqual(mine, theirs, f"identifier {frame_id} encodes differently")
            else:
                refused.append(frame_id)
                self.assertFalse(model_allocated,
                                 f"identifier {frame_id} is outside the legacy domain but inside "
                                 "ALLOCATED_FRAME_IDS, so the two models disagree on the law")
        self.assertEqual(accepted, list(range(62)))
        self.assertEqual(refused, [62, 63])


class ChecksumLawTests(unittest.TestCase):
    def test_classic_checksum_frame_exact_bytes(self):
        # Frame 17 -> PID 0x11. Data 0x34 0x12: 0x34 + 0x12 = 0x46, under 256 so unchanged.
        # Full frame from the sync field: 55 11 34 12 46.
        self.assertEqual(model.classic_checksum(b"\x34\x12"), 0x46)
        self.assertEqual(model.encode_frame(17, b"\x34\x12", "classic"),
                         bytes.fromhex("5511341246"))

    def test_enhanced_checksum_frame_exact_bytes(self):
        # Same frame seeded with the PID: 0x11 + 0x46 = 0x57, so 55 11 34 12 57.
        self.assertEqual(model.enhanced_checksum(0x11, b"\x34\x12"), 0x57)
        self.assertEqual(model.encode_frame(17, b"\x34\x12", "enhanced"),
                         bytes.fromhex("5511341257"))

    def test_checksum_wraps_modulo_256(self):
        # Frame 34 -> PID 0xE2. Data F0 F0 F0 sums to 0x2D0; 0x2D0 & 0xFF = 0xD0.
        # Enhanced: 0xE2 + 0x2D0 = 0x3B2, masked to 0xB2.
        self.assertEqual(model.encode_frame(34, b"\xf0\xf0\xf0", "classic"),
                         bytes.fromhex("55e2f0f0f0d0"))
        self.assertEqual(model.encode_frame(34, b"\xf0\xf0\xf0", "enhanced"),
                         bytes.fromhex("55e2f0f0f0b2"))

    def test_eight_byte_frame_both_laws(self):
        # Frame 5 -> PID 0x85. Data 00..07 sums to 28 = 0x1C; enhanced 0x85 + 0x1C = 0xA1.
        payload = bytes(range(8))
        self.assertEqual(model.encode_frame(5, payload, "classic"),
                         bytes.fromhex("55850001020304050607" + "1c"))
        self.assertEqual(model.encode_frame(5, payload, "enhanced"),
                         bytes.fromhex("55850001020304050607" + "a1"))

    def test_sync_field_is_the_first_byte_of_every_frame(self):
        self.assertEqual(model.encode_frame(2, b"\x01", "classic")[0], 0x55)
        self.assertEqual(model.SYNC_FIELD, 0x55)

    def test_the_two_laws_differ_from_the_carry_around_module(self):
        # engineering/simulation/lin.py implements the LIN 2.0 carry-around inverted
        # checksum and emits no sync byte. Pinning the divergence here is what stops this
        # module being mistaken for a re-export of it.
        legacy = legacy_lin.encode_frame(
            legacy_lin.FrameProfile(17, 2, legacy_lin.ChecksumMode.CLASSIC), b"\x34\x12")
        self.assertEqual(legacy, bytes.fromhex("113412b9"))
        self.assertEqual(model.encode_frame(17, b"\x34\x12", "classic"),
                         bytes.fromhex("5511341246"))
        self.assertNotEqual(legacy[-1], model.classic_checksum(b"\x34\x12"))

    def test_decode_returns_the_payload_it_was_given(self):
        for frame_id, mode in ((17, "classic"), (17, "enhanced"), (34, "enhanced")):
            payload = b"\x34\x12"
            raw = model.encode_frame(frame_id, payload, mode)
            self.assertEqual(model.decode_frame(raw, frame_id=frame_id, mode=mode), payload)

    def test_wrong_checksum_type_refuses_rather_than_accepts(self):
        classic_frame = bytes.fromhex("5511341246")
        enhanced_frame = bytes.fromhex("5511341257")
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            classic_frame, frame_id=17, mode="enhanced")), "CHECKSUM_TYPE_REFUSED")
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            enhanced_frame, frame_id=17, mode="classic")), "CHECKSUM_TYPE_REFUSED")

    def test_a_checksum_matching_neither_law_is_a_plain_mismatch(self):
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            bytes.fromhex("5511341299"), frame_id=17, mode="enhanced")), "CHECKSUM_MISMATCH")

    def test_unsupported_checksum_mode_refuses(self):
        self.assertEqual(refusal_token(lambda: model.checksum_for(0x11, b"\x01", "crc")),
                         "CHECKSUM_MODE_UNSUPPORTED")
        self.assertEqual(refusal_token(lambda: model.encode_frame(17, b"\x01", "crc")),
                         "CHECKSUM_MODE_UNSUPPORTED")

    def test_data_length_zero_and_nine_refuse(self):
        self.assertEqual(refusal_token(lambda: model.encode_frame(17, b"", "classic")),
                         "DATA_LENGTH_OUT_OF_RANGE")
        self.assertEqual(refusal_token(lambda: model.encode_frame(17, bytes(9), "classic")),
                         "DATA_LENGTH_OUT_OF_RANGE")

    def test_truncated_frame_refuses_before_any_checksum_is_considered(self):
        # Three bytes of a four-byte frame: the checksum would be taken over a frame the
        # sender never transmitted, so the length check is the one that must fire.
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            bytes.fromhex("551134"), frame_id=17, mode="classic", data_length=2)),
            "FRAME_TRUNCATED")
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            bytes.fromhex("11341246"), frame_id=17, mode="classic")), "SYNC_FIELD_INVALID")
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            "5511341246", frame_id=17, mode="classic")), "FRAME_SHAPE_INVALID")
        self.assertEqual(refusal_token(lambda: model.decode_frame(
            bytes.fromhex("0011341246"), frame_id=17, mode="classic")), "SYNC_FIELD_INVALID")


class SignalPackingTests(unittest.TestCase):
    def test_signed_signal_crossing_a_byte_boundary(self):
        # start_bit 4, 12 bits, little order: cells are byte0 bits 4-7 then all of byte1,
        # and the cell at offset k carries value bit k. Value -1000 is two's complement
        # 0xC18 over 12 bits: bits 0-3 = 0b1000 land on byte0 bits 4-7 giving 0x8 in that
        # nibble, and byte0's low nibble was 0x2 -> 0x82. Bits 4-11 = 0xC1 become byte1.
        signal = model.Signal(name="steer_angle", start_bit=4, bit_count=12, signed=True,
                              factor=Decimal("0.1"), offset=Decimal("-100.0"))
        packed = model.insert_signal(b"\x02\x00", signal, -1000)
        self.assertEqual(packed, b"\x82\xc1")
        extracted = model.extract_signal(packed, signal)
        self.assertEqual(extracted["raw"], 0xC18)
        self.assertEqual(extracted["value"], -1000)
        self.assertEqual(extracted["physical"], Decimal("-200.0"))
        self.assertEqual(model.raw_from_physical(signal, Decimal("-200.0")), 0xC18)
        self.assertEqual(signal.high_bit, 15)

    def test_big_endian_signal_exact_bytes(self):
        # start_bit 15, 16 bits, big order: the MSB sits at byte1 bit7 and significance
        # descends to byte1 bit0, then resumes at byte2 bit7. Value 0x1234 therefore
        # writes byte1 = 0x12 and byte2 = 0x34, leaving bytes 0 and 3 untouched.
        signal = model.Signal(name="wheel_count", start_bit=15, bit_count=16, byte_order="big")
        packed = model.insert_signal(bytes(4), signal, 0x1234)
        self.assertEqual(packed, b"\x00\x12\x34\x00")
        self.assertEqual(model.extract_signal(packed, signal)["raw"], 0x1234)

    def test_cells_agree_with_the_platform_register_layout_law(self):
        # The pinned LIN register row names no byte order, so ZARC states one; both legs
        # must walk the same cells or the two reports would disagree about one signal.
        for start, width, order in ((4, 12, "little"), (15, 16, "big"), (0, 8, "big"),
                                    (7, 17, "little")):
            mine = model.Signal(name="probe_signal", start_bit=start, bit_count=width,
                                byte_order=order).cells()
            self.assertEqual(list(mine), automotive_binding.positions(start, width, order),
                             f"cells for {start}:{width}:{order}")

    def test_signed_bounds_and_scale_exactness(self):
        signal = model.Signal(name="temperature", start_bit=0, bit_count=8, signed=True)
        self.assertEqual(signal.cells(), tuple((0, index) for index in range(8)))
        self.assertEqual(model.extract_signal(b"\xff", signal)["value"], -1)
        self.assertEqual(model.insert_signal(b"\x00", signal, -128), b"\x80")
        self.assertEqual(refusal_token(lambda: model.insert_signal(b"\x00", signal, 128)),
                         "SIGNAL_VALUE_OUT_OF_RANGE")
        scaled = model.Signal(name="ratio", start_bit=0, bit_count=8, factor=Decimal("0.25"))
        self.assertEqual(refusal_token(lambda: model.raw_from_physical(scaled, Decimal("1.1"))),
                         "SCALE_NOT_EXACT")
        self.assertEqual(model.extract_signal(b"\x10", scaled)["physical"], Decimal("4.00"))

    def test_signal_crossing_the_declared_frame_length_refuses(self):
        signal = model.Signal(name="wide_field", start_bit=8, bit_count=16)
        self.assertEqual(refusal_token(lambda: model.insert_signal(b"\x00\x01", signal, 1)),
                         "SIGNAL_OUT_OF_FRAME")
        self.assertEqual(refusal_token(lambda: model.extract_signal(b"\x00\x01", signal)),
                         "SIGNAL_OUT_OF_FRAME")
        self.assertEqual(refusal_token(lambda: model.Signal(name="beyond", start_bit=60,
                                                            bit_count=8).cells()),
                         "SIGNAL_OUT_OF_FRAME")
        self.assertEqual(refusal_token(lambda: model.Signal(name="zero", start_bit=0,
                                                            bit_count=0)),
                         "SIGNAL_WIDTH_INVALID")
        self.assertEqual(refusal_token(lambda: model.Signal(name="bad_order", start_bit=0,
                                                            bit_count=8, byte_order="msb")),
                         "BYTE_ORDER_UNSUPPORTED")
        self.assertEqual(refusal_token(lambda: model.Signal(name="CamelCase", start_bit=0,
                                                            bit_count=8)),
                         "SIGNAL_NAME_INVALID")

    def test_pack_lays_several_signals_and_refuses_overlaps(self):
        layout = (model.Signal(name="low_nibble", start_bit=0, bit_count=4),
                  model.Signal(name="high_byte", start_bit=4, bit_count=8))
        packed = model.pack_signals(layout, {"low_nibble": 0xA, "high_byte": 0x2F},
                                   data_length=2)
        # low_nibble 0xA occupies byte0 bits 0-3; high_byte occupies byte0 bit 4-7 then
        # byte1 bits 0-7, so byte0 = 0xFA and byte1 = 0x02.
        self.assertEqual(packed, b"\xfa\x02")
        unpacked = model.unpack_signals(packed, layout)
        self.assertEqual((unpacked["low_nibble"]["raw"], unpacked["high_byte"]["raw"]),
                         (0xA, 0x2F))
        overlapping = (model.Signal(name="a_field", start_bit=0, bit_count=8),
                       model.Signal(name="b_field", start_bit=4, bit_count=8))
        self.assertEqual(refusal_token(lambda: model.pack_signals(
            overlapping, {"a_field": 1, "b_field": 2}, data_length=2)), "SIGNAL_OVERLAP")
        self.assertEqual(refusal_token(lambda: model.pack_signals(
            layout, {"low_nibble": 1}, data_length=2)), "SIGNAL_VALUE_MISSING")
        self.assertEqual(refusal_token(lambda: model.pack_signals(
            layout, {"low_nibble": 1, "other": 2}, data_length=2)), "SIGNAL_NAME_UNKNOWN")
        self.assertEqual(refusal_token(lambda: model.pack_signals(
            layout, {"low_nibble": 1, "high_byte": 2}, data_length=1)), "SIGNAL_OUT_OF_FRAME")

    def test_payload_length_declaration_cannot_disagree_with_the_bytes(self):
        signal = model.Signal(name="one_byte", start_bit=0, bit_count=8)
        self.assertEqual(refusal_token(lambda: model.extract_signal(
            b"\x01\x02", signal, data_length=1)), "FRAME_TRUNCATED")
        self.assertEqual(refusal_token(lambda: model.extract_signal(b"\x01", signal,
                                                                   data_length=0)),
                         "DATA_LENGTH_OUT_OF_RANGE")


class ScheduleModelTests(unittest.TestCase):
    def setUp(self):
        self.flags = model.Signal(name="flag_bits", start_bit=0, bit_count=4)
        self.entry_a = model.ScheduleEntry(name="door_status", slot_index=0, frame_id=17,
                                          data_length=2, checksum_mode="classic",
                                          layout=(self.flags,))
        self.entry_b = model.ScheduleEntry(name="lamp_command", slot_index=1, frame_id=5,
                                          data_length=1, checksum_mode="enhanced")
        self.idle = bytes(2)
        self.event = model.ScheduleEntry(name="error_event", slot_index=2, frame_id=34,
                                        data_length=2, checksum_mode="classic",
                                        kind="event_triggered", idle_data=self.idle)

    def reply(self, entry, payload: bytes) -> bytes:
        return model.encode_frame(entry.frame_id, payload, entry.checksum_mode)

    def test_execution_order_is_the_data_order_of_the_table(self):
        table = (self.entry_a, self.entry_b, self.event)
        replies = (self.reply(self.entry_a, b"\x34\x12"), None, self.reply(self.event, b"\x01\x02"))
        forward = model.run_schedule(table, replies, values={"door_status": {"flag_bits": 2}})
        self.assertEqual([row["position"] for row in forward], [0, 1, 2])
        self.assertEqual([row["entry"] for row in forward],
                         ["door_status", "lamp_command", "error_event"])
        reordered = model.run_schedule((self.event, self.entry_a, self.entry_b),
                                       (replies[2], replies[0], replies[1]),
                                       values={"door_status": {"flag_bits": 2}})
        self.assertEqual([row["entry"] for row in reordered],
                         ["error_event", "door_status", "lamp_command"])
        self.assertEqual(reordered[1]["payload"], b"\x34\x12")

    def test_no_response_slot_is_a_token_and_not_a_wait(self):
        table = (self.entry_a, self.entry_b)
        rows = model.run_schedule(table, (self.reply(self.entry_a, b"\x34\x12"), None),
                                 values={"door_status": {"flag_bits": 2}})
        self.assertEqual(rows[1]["status"], "no_response")
        self.assertEqual(rows[1]["token"], "NO_SLAVE_RESPONSE")
        self.assertIsNone(rows[1]["payload"])
        empty = model.run_schedule(table, (self.reply(self.entry_a, b"\x34\x12"), b""),
                                  values={"door_status": {"flag_bits": 2}})
        self.assertEqual(empty[1]["token"], "NO_SLAVE_RESPONSE")
        self.assertEqual(rows[0]["token"], None)
        self.assertEqual(rows[0]["payload"], b"\x34\x12")
        self.assertEqual(rows[0]["signals"]["flag_bits"]["raw"], 4)

    def test_collision_between_two_entries_refuses_the_table(self):
        clash = (self.entry_a, model.ScheduleEntry(name="also_door", slot_index=0, frame_id=5,
                                                  data_length=1))
        self.assertEqual(refusal_token(lambda: model.validate_schedule(clash)),
                         "SCHEDULE_COLLISION")
        self.assertEqual(refusal_token(lambda: model.run_schedule(clash, (b"", b""))),
                         "SCHEDULE_COLLISION")

    def test_empty_and_oversized_tables_refuse(self):
        self.assertEqual(refusal_token(lambda: model.validate_schedule(())),
                         "SCHEDULE_SHAPE_INVALID")
        self.assertEqual(refusal_token(lambda: model.validate_schedule((self.entry_a,) * (
            model.MAX_SCHEDULE_ENTRIES + 1))), "SCHEDULE_SHAPE_INVALID")
        self.assertEqual(refusal_token(lambda: model.run_schedule(
            (self.entry_a, self.entry_b), (None,))), "SCHEDULE_REPLY_COUNT_INVALID")

    def test_event_triggered_frame_transmits_only_off_its_idle_pattern(self):
        table = (self.event,)
        quiet = model.run_schedule(table, (None,), values={})
        self.assertEqual(quiet[0]["status"], "not_transmitted")
        self.assertEqual(quiet[0]["token"], "EVENT_IDLE")
        self.assertIsNone(quiet[0]["request_hex"])

    def test_frame_request_for_an_event_entry_is_built_from_its_layout(self):
        entry = model.ScheduleEntry(name="error_event", slot_index=2, frame_id=34,
                                   data_length=2, checksum_mode="classic",
                                   kind="event_triggered", idle_data=self.idle,
                                   layout=(self.flags,))
        raw = model.frame_request(entry, {"flag_bits": 3})
        self.assertEqual(raw, model.encode_frame(34, b"\x03\x00", "classic"))

    def test_unknown_signal_for_a_schedule_entry_refuses(self):
        rows = model.run_schedule((self.entry_a,), (None,),
                                 values={"door_status": {"not_declared": 1}})
        self.assertEqual(rows[0]["status"], "refused")
        self.assertEqual(rows[0]["token"], "SCHEDULE_SIGNAL_UNKNOWN")
        missing = model.run_schedule((self.entry_a,), (None,), values={})
        self.assertEqual(missing[0]["token"], "SCHEDULE_SIGNAL_UNKNOWN")
        self.assertEqual(refusal_token(lambda: model.frame_request(
            self.entry_b, {"flag_bits": 1})), "SCHEDULE_SIGNAL_UNKNOWN")

    def test_reply_from_a_different_frame_or_bad_length_is_refused_per_row(self):
        table = (self.entry_a,)
        values = {"door_status": {"flag_bits": 2}}
        cross = model.run_schedule(table, (self.reply(self.entry_a, b"\x34\x12")[:-1]
                                           + bytes([0x00]),), values=values)
        self.assertEqual(cross[0]["status"], "refused")
        self.assertIn(cross[0]["token"], {"CHECKSUM_MISMATCH", "CHECKSUM_TYPE_REFUSED"})
        other = model.run_schedule(table, (model.encode_frame(5, b"\x34\x12", "classic"),),
                                  values=values)
        self.assertEqual(other[0]["token"], "PID_MISMATCH")
        short = model.run_schedule(table, (b"\x55\x11\x34",), values=values)
        self.assertEqual(short[0]["token"], "FRAME_TRUNCATED")

    def test_entry_construction_refuses_bad_geometry(self):
        for kwargs, token in (
                ({"name": "x", "slot_index": 0, "frame_id": 62, "data_length": 1},
                 "PID_DOMAIN_INVALID"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 0},
                 "DATA_LENGTH_OUT_OF_RANGE"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 1,
                  "kind": "sporadic"}, "FRAME_KIND_UNSUPPORTED"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 1,
                  "kind": "event_triggered"}, "EVENT_IDLE_SHAPE_INVALID"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 1,
                  "idle_data": b"\x00"}, "EVENT_IDLE_SHAPE_INVALID"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 1,
                  "layout": (self.flags, self.flags)}, "SIGNAL_DUPLICATE"),
                ({"name": "x", "slot_index": 0, "frame_id": 17, "data_length": 1,
                  "layout": (model.Signal(name="wide", start_bit=8, bit_count=16),)},
                 "SIGNAL_OUT_OF_FRAME")):
            self.assertEqual(refusal_token(lambda kwargs=kwargs: model.ScheduleEntry(**kwargs)),
                             token, str(kwargs))


class EditionSixTupleTests(unittest.TestCase):
    def setUp(self):
        self.row = ledger_row(ROW_ID)
        self.tuple_ = model.tuple_row(self.row)

    def test_row_is_still_a_declaration_in_the_register(self):
        # Measured, not asserted from memory: the register says no code resolves this tuple.
        self.assertEqual(self.row["target"], "LIN")
        self.assertIn("LIN", schema_target_vocabulary())
        self.assertEqual(self.row["binding_surface"], "DECLARATION_ONLY")
        self.assertIsNone(self.row["implementation"])
        self.assertEqual(self.row["evidence_tier"], "DECLARATION")
        self.assertEqual(self.row["kind"], "catalogue")

    def test_tuple_numbers_come_from_the_row_not_from_this_file(self):
        self.assertEqual(self.tuple_["selector"], self.row["selector"])
        self.assertEqual(self.tuple_["frame_id"], int(self.row["selector"].split(":")[0]))
        self.assertEqual(self.tuple_["edition"], self.row["edition"])
        self.assertEqual(self.tuple_["unit"], self.row["unit"])
        self.assertEqual(self.tuple_["datatype"], self.row["datatype"])
        self.assertEqual(self.tuple_["meaning"], self.row["meaning"])
        self.assertEqual(self.tuple_["permitted_loss"], ["schedule"])

    def test_selector_canonicalisation_agrees_with_the_ledger_guard(self):
        frame_id, start, width = check_frame_selector(self.row["target"], self.row["selector"])
        self.assertEqual((self.tuple_["frame_id"], self.tuple_["start_bit"],
                          self.tuple_["bit_count"]), (frame_id, start, width))
        catalogue = catalogue_rows()[(self.row["target"], self.row["edition"],
                                      self.row["selector"])]
        for key in ("unit", "datatype", "member", "meaning"):
            self.assertEqual(catalogue[key], self.row[key], f"catalogue versus ledger {key}")

    def test_projection_round_trip_preserves_meaning_unit_type_and_quality(self):
        result = projection_model.round_trip(self.tuple_, 0x1234, checksum_mode="enhanced", data_length=2)
        encoded, decoded = result["encoded"], result["decoded"]
        self.assertEqual(encoded["frame_hex"], "5511341257")
        self.assertEqual(encoded["protected_identifier"], "0x11")
        self.assertEqual(encoded["sync_field"], "0x55")
        self.assertEqual(result["preserved"], True)
        for key in ("meaning", "unit", "datatype", "selector", "member", "edition", "target"):
            self.assertEqual(decoded[key], self.row[key], f"{key} drifted across the frame")
            self.assertEqual(decoded[key], encoded[key], f"{key} disagrees between the legs")
        self.assertEqual(decoded["quality"], encoded["quality"])
        self.assertEqual(decoded["value"], 0x1234)
        self.assertEqual(encoded["declared_loss"], self.row["permitted_loss"])
        self.assertEqual(encoded["required_preservation"], self.row["required_preservation"])
        self.assertEqual(encoded["scope"], "ZARC_BYTE_MODEL_NOT_LIN_TARGET_BEHAVIOR")
        self.assertEqual(encoded["acceptance"], "NOT RUN")

    def test_projection_under_both_checksum_laws(self):
        classic = projection_model.encode_projection(self.tuple_, 0x1234, checksum_mode="classic",
                                         data_length=2)
        self.assertEqual(classic["frame_hex"], "5511341246")
        back = projection_model.decode_projection(self.tuple_, bytes.fromhex(classic["frame_hex"]),
                                      checksum_mode="classic", data_length=2)
        self.assertEqual(back["value"], 0x1234)

    def test_classic_projection_refuses_enhanced_reception(self):
        frame = bytes.fromhex(projection_model.encode_projection(self.tuple_, 0x1234,
                                                     checksum_mode="classic",
                                                     data_length=2)["frame_hex"])
        self.assertEqual(refusal_token(lambda: projection_model.decode_projection(
            self.tuple_, frame, checksum_mode="enhanced", data_length=2)),
            "CHECKSUM_TYPE_REFUSED")

    def test_truncated_projection_refuses(self):
        frame = bytes.fromhex(projection_model.encode_projection(self.tuple_, 0x1234,
                                                     checksum_mode="enhanced",
                                                     data_length=2)["frame_hex"])
        self.assertEqual(refusal_token(lambda: projection_model.decode_projection(
            self.tuple_, frame[:-1], checksum_mode="enhanced", data_length=2)),
            "FRAME_TRUNCATED")
        self.assertEqual(refusal_token(lambda: projection_model.decode_projection(
            self.tuple_, frame, checksum_mode="enhanced", data_length=3)), "FRAME_TRUNCATED")

    def test_signal_derived_from_the_tuple_is_little_endian_unsigned(self):
        signal = model.signal_from_tuple(self.tuple_)
        self.assertEqual(signal.byte_order, model.TUPLE_BYTE_ORDER)
        self.assertEqual((signal.start_bit, signal.bit_count, signal.signed), (0, 16, False))
        self.assertEqual(signal.unit, self.row["unit"])
        self.assertEqual(signal.cells()[0], (0, 0))
        self.assertEqual(model.extract_signal(b"\x34\x12", signal)["raw"], 0x1234)

    def test_tuple_refusals_for_bad_rows(self):
        self.assertEqual(refusal_token(lambda: model.tuple_row({})), "TUPLE_FIELD_MISSING")
        other = dict(self.row, target="VSS")
        self.assertEqual(refusal_token(lambda: model.tuple_row(other)), "TUPLE_TARGET_MISMATCH")
        for selector, token in (("Vehicle.Speed", "SELECTOR_MALFORMED"),
                                ("17:0:16x", "SELECTOR_MALFORMED"),
                                ("0291:00:16", "SELECTOR_OUT_OF_DOMAIN"),
                                ("64:0:16", "SELECTOR_OUT_OF_DOMAIN"),
                                ("17:0:12", "SELECTOR_OUT_OF_DOMAIN"),
                                ("17:56:16", "SELECTOR_OUT_OF_DOMAIN")):
            bad = dict(self.row, selector=selector)
            self.assertEqual(refusal_token(lambda bad=bad: model.tuple_row(bad)), token, selector)
        # E6I-S-FRAME-SELECTOR-CANONICALISATION: a zero-padded spelling names the same triple,
        # so it must not become a second distinct allocation of one signal.
        padded = model.tuple_row(dict(self.row, selector="017:00:16"))
        self.assertEqual((padded["frame_id"], padded["start_bit"], padded["bit_count"]),
                         (self.tuple_["frame_id"], self.tuple_["start_bit"],
                          self.tuple_["bit_count"]))
        self.assertEqual(check_frame_selector("LIN", "017:00:16"),
                         check_frame_selector("LIN", self.row["selector"]))
        lossless = dict(self.row, permitted_loss=[])
        self.assertEqual(refusal_token(lambda: model.tuple_row(lossless)), "TUPLE_LOSS_UNSUPPORTED")
        widened = dict(self.row, datatype="uint32")
        self.assertEqual(refusal_token(lambda: model.signal_from_tuple(
            model.tuple_row(widened))), "DATATYPE_MISMATCH")
        signed = dict(self.row, datatype="int16")
        self.assertEqual(refusal_token(lambda: model.signal_from_tuple(
            model.tuple_row(signed))), "SIGNAL_SIGN_UNSUPPORTED")
        composite = dict(self.row, datatype="@Wheel")
        self.assertEqual(refusal_token(lambda: model.signal_from_tuple(
            model.tuple_row(composite))), "DATATYPE_MISMATCH")
        unwhole = {key: value for key, value in self.row.items() if key != "meaning"}
        self.assertEqual(refusal_token(lambda: model.tuple_row(unwhole)), "TUPLE_FIELD_MISSING")

    def test_unit_and_quality_and_meaning_mismatches_refuse(self):
        self.assertEqual(refusal_token(lambda: projection_model.encode_projection(
            self.tuple_, 1, checksum_mode="classic", data_length=2, unit="km/h")),
            "UNIT_MISMATCH")
        for quality in model.NON_PROJECTABLE_QUALITIES:
            self.assertEqual(refusal_token(lambda quality=quality: projection_model.encode_projection(
                self.tuple_, 1, checksum_mode="classic", data_length=2, quality=quality)),
                "QUALITY_NOT_PROJECTABLE")
        self.assertEqual(refusal_token(lambda: projection_model.encode_projection(
            self.tuple_, 1, checksum_mode="classic", data_length=2, meaning="actuator")),
            "MEANING_MISMATCH")
        self.assertEqual(refusal_token(lambda: projection_model.encode_projection(
            self.tuple_, 1 << 16, checksum_mode="classic", data_length=2)),
            "SIGNAL_VALUE_OUT_OF_RANGE")
        self.assertEqual(refusal_token(lambda: projection_model.encode_projection(
            self.tuple_, 1, checksum_mode="classic", data_length=1)), "SIGNAL_OUT_OF_FRAME")

    def test_row_unit_other_than_one_must_not_be_silently_scaled(self):
        scaled = dict(self.row, unit="km/h")
        tuple_ = model.tuple_row(scaled)
        self.assertEqual(refusal_token(lambda: model.signal_from_tuple(
            tuple_, factor=Decimal(5) / Decimal(18))), "UNIT_MISMATCH")
        carried = model.signal_from_tuple(tuple_)
        self.assertEqual((carried.unit, carried.factor), ("km/h", Decimal(1)))

    def test_the_cited_symbols_are_the_ones_the_two_layers_export(self):
        """Each half of the LIN model exports its own names, and only its own.

        The projection layer was split out of the frame module on 2026-12-30 under the module-size
        law, so this case now pins the seam as well as the objects: the three projection names are the
        ones `oaif6_lin_projection` exports, `tuple_row` and `run_schedule` stay on
        `oaif6_lin_frame`, and the frame module neither defines nor re-exports the moved names. A
        reader who reaches for `oaif6_lin_frame.round_trip` gets an AttributeError instead of a
        silently duplicated entry point, which is what keeps one import path per law.
        """
        for name in ("round_trip", "encode_projection", "decode_projection"):
            self.assertIs(getattr(projection_model, name),
                          {"round_trip": round_trip, "encode_projection": encode_projection,
                           "decode_projection": decode_projection}[name],
                          f"{name} is not exported by engineering.simulation.oaif6_lin_projection")
            self.assertIn(name, projection_model.__all__, f"{name} missing from the projection __all__")
            self.assertFalse(hasattr(model, name),
                             f"oaif6_lin_frame still exposes {name}; the seam is one module per layer")
            self.assertNotIn(name, model.__all__, f"oaif6_lin_frame.__all__ still names {name}")
        self.assertIs(tuple_row, model.tuple_row)
        self.assertIs(run_schedule, model.run_schedule)
        crossing = tuple_row(self.row)
        result = round_trip(crossing, 4660, checksum_mode="enhanced", data_length=2)
        self.assertEqual(result["encoded"]["frame_hex"], "5511341257")
        self.assertEqual(result["decoded"]["value"], 4660)
        single = run_schedule((model.ScheduleEntry(name="lamp_command", slot_index=0,
                                                  frame_id=5, data_length=1,
                                                  checksum_mode="classic"),),
                              (model.encode_frame(5, b"\x0f", "classic"),))
        self.assertEqual(single[0]["payload"], b"\x0f")
        self.assertEqual(decode_projection(crossing, bytes.fromhex("5511341257"),
                                          checksum_mode="enhanced",
                                          data_length=2)["meaning"], self.row["meaning"])

    def test_conversion_rule_is_not_exercised_because_the_row_states_unit_one(self):
        # LANGUAGE.md:40's 5/18 factor only applies between km/h and m/s. The LIN row states
        # unit '1', so the projection carries raw counts and no scaling step is reached.
        self.assertEqual(self.row["unit"], "1")
        self.assertEqual(model.signal_from_tuple(self.tuple_).factor, Decimal(1))
        self.assertEqual(model.signal_from_tuple(self.tuple_).offset, Decimal(0))

    def test_diagnostic_identifiers_are_outside_the_tuple_and_inside_the_frame(self):
        # LANGUAGE.md:48 limits the LIN allocation to frame id 0-59, so an Edition 6 row
        # naming a diagnostic identifier refuses; the frame layer still spells 60 and 61.
        self.assertEqual(refusal_token(lambda: model.tuple_row(
            dict(self.row, selector="60:0:16"))), "SELECTOR_OUT_OF_DOMAIN")
        self.assertEqual(model.encode_frame(60, bytes([1] + [0] * 7), "classic"),
                         bytes.fromhex("553c" + "0100000000000000" + "01"))
        entry = model.ScheduleEntry(name="diagnostic_slot", slot_index=0, frame_id=60,
                                   data_length=8)
        self.assertEqual(entry.checksum_mode, "enhanced")
        self.assertEqual(refusal_token(lambda: model.encode_frame(60, bytes(9), "classic")),
                         "DATA_LENGTH_OUT_OF_RANGE")
        self.assertEqual(refusal_token(lambda: model.ScheduleEntry(
            name="reserved_slot", slot_index=1, frame_id=62, data_length=8)),
            "PID_DOMAIN_INVALID")


class NamingReconciliationTests(unittest.TestCase):
    #: The pinned LIN register row's own required metadata, spelled from the row rather than
    #: remembered: row_for("LIN") hands back the list and the test fills it in.
    def register_metadata(self) -> dict:
        row = automotive_binding.row_for("LIN")
        return {"target_edition": row["edition"], "source_selector": "17:0:16",
                "contract_identity": "zarc.oaif6.lin.reconciliation", "frame_id": 17,
                "publisher_count": 1, "payload_bytes": 2, "signal_offset": 0, "signal_width": 16,
                } if sorted(row["required_metadata"]) == sorted(
                    ["target_edition", "source_selector", "contract_identity", "frame_id",
                     "publisher_count", "payload_bytes", "signal_offset", "signal_width"]) else {}

    def test_bit_order_and_report_key_match_the_pinned_register_leg(self):
        self.assertEqual(model.LIN_BIT_ORDER, automotive_binding.LIN_BIT_ORDER)
        self.assertEqual(model.BIT_NUMBERING_KEY, "bit_numbering")
        self.assertEqual(model.REGISTER_GEOMETRY_KEYS["LIN"],
                         automotive_binding.GEOMETRY["LIN"])

    def test_projection_and_register_leg_state_the_same_bit_numbering(self):
        metadata = self.register_metadata()
        self.assertTrue(metadata, "the pinned LIN row's required metadata changed shape")
        report = automotive_binding.compose("LIN", metadata,
                                           [{"name": "property", "value": 0x1234}])
        self.assertEqual(report["refusals"], [], str(report["refusals"]))
        self.assertEqual(report["bit_numbering"], model.BIT_NUMBERING_ZARC)
        self.assertEqual(report["byte_order"], model.LIN_BIT_ORDER)
        self.assertEqual(report["payload_hex"], "3412")
        projection = projection_model.encode_projection(model.tuple_row(ledger_row(ROW_ID)), 0x1234,
                                            checksum_mode="enhanced", data_length=2)
        self.assertEqual(projection["payload_hex"], report["payload_hex"])
        self.assertEqual(projection["bit_numbering"], report["bit_numbering"])
        self.assertEqual(projection["byte_order"], report["byte_order"])
        # The row's own declared loss and the frame's declared scope are the same admission.
        self.assertIn("schedul", report["declared_loss"].lower(), report["declared_loss"])

    def test_register_row_allows_an_identifier_the_edition_six_tuple_does_not(self):
        # The pinned ZARC register accepts frame ids to 63; LANGUAGE.md:48 gives the Edition 6
        # LIN allocation only 0-59. Saying so out loud is the reconciliation: the two registers
        # are not the same domain, and neither leg may borrow the other's ceiling.
        metadata = dict(self.register_metadata(), frame_id=62)
        report = automotive_binding.compose("LIN", metadata, [{"name": "property", "value": 1}])
        self.assertEqual(report["refusals"], [])
        self.assertEqual(refusal_token(lambda: model.tuple_row(
            dict(ledger_row(ROW_ID), selector="62:0:16"))), "SELECTOR_OUT_OF_DOMAIN")

    def test_register_leg_refuses_more_than_one_member_and_this_module_agrees(self):
        report = automotive_binding.compose("LIN", self.register_metadata(),
                                           [{"name": "a", "value": 1}, {"name": "b", "value": 2}])
        self.assertTrue(report["refusals"], "the LIN register leg was expected to refuse")
        self.assertEqual(report["payload_hex"], "")
        self.assertEqual(model.TUPLE_DECLARED_LOSS, "schedule")


class SignalGeometryRefusalTests(unittest.TestCase):
    """The constructor guards on :class:`Signal`, one operand per case, token and text both read.

    These five tokens -- ``SIGNAL_OFFSET_INVALID``, ``SIGNAL_SIGN_INVALID``, ``SCALE_NOT_A_NUMBER``,
    ``SCALE_NOT_INVERTIBLE``, ``UNIT_TOKEN_INVALID`` -- sit next to each other in ``__post_init__`` and
    none of them was named anywhere under ``tests/`` before this lane. Adjacent guards that refuse with
    each other's tokens are exactly what a suite has to be able to tell apart, so each case asserts the
    refusal text names its own operand as well as asserting the token.
    """

    def test_start_bit_outside_the_addressable_field_refuses_as_offset(self):
        for start_bit in (-1, model.MAX_SIGNAL_BITS):
            refusal = refusal_of(lambda start_bit=start_bit: model.Signal(
                name="probe_field", start_bit=start_bit, bit_count=1))
            self.assertEqual(refusal.reason, "SIGNAL_OFFSET_INVALID", f"start_bit {start_bit}")
            self.assertIn("probe_field start_bit", refusal.where)
        # The boundary the guard is drawn at, so a widened bound is caught and not praised.
        self.assertEqual(model.Signal(name="probe_field", start_bit=model.MAX_SIGNAL_BITS - 1,
                                     bit_count=1).high_bit, model.MAX_SIGNAL_BITS - 1)

    def test_a_start_bit_that_is_not_an_int_refuses_rather_than_being_coerced(self):
        # ``True`` is an int instance and a bool at the same time; bounded_int refuses it, which is
        # the difference between a layout law and a coincidence of the type hierarchy.
        for start_bit in (True, 0.0, "0"):
            refusal = refusal_of(lambda start_bit=start_bit: model.Signal(
                name="probe_field", start_bit=start_bit, bit_count=8))
            self.assertEqual(refusal.reason, "SIGNAL_OFFSET_INVALID", repr(start_bit))
            self.assertIn("probe_field start_bit", refusal.where)

    def test_a_sign_that_is_not_a_bool_refuses_as_sign_not_as_width(self):
        refusal = refusal_of(lambda: model.Signal(name="probe_field", start_bit=0, bit_count=8,
                                                 signed=1))
        self.assertEqual(refusal.reason, "SIGNAL_SIGN_INVALID")
        self.assertIn("probe_field signed", refusal.where)
        self.assertEqual(model.Signal(name="probe_field", start_bit=0, bit_count=8,
                                     signed=False).signed, False)

    def test_a_zero_factor_refuses_as_not_invertible(self):
        # The factor is a legitimate finite Decimal, so the number guard lets it through and the
        # inversion guard is the one that must fire; the two tokens are not interchangeable.
        refusal = refusal_of(lambda: model.Signal(name="probe_field", start_bit=0, bit_count=8,
                                                 factor=Decimal(0)))
        self.assertEqual(refusal.reason, "SCALE_NOT_INVERTIBLE")
        self.assertIn("probe_field factor", refusal.where)
        self.assertIn("raw_from_physical", str(refusal))

    def test_a_scaling_operand_that_is_not_a_decimal_refuses_as_not_a_number(self):
        for field, value in (("factor", 0.5), ("offset", 0.5)):
            refusal = refusal_of(lambda field=field, value=value: model.Signal(
                name="probe_field", start_bit=0, bit_count=8, **{field: value}))
            self.assertEqual(refusal.reason, "SCALE_NOT_A_NUMBER", field)
            self.assertIn(f"probe_field {field}=", refusal.where)

    def test_a_non_finite_decimal_scale_refuses_as_not_a_number(self):
        # A Decimal that spells NaN or Infinity is the type the law wants and the value it does not:
        # ``is_finite()`` is the half of the guard the float cases above never reach.
        for field in ("factor", "offset"):
            for value in (Decimal("NaN"), Decimal("Infinity")):
                refusal = refusal_of(lambda field=field, value=value: model.Signal(
                    name="probe_field", start_bit=0, bit_count=8, **{field: value}))
                self.assertEqual(refusal.reason, "SCALE_NOT_A_NUMBER", f"{field} {value}")
                self.assertIn(f"probe_field {field}=", refusal.where)

    def test_a_physical_value_that_is_not_a_decimal_refuses_at_the_inversion_guard(self):
        """The second ``SCALE_NOT_A_NUMBER`` site: :func:`raw_from_physical`, not the constructor."""
        signal = model.Signal(name="probe_field", start_bit=0, bit_count=8,
                              factor=Decimal("0.5"))
        for physical in (1.5, "1.5", Decimal("NaN")):
            refusal = refusal_of(lambda physical=physical: model.raw_from_physical(signal,
                                                                                  physical))
            self.assertEqual(refusal.reason, "SCALE_NOT_A_NUMBER", repr(physical))
            self.assertIn("probe_field", refusal.where)
            self.assertIn("physical value", refusal.where)

    def test_a_unit_outside_the_bounded_token_form_refuses(self):
        for unit in ("", "km/h s", "_" + "x" * 20, "1" * 33):
            refusal = refusal_of(lambda unit=unit: model.Signal(name="probe_field", start_bit=0,
                                                               bit_count=8, unit=unit))
            self.assertEqual(refusal.reason, "UNIT_TOKEN_INVALID", repr(unit))
            self.assertIn("probe_field unit", refusal.where)
        self.assertEqual(model.Signal(name="probe_field", start_bit=0, bit_count=8,
                                     unit="km/h").unit, "km/h")

    def test_a_unit_that_is_not_a_string_refuses_before_the_token_form(self):
        refusal = refusal_of(lambda: model.Signal(name="probe_field", start_bit=0, bit_count=8,
                                                 unit=1))
        self.assertEqual(refusal.reason, "UNIT_TOKEN_INVALID")
        self.assertIn("probe_field unit", refusal.where)
        self.assertEqual(model.UNIT_TOKEN.pattern, r"[A-Za-z0-9][A-Za-z0-9_./%-]{0,31}")


class _DuckEntry:
    """Something that walks like a schedule row: has ``name`` and ``slot_index``, is not one.

    :func:`validate_schedule` guards on ``isinstance`` rather than on attribute access, so the live
    witness for ``SCHEDULE_ENTRY_INVALID`` has to be an object the later code in the same function
    could happily read. A string would satisfy the guard's refusal without proving the check.
    """

    def __init__(self, name: str, slot_index: int) -> None:
        self.name = name
        self.slot_index = slot_index
        self.frame_id = 17
        self.data_length = 1
        self.checksum_mode = "classic"
        self.kind = "unconditional"
        self.layout = ()
        self.idle_data = b""


class ScheduleLayerRefusalTests(unittest.TestCase):
    """The schedule-table guards the census counted as never named under ``tests/``.

    Four tokens, each reached by the smallest table that drives it, and each read for the operand it
    names as well as the token: ``SCHEDULE_ENTRY_NAME_INVALID``, ``SCHEDULE_SLOT_INVALID``,
    ``SCHEDULE_ENTRY_INVALID``, ``SCHEDULE_ENTRY_DUPLICATE``.
    """

    def setUp(self):
        self.entry = model.ScheduleEntry(name="door_status", slot_index=0, frame_id=17,
                                        data_length=2, checksum_mode="classic")

    def test_schedule_entry_name_outside_the_identifier_form_refuses(self):
        for name in ("Door_Status", "1door", "", "door status"):
            refusal = refusal_of(lambda name=name: model.ScheduleEntry(
                name=name, slot_index=0, frame_id=17, data_length=2))
            self.assertEqual(refusal.reason, "SCHEDULE_ENTRY_NAME_INVALID", repr(name))
            self.assertIn("schedule entry name", refusal.where)
            self.assertIn("snake_case", str(refusal))
        # The bound the shared identifier pattern actually draws, so a widened pattern is caught.
        self.assertEqual(model.ScheduleEntry(name="d" * 64, slot_index=0, frame_id=17,
                                           data_length=1).name, "d" * 64)
        self.assertEqual(refusal_of(lambda: model.ScheduleEntry(name="d" * 65, slot_index=0,
                                                              frame_id=17,
                                                              data_length=1)).reason,
                         "SCHEDULE_ENTRY_NAME_INVALID")

    def test_slot_index_outside_the_table_bound_refuses_as_slot_not_as_shape(self):
        for slot_index in (-1, model.MAX_SCHEDULE_ENTRIES):
            refusal = refusal_of(lambda slot_index=slot_index: model.ScheduleEntry(
                name="door_status", slot_index=slot_index, frame_id=17, data_length=2))
            self.assertEqual(refusal.reason, "SCHEDULE_SLOT_INVALID", slot_index)
            self.assertIn("door_status slot_index", refusal.where)
        self.assertEqual(model.ScheduleEntry(name="door_status",
                                           slot_index=model.MAX_SCHEDULE_ENTRIES - 1,
                                           frame_id=17, data_length=2).slot_index,
                         model.MAX_SCHEDULE_ENTRIES - 1)

    def test_a_slot_index_that_is_not_an_exact_int_refuses(self):
        # ``True`` sits inside 0..1023 for an ``int`` comparison; only the exact-type test refuses it,
        # and a slot that silently means "position 1" is a schedule the reader cannot audit.
        for slot_index in (True, 0.0, "0"):
            refusal = refusal_of(lambda slot_index=slot_index: model.ScheduleEntry(
                name="door_status", slot_index=slot_index, frame_id=17, data_length=2))
            self.assertEqual(refusal.reason, "SCHEDULE_SLOT_INVALID", repr(slot_index))
            self.assertIn("slot_index", refusal.where)

    def test_a_table_holding_something_that_is_not_an_entry_refuses(self):
        for intruder in (_DuckEntry("door_status", 1), {"name": "lamp", "slot_index": 1}, None):
            table = (self.entry, intruder)
            refusal = refusal_of(lambda table=table: model.validate_schedule(table))
            self.assertEqual(refusal.reason, "SCHEDULE_ENTRY_INVALID", repr(intruder))
            self.assertIn("schedule table", refusal.where)
            self.assertIn("ScheduleEntry", str(refusal))

    def test_the_executor_refuses_a_foreign_row_before_it_counts_replies(self):
        """``run_schedule`` reaches ``SCHEDULE_ENTRY_INVALID`` through its own call to the validator."""
        refusal = refusal_of(lambda: model.run_schedule((self.entry, _DuckEntry("door_status", 1)),
                                                       (None, None)))
        self.assertEqual(refusal.reason, "SCHEDULE_ENTRY_INVALID")
        self.assertIn("schedule table", refusal.where)

    def test_two_rows_with_one_name_refuse_the_table(self):
        twin = model.ScheduleEntry(name="door_status", slot_index=1, frame_id=5, data_length=1)
        refusal = refusal_of(lambda: model.validate_schedule((self.entry, twin)))
        self.assertEqual(refusal.reason, "SCHEDULE_ENTRY_DUPLICATE")
        self.assertIn("door_status", refusal.where)
        self.assertIn("repeated entry name", str(refusal))

    def test_a_repeated_name_and_a_repeated_slot_are_different_refusals(self):
        """The two table-level laws are adjacent in ``validate_schedule`` and must not swap tokens."""
        same_name = (self.entry, model.ScheduleEntry(name="door_status", slot_index=1, frame_id=5,
                                                   data_length=1))
        same_slot = (self.entry, model.ScheduleEntry(name="lamp_command", slot_index=0, frame_id=5,
                                                   data_length=1))
        self.assertEqual(refusal_of(lambda: model.validate_schedule(same_name)).reason,
                         "SCHEDULE_ENTRY_DUPLICATE")
        self.assertEqual(refusal_of(lambda: model.validate_schedule(same_slot)).reason,
                         "SCHEDULE_COLLISION")

    def test_a_duplicate_entry_name_survives_to_refuse_the_execution_pass_too(self):
        twin = model.ScheduleEntry(name="door_status", slot_index=7, frame_id=34, data_length=1,
                                  checksum_mode="enhanced")
        refusal = refusal_of(lambda: model.run_schedule((self.entry, twin), (None, None)))
        self.assertEqual(refusal.reason, "SCHEDULE_ENTRY_DUPLICATE")
        self.assertIn("schedule entry names", refusal.where)


class SignalInventoryAndValueMapTests(unittest.TestCase):
    """``SIGNAL_INVENTORY_INVALID`` and ``SIGNAL_VALUE_MAP_INVALID`` at each of their sites.

    Both tokens are raised from two functions -- ``pack_signals`` and the schedule layer -- and
    ``SIGNAL_VALUE_MAP_INVALID`` from three, since :func:`run_schedule` checks the outer mapping and
    the per-entry one separately. A test that only drove one of them would leave the other two guards
    unfired, which is the situation the census counted.
    """

    def setUp(self):
        self.layout = (model.Signal(name="low_nibble", start_bit=0, bit_count=4),)
        self.values = {"low_nibble": 1}

    def test_pack_signals_refuses_an_inventory_that_is_not_a_tuple(self):
        for inventory in (list(self.layout), (), self.layout[0], "low_nibble", None):
            refusal = refusal_of(lambda inv=inventory: model.pack_signals(
                inv, self.values, data_length=1))
            self.assertEqual(refusal.reason, "SIGNAL_INVENTORY_INVALID", repr(inventory))
            self.assertIn("pack_signals signals of", refusal.where)

    def test_an_inventory_past_the_pack_bound_refuses_as_inventory(self):
        oversized = self.layout * (model.MAX_PACK_SIGNALS + 1)
        refusal = refusal_of(lambda: model.pack_signals(oversized, self.values, data_length=8))
        self.assertEqual(refusal.reason, "SIGNAL_INVENTORY_INVALID")
        self.assertIn(f"1..{model.MAX_PACK_SIGNALS}", str(refusal))

    def test_a_schedule_layout_that_is_not_a_bounded_tuple_refuses(self):
        for layout in (list(self.layout), self.layout[0],
                       self.layout * (model.MAX_PACK_SIGNALS + 1)):
            refusal = refusal_of(lambda layout=layout: model.ScheduleEntry(
                name="door_status", slot_index=0, frame_id=17, data_length=2, layout=layout))
            self.assertEqual(refusal.reason, "SIGNAL_INVENTORY_INVALID", repr(layout)[:24])
            self.assertIn("door_status layout", refusal.where)

    def test_pack_signals_refuses_a_value_object_that_is_not_a_mapping(self):
        for values in ([("low_nibble", 1)], "low_nibble=1", ("low_nibble", 1)):
            refusal = refusal_of(lambda values=values: model.pack_signals(
                self.layout, values, data_length=1))
            self.assertEqual(refusal.reason, "SIGNAL_VALUE_MAP_INVALID", repr(values)[:24])
            self.assertIn("pack_signals values of", refusal.where)
            self.assertIn("name-to-int mapping", str(refusal))

    def test_run_schedule_refuses_a_values_object_that_is_not_a_mapping(self):
        entry = model.ScheduleEntry(name="door_status", slot_index=0, frame_id=17, data_length=1)
        for values in ([("door_status", {})], "door_status", 0):
            refusal = refusal_of(lambda values=values: model.run_schedule((entry,), (None,),
                                                                        values=values))
            self.assertEqual(refusal.reason, "SIGNAL_VALUE_MAP_INVALID", repr(values)[:24])
            self.assertIn("run_schedule values of", refusal.where)
        # Wave B measured this branch as dead: ``None`` was normalised to an empty mapping three lines
        # above the guard, so the refusal could never name it. Wave C repaired it -- see
        # test_run_schedule_refuses_an_explicit_none_value_map_naming_none -- so an explicit ``None``
        # is now the fourth refused operand here rather than an accepted one.
        self.assertEqual(refusal_token(lambda: model.run_schedule((entry,), (None,), values=None)),
                         "SIGNAL_VALUE_MAP_INVALID")

    def test_run_schedule_refuses_an_explicit_none_value_map_naming_none(self):
        """The repaired normalisation: omitting ``values`` and passing ``None`` are different calls.

        ``pack_signals`` refuses ``None`` as a value map, and :func:`run_schedule` is the same
        parameter one layer up, yet it normalised ``None`` to ``{}`` before its own
        ``SIGNAL_VALUE_MAP_INVALID`` guard, so the guard could not name the operand. An omitted
        argument still means "no publisher values this pass".
        """
        entry = model.ScheduleEntry(name="door_status", slot_index=0, frame_id=17, data_length=1)
        refusal = refusal_of(lambda: model.run_schedule((entry,), (None,), values=None))
        self.assertEqual(refusal.reason, "SIGNAL_VALUE_MAP_INVALID")
        self.assertIn("run_schedule values of NoneType", refusal.where)
        self.assertIn("an entry-name-to-values mapping", str(refusal))
        omitted = model.run_schedule((entry,), (None,))
        self.assertEqual(omitted[0]["token"], "NO_SLAVE_RESPONSE")
        empty = model.run_schedule((entry,), (None,), values={})
        self.assertEqual(empty[0]["token"], omitted[0]["token"])

    def test_run_schedule_refuses_an_entry_value_object_that_is_not_a_mapping(self):
        """The third site: the per-entry mapping, which the outer check cannot stand in for."""
        entry = model.ScheduleEntry(name="door_status", slot_index=0, frame_id=17, data_length=2,
                                   layout=self.layout)
        for supplied in ([("low_nibble", 1)], "low_nibble", None):
            refusal = refusal_of(lambda supplied=supplied: model.run_schedule(
                (entry,), (None,), values={"door_status": supplied}))
            self.assertEqual(refusal.reason, "SIGNAL_VALUE_MAP_INVALID", repr(supplied)[:24])
            self.assertIn("values['door_status']", refusal.where)


class TupleRowRefusalTests(unittest.TestCase):
    """``TUPLE_SHAPE_INVALID`` and ``TUPLE_EDITION_INVALID``: the guards at the ledger seam.

    Both numbers and both shapes come from the committed ``E6I-04-LIN`` row read at call time, so the
    accepted-direction assertions here stay true if the row is amended, and the refused-direction
    assertions are mutations of that row rather than invented literals.
    """

    def setUp(self):
        self.row = ledger_row(ROW_ID)

    def test_a_catalogue_object_that_is_not_a_mapping_refuses_as_shape(self):
        for row in (["E6I-04-LIN"], ROW_ID, None, tuple(self.row.items())):
            refusal = refusal_of(lambda row=row: model.tuple_row(row))
            self.assertEqual(refusal.reason, "TUPLE_SHAPE_INVALID", repr(row)[:24])
            self.assertIn("ledger row of", refusal.where)
            self.assertIn("not a ledger row mapping", str(refusal))

    def test_a_tuple_that_was_not_produced_by_tuple_row_refuses_as_shape(self):
        """The second ``TUPLE_SHAPE_INVALID`` site, in :func:`signal_from_tuple`."""
        for tuple_ in ({}, {"selector": self.row["selector"]},
                       {"datatype": self.row["datatype"]}, list(self.row.items())):
            refusal = refusal_of(lambda tuple_=tuple_: model.signal_from_tuple(tuple_))
            self.assertEqual(refusal.reason, "TUPLE_SHAPE_INVALID", repr(tuple_)[:24])
            self.assertIn("signal_from_tuple tuple_ of", refusal.where)
            self.assertIn("call tuple_row() first", str(refusal))

    def test_a_minimal_hand_built_mapping_refuses_the_shape_naming_the_key(self):
        """The escape wave B reported at ``oaif6_lin_frame.py:752``, closed by the widened shape law.

        Before the repair the guard at ``:747`` asked for ``selector`` and ``datatype`` only, so the
        two-key mapping below walked past it and the very next statement dereferenced
        ``tuple_["row_id"]`` inside an eagerly built refusal text: a bare ``KeyError`` instead of a
        machine token, outside the :class:`LinRefusal` contract the whole ledger seam is made of.
        """
        whole = model.tuple_row(self.row)
        for tuple_, named in (({"selector": self.row["selector"], "datatype": self.row["datatype"]},
                               "row_id"),
                              ({"selector": self.row["selector"], "datatype": self.row["datatype"],
                                "bit_count": whole["bit_count"]}, "row_id"),
                              *(({key: value for key, value in whole.items() if key != lacking},
                                 lacking) for lacking in ("row_id", "member", "datatype", "unit",
                                                          "frame_id", "start_bit", "bit_count",
                                                          "selector"))):
            refusal = refusal_of(lambda tuple_=tuple_: model.signal_from_tuple(tuple_))
            self.assertEqual(refusal.reason, "TUPLE_SHAPE_INVALID", repr(sorted(tuple_))[:64])
            self.assertIn("signal_from_tuple tuple_ of", refusal.where)
            self.assertIn("call tuple_row() first", str(refusal))
            self.assertIn(f"'{named}'", str(refusal), str(refusal))

    def test_a_mapping_carrying_a_key_tuple_row_never_returns_refuses_the_shape(self):
        """The other half of the same law: a facsimile with an extra key is not a tuple_row result."""
        polluted = dict(model.tuple_row(self.row), provenance="hand built")
        refusal = refusal_of(lambda: model.signal_from_tuple(polluted))
        self.assertEqual(refusal.reason, "TUPLE_SHAPE_INVALID")
        self.assertIn("signal_from_tuple tuple_ of", refusal.where)
        self.assertIn("'provenance'", str(refusal), str(refusal))
        self.assertIn("call tuple_row() first", str(refusal))

    def test_a_whole_tuple_row_result_still_yields_a_signal(self):
        """Positive half of the widened law: the exact shape the module produces is accepted."""
        whole = model.tuple_row(self.row)
        self.assertEqual(sorted(model.TUPLE_ROW_FIELDS), sorted(whole),
                         "the pinned shape and what tuple_row() actually returns have drifted, so "
                         "signal_from_tuple would refuse the module's own rows")
        signal = model.signal_from_tuple(whole)
        self.assertEqual((signal.bit_count, signal.signed, signal.byte_order), (16, False, "little"))
        self.assertEqual(signal.start_bit, whole["start_bit"])

    def test_a_row_that_states_no_edition_refuses_as_edition_invalid(self):
        for edition in ("", None, 6, ["2.2A"]):
            refusal = refusal_of(lambda edition=edition: model.tuple_row(dict(self.row,
                                                                             edition=edition)))
            self.assertEqual(refusal.reason, "TUPLE_EDITION_INVALID", repr(edition))
            self.assertIn("ledger row edition", refusal.where)
        # Retargeted by wave C: wave B pinned a whitespace edition as an *acceptance* because the law
        # as written was "a non-empty str". The module's other string-shaped laws -- SIGNAL_NAME,
        # UNIT_TOKEN, SELECTOR_FORM -- are all fullmatch token laws, and every one of them refuses a
        # blank, so "a non-empty str" was the outlier. The strengthened law is pinned below.
        self.assertEqual(refusal_token(lambda: model.tuple_row(dict(self.row, edition="  "))),
                         "TUPLE_EDITION_INVALID")
        self.assertEqual(model.tuple_row(self.row)["edition"], self.row["edition"])

    def test_the_edition_refusal_text_names_the_fault_the_guard_measured(self):
        """One token, three different faults: each case has to say which one it hit.

        Wave B finding 3 measured that the single detail sentence -- "an empty edition, so the frame
        would not say which LIN revision it claims" -- was false for ``edition=6`` and ``edition=None``,
        which are not empty and not even strings, while a genuinely blank edition was accepted. The
        token stays ``TUPLE_EDITION_INVALID``; the text now follows the operand.
        """
        for edition, phrase in ((6, "states int"), (None, "states NoneType"), (["2.2A"], "states list"),
                                ("", "is empty"), ("   ", "whitespace only"),
                                ("2.2 A", "not a LIN revision token")):
            refusal = refusal_of(lambda edition=edition: model.tuple_row(dict(self.row,
                                                                             edition=edition)))
            self.assertEqual(refusal.reason, "TUPLE_EDITION_INVALID", repr(edition))
            self.assertIn("ledger row edition", refusal.where)
            self.assertIn(phrase, str(refusal), repr(edition))
        self.assertEqual(model.tuple_row(dict(self.row, edition="6.0.0"))["edition"], "6.0.0")


class ProjectionPreservationTests(unittest.TestCase):
    """``PRESERVATION_FAILURE``: one live witness for the attribute loop, one measured dead leg.

    :func:`round_trip` compares two artifacts it built itself out of one ``tuple_`` mapping, so each
    attribute the loop at ``oaif6_lin_projection.py:134`` reads is written into both legs from the same
    value. Measured on this tree: 224 completed round trips over the four admissible widths, both
    checksum laws, every admissible data length and boundary values fire neither site, and replacing any
    string attribute of the row with another string fires neither. What does fire the loop is an
    attribute whose equality is not reflexive -- a ``float("nan")`` label -- which is the smallest
    honest witness that the comparison runs at all. The value leg at ``:138`` cannot be reached, and
    the case that pins why is :meth:`test_the_encode_leg_bounds_the_value_the_decode_leg_could_lose`.
    """

    LOOP_KEYS = ("value", "unit", "datatype", "meaning", "quality", "selector", "member", "edition",
                 "target")

    def setUp(self):
        self.row = ledger_row(ROW_ID)
        self.tuple_ = model.tuple_row(self.row)

    def test_the_attribute_loop_fires_on_a_meaning_the_two_legs_cannot_compare(self):
        drifted = model.tuple_row(dict(self.row, meaning=float("nan")))
        refusal = refusal_of(lambda: projection_model.round_trip(drifted, 0x1234,
                                                                checksum_mode="enhanced",
                                                                data_length=2))
        self.assertEqual(refusal.reason, "PRESERVATION_FAILURE")
        self.assertIn(self.row["id"], refusal.where)
        self.assertIn("'meaning'", refusal.where)
        self.assertIn("the encode and decode legs disagree", str(refusal))

    def test_the_loop_walks_its_attributes_instead_of_checking_only_the_first_one(self):
        """``member`` is sixth in the tuple, so reaching it proves the loop iterates."""
        drifted = model.tuple_row(dict(self.row, member=float("nan")))
        refusal = refusal_of(lambda: projection_model.round_trip(drifted, 0x1234,
                                                                checksum_mode="enhanced",
                                                                data_length=2))
        self.assertEqual(refusal.reason, "PRESERVATION_FAILURE")
        self.assertIn("'member'", refusal.where)
        self.assertNotIn("'meaning'", refusal.where)

    def test_the_row_s_own_preservation_demand_is_checked_against_the_row(self):
        """Wave C repair: the loop has to read ``required_preservation``, not a fixed tuple of names.

        The committed ``E6I-04-LIN`` row states ``required_preservation == ["meaning"]``, and the loop
        at ``oaif6_lin_projection.py:134`` never looked at that list: it walked nine names it chose
        itself and compared the encode artifact with the decode artifact, both of which are copies of
        the same row. A row demanding an attribute the codec does not carry therefore came back
        ``preserved: True``, which is the decorative claim wave B reported as finding 2.
        """
        dropped = model.tuple_row(dict(self.row, required_preservation=["permitted_loss"]))
        refusal = refusal_of(lambda: projection_model.round_trip(dropped, 0x1234,
                                                                checksum_mode="enhanced",
                                                                data_length=2))
        self.assertEqual(refusal.reason, "PRESERVATION_FAILURE")
        self.assertIn("'permitted_loss'", refusal.where)
        self.assertIn("the decode leg carries nothing", str(refusal))
        invented = model.tuple_row(dict(self.row, required_preservation=["bogus_attribute"]))
        refusal = refusal_of(lambda: projection_model.round_trip(invented, 0x1234,
                                                                checksum_mode="enhanced",
                                                                data_length=2))
        self.assertEqual(refusal.reason, "PRESERVATION_FAILURE")
        self.assertIn("'bogus_attribute'", refusal.where)
        self.assertIn("the row states no such attribute", str(refusal))

    def test_the_row_s_demand_for_the_value_is_anchored_on_the_caller_s_value(self):
        """The live half of the dead ``:138`` leg: a row that names ``value`` is measured, not waved.

        ``:138`` itself cannot fire for any accepted input -- ``encode_projection`` bounds the value to
        the field and ``signal_from_tuple`` forces ``signed=False`` -- so the value law only becomes
        the row's own when the row asks for it by name.
        """
        demanding = model.tuple_row(dict(self.row, required_preservation=["value"]))
        result = projection_model.round_trip(demanding, 0x1234, checksum_mode="enhanced",
                                             data_length=2)
        self.assertEqual(result["preserved"], True)
        self.assertEqual(result["decoded"]["value"], 0x1234)

    def test_the_committed_row_s_demand_still_passes_and_is_actually_read(self):
        """Positive half: the real row's ``meaning`` demand survives, and is the reason it returns."""
        self.assertIn("meaning", self.tuple_["required_preservation"])
        result = projection_model.round_trip(self.tuple_, 0x1234, checksum_mode="enhanced",
                                             data_length=2)
        self.assertEqual(result["preserved"], True)
        for key in self.tuple_["required_preservation"]:
            self.assertEqual(result["decoded"][key], self.tuple_[key], key)

    def test_no_well_typed_row_drifts_between_the_projection_legs(self):
        """The positive half of the same law: the guard stays silent for every value it can type."""
        completed = 0
        for selector, datatype in (("17:0:8", "uint8"), ("17:0:16", "uint16"),
                                   ("17:8:16", "uint16"), ("17:0:32", "uint32")):
            crossing = model.tuple_row(dict(self.row, selector=selector, datatype=datatype))
            for checksum_mode in ("classic", "enhanced"):
                min_length = (crossing["start_bit"] + crossing["bit_count"] + 7) // 8
                for data_length in (min_length, 8):
                    for value in (0, 1, (1 << crossing["bit_count"]) - 1):
                        result = projection_model.round_trip(crossing, value,
                                                            checksum_mode=checksum_mode,
                                                            data_length=data_length)
                        completed += 1
                        self.assertEqual(result["preserved"], True)
                        self.assertEqual(result["decoded"]["value"], value)
                        for key in self.LOOP_KEYS:
                            self.assertEqual(result["decoded"][key], result["encoded"][key],
                                             f"{key} across {selector} {checksum_mode} "
                                             f"{data_length} {value}")
        self.assertGreaterEqual(completed, 48)

    def test_the_encode_leg_bounds_the_value_the_decode_leg_could_lose(self):
        """Why ``:138`` is dead: the encode bound plus ``signed=False`` make the read-back a copy.

        ``encode_projection`` calls ``bounded_int(value, 0, (1 << bit_count) - 1, ...)`` and
        ``signal_from_tuple`` builds the signal with ``signed=False``, so no accepted value can come
        back different. One above the field is a range refusal, never a preservation failure.
        """
        boundary = 1 << self.tuple_["bit_count"]
        refusal = refusal_of(lambda: projection_model.encode_projection(
            self.tuple_, boundary, checksum_mode="enhanced", data_length=2))
        self.assertEqual(refusal.reason, "SIGNAL_VALUE_OUT_OF_RANGE")
        self.assertIn("encode_projection", refusal.where)
        result = projection_model.round_trip(self.tuple_, boundary - 1, checksum_mode="enhanced",
                                            data_length=2)
        self.assertEqual((result["decoded"]["value"], result["encoded"]["raw"]),
                         (boundary - 1, boundary - 1))


class GuardBoundPinsTests(unittest.TestCase):
    """The numbers and patterns the guards above measure against, pinned at their literal values.

    Every case in this lane reads its bound from the module, so a constant widened in ``src`` would
    move the test with it instead of refusing. These two methods close that hole: the bound is stated
    here as a literal, which is what turns "the guard fired" into "the guard fired at the boundary the
    law names".
    """

    def test_the_numeric_bounds_are_the_ones_the_refusal_texts_promise(self):
        self.assertEqual((model.MIN_DATA_BYTES, model.MAX_DATA_BYTES), (1, 8))
        self.assertEqual(model.MAX_SIGNAL_BITS, 64)
        self.assertEqual(model.MAX_SCHEDULE_ENTRIES, 1024)
        self.assertEqual(model.MAX_PACK_SIGNALS, 512)
        self.assertEqual(model.TUPLE_FRAME_ID_LIMIT, 59)

    def test_the_patterns_the_name_and_unit_guards_compile_are_pinned(self):
        self.assertEqual(model.SIGNAL_NAME.pattern, r"[a-z][a-z0-9_]{0,63}")
        self.assertEqual(model.UNIT_TOKEN.pattern, r"[A-Za-z0-9][A-Za-z0-9_./%-]{0,31}")
        self.assertEqual(model.SELECTOR_FORM.pattern, r"([0-9]{1,4}):([0-9]{1,3}):([0-9]{1,2})")
        self.assertEqual(model.DATATYPE_FORM.pattern, r"(u?int)([0-9]{1,2})")


class _ProbeRegister:
    """A stand-in Edition 6 register whose two lookups answer from tables this file controls.

    :func:`~.oaif6_lin_projection.bind_mapping_register` capability-checks what it adopts, so the probe
    is a legitimate witness and not a bypass: it exposes the same names the ledger module does and
    nothing else. Its purpose is the anti-vacuity half of every assertion below. If the seam read a
    private table -- which is the state the interoperability ledger scores as ``DECLARATION`` -- then an
    empty probe would still resolve the LIN tuple, and a probe restating the tuple with different
    geometry would still produce 16 bits.
    """

    InteropRefusal = ledger_module.InteropRefusal

    def __init__(self, rows=None, record=None) -> None:
        self.rows = dict(ledger_module.catalogue_rows() if rows is None else rows)
        self.record = ledger_module.load_ledger() if record is None else record

    def catalogue_rows(self) -> dict:
        return self.rows

    def load_ledger(self) -> dict:
        return self.record


class EditionSixRegisterSeamTests(unittest.TestCase):
    """The projection layer resolves its tuple in the pinned register or refuses before any byte.

    Three claims, each with the arm that would go red if the claim were decoration. The register is
    consulted: an unregistered triple refuses with ``LIN_TUPLE_UNREGISTERED`` while the registered one
    resolves through the same call, and a probe register that omits the triple refuses a triple the
    live register carries. The numbers are the register's: a probe that restates the LIN tuple at
    ``17:0:8``/``uint8`` yields an eight-bit field, which no table in the module could produce. The
    refusals are distinct from each other: unbound, unregistered, unledgered, disagreeing and foreign
    family are five named tokens, and a tuple part that cannot even be a key refuses as
    ``TUPLE_SHAPE_INVALID`` rather than escaping the :class:`LinRefusal` contract with a ``TypeError``.

    Nothing here asserts a tier. Which row the ledger should carry for this path, and at what
    evidence level, is the orchestrator's call against the whole ledger.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.authority = catalogue_rows()
        cls.key = next(key for key in cls.authority if key[0] == "LIN")
        cls.row = ledger_row(ROW_ID)

    def setUp(self) -> None:
        saved = projection_model.bind_mapping_register(ledger_module)
        self.addCleanup(projection_model.bind_mapping_register, saved)

    def near_miss_key(self) -> tuple:
        """The registered triple with its bit width moved off the register, derived not remembered."""
        target, edition, selector = self.key
        frame, start, width = (int(part) for part in selector.split(":"))
        return (target, edition, f"{frame}:{start}:{width - 8}")

    def test_the_register_hands_back_the_row_it_declares_for_the_triple(self):
        authority = register_tuple_row(*self.key)
        self.assertEqual(authority, self.authority[self.key])
        tuple_ = registered_tuple(*self.key)
        self.assertEqual(tuple_["row_id"], self.row["id"])
        self.assertEqual((tuple_["frame_id"], tuple_["start_bit"], tuple_["bit_count"]),
                         check_frame_selector(self.key[0], self.key[2]))
        self.assertEqual(tuple_["selector"], self.key[2])
        self.assertEqual(tuple_["edition"], self.key[1])
        for field in ("member", "datatype", "unit", "meaning"):
            self.assertEqual(tuple_[field], authority[field], field)
        self.assertEqual(tuple_["permitted_loss"], list(authority["loss"]))
        self.assertEqual(tuple_["required_preservation"], list(authority["mandatory"]))

    def test_the_registered_exchange_writes_the_bytes_the_legs_alone_write(self):
        """The seam resolves a tuple; the encode and decode legs are unchanged by it."""
        frame, _, width = check_frame_selector(self.key[0], self.key[2])
        via_register = registered_round_trip(*self.key, 0x1234)
        via_row = round_trip(tuple_row(ledger_row(ROW_ID)), 0x1234, data_length=(width + 7) // 8)
        self.assertEqual(via_register["encoded"]["frame_hex"], via_row["encoded"]["frame_hex"])
        self.assertEqual(via_register["encoded"]["frame_hex"], model.encode_frame(
            frame, model.insert_signal(bytes((width + 7) // 8), model.Signal(
                name="probe_field", start_bit=0, bit_count=width), 0x1234)).hex())
        self.assertEqual(via_register["decoded"]["value"], 0x1234)
        self.assertEqual(via_register["preserved"], True)

    def test_the_register_provenance_is_carried_in_the_artifact(self):
        result = registered_round_trip(*self.key, 1)
        self.assertEqual(result["register"]["tuple"], list(self.key))
        self.assertEqual(result["register"]["row_id"], self.row["id"])
        self.assertEqual(result["register"]["lookup"],
                         "engineering.integration.oaif.edition6_interop_ledger.catalogue_rows")

    def test_a_triple_the_register_does_not_carry_refuses_naming_every_part(self):
        for key in (self.near_miss_key(), (self.key[0], self.key[1] + "-x", self.key[2]),
                    ("Modbus", "1.0", "1")):
            with self.subTest(key=key):
                self.assertNotIn(key, self.authority, "the control needs a triple absent from the register")
                refusal = refusal_of(lambda key=key: registered_tuple(*key))
                self.assertEqual(refusal.reason, "LIN_TUPLE_UNREGISTERED")
                for part in key:
                    self.assertIn(repr(part), refusal.where, str(refusal))
                self.assertIn("declares no row for it", str(refusal))
                self.assertIn("Edition 6 register carries", str(refusal))

    def test_the_absence_refusal_is_not_vacuous_the_registered_triple_resolves(self):
        """Both arms in one case: a seam that refused everything would pass the assertion above."""
        self.assertEqual(registered_tuple(*self.key)["selector"], self.key[2])
        self.assertEqual(registered_round_trip(*self.key, 7)["decoded"]["value"], 7)
        self.assertEqual(refusal_token(lambda: registered_round_trip(*self.near_miss_key(), 7)),
                         "LIN_TUPLE_UNREGISTERED")

    def test_an_unregistered_triple_leaves_no_frame_to_read(self):
        key = self.near_miss_key()
        try:
            registered_round_trip(*key, 7)
        except model.LinRefusal as refusal:
            self.assertEqual(refusal.reason, "LIN_TUPLE_UNREGISTERED")
        else:
            self.fail(f"the register declares no row for {key} and the seam projected one anyway")
        self.assertEqual(encode_projection(tuple_row(self.row), 7, checksum_mode="enhanced",
                                          data_length=2)["frame_id"],
                         check_frame_selector(self.key[0], self.key[2])[0],
                         "the refusal above must not have come from the frame layer refusing to build")

    def test_a_probe_register_that_drops_the_tuple_moves_the_refusal(self):
        """The load-bearing case: the numbers come from the register, not from this package."""
        projection_model.bind_mapping_register(_ProbeRegister(rows={}))
        self.assertEqual(refusal_token(lambda: registered_tuple(*self.key)), "LIN_TUPLE_UNREGISTERED")
        self.assertEqual(refusal_token(lambda: registered_round_trip(*self.key, 1)),
                         "LIN_TUPLE_UNREGISTERED")
        projection_model.bind_mapping_register(ledger_module)
        self.assertEqual(registered_tuple(*self.key)["selector"], self.key[2])

    def test_the_frame_geometry_follows_a_register_that_states_a_different_tuple(self):
        """A probe restating the tuple at eight bits yields eight bits, which a local table cannot."""
        key = (self.key[0], self.key[1], f"{self.key[2].split(':')[0]}:0:8")
        rows = {key: dict(self.authority[self.key], selector=key[2], datatype="uint8")}
        record = {"rows": [dict(row, selector=key[2], datatype="uint8")
                           if row.get("id") == self.row["id"] else row
                           for row in load_ledger()["rows"]]}
        projection_model.bind_mapping_register(_ProbeRegister(rows=rows, record=record))
        tuple_ = registered_tuple(*key)
        self.assertEqual((tuple_["selector"], tuple_["bit_count"], tuple_["datatype"]),
                         (key[2], 8, "uint8"))
        result = registered_round_trip(*key, 0x5A)
        self.assertEqual(result["encoded"]["data_length"], 1)
        self.assertEqual(result["decoded"]["value"], 0x5A)
        self.assertEqual(result["encoded"]["payload_hex"], "5a")
        self.assertEqual(refusal_token(lambda: registered_tuple(*self.key)), "LIN_TUPLE_UNREGISTERED")

    def test_a_register_row_that_disagrees_with_the_ledger_refuses_naming_the_field(self):
        """Neither half is preferred: the corpus and the ledger have to state the same tuple."""
        for field, corpus_field, poison in (("unit", "unit", "m/s"),
                                           ("meaning", "meaning", "wheel-speed"),
                                           ("permitted_loss", "loss", ["nothing"]),
                                           ("required_preservation", "mandatory", ["identity"])):
            rows = {self.key: dict(self.authority[self.key], **{corpus_field: poison})}
            projection_model.bind_mapping_register(_ProbeRegister(rows=rows))
            with self.subTest(field=field):
                refusal = refusal_of(lambda: registered_tuple(*self.key))
                self.assertEqual(refusal.reason, "REGISTER_LEDGER_DISAGREEMENT", field)
                self.assertIn(f"field {field!r}", refusal.where)
                self.assertIn(self.row["id"], str(refusal))
            projection_model.bind_mapping_register(ledger_module)
        self.assertEqual(registered_tuple(*self.key)["row_id"], self.row["id"])

    def test_a_triple_the_register_carries_and_the_ledger_does_not_refuse_as_unledgered(self):
        record = {"rows": [row for row in load_ledger()["rows"] if row.get("id") != self.row["id"]]}
        projection_model.bind_mapping_register(_ProbeRegister(record=record))
        refusal = refusal_of(lambda: registered_tuple(*self.key))
        self.assertEqual(refusal.reason, "LIN_TUPLE_NOT_LEDGERED")
        self.assertIn("catalogue rows for a triple the Edition 6 register does carry", str(refusal))
        projection_model.bind_mapping_register(ledger_module)
        self.assertEqual(registered_tuple(*self.key)["row_id"], self.row["id"])

    def test_an_unbound_register_refuses_before_any_tuple_is_resolved(self):
        saved = projection_model.unbind_mapping_register()
        self.addCleanup(projection_model.bind_mapping_register, saved)
        self.assertIsNone(projection_model._REGISTER)
        for action in (lambda: registered_tuple(*self.key),
                       lambda: registered_round_trip(*self.key, 1),
                       lambda: register_tuple_row(*self.key)):
            with self.subTest(action=action):
                refusal = refusal_of(action)
                self.assertEqual(refusal.reason, "MAPPING_REGISTER_UNBOUND")
                self.assertIn("bind_mapping_register", str(refusal))
                self.assertIn("private tuple table", str(refusal))

    def test_a_module_that_cannot_answer_the_register_refuses_to_be_bound(self):
        class StandIn:
            def catalogue_rows(self):
                return {}

        self.assertEqual(refusal_token(lambda: projection_model.bind_mapping_register(StandIn())),
                         "REGISTER_CAPABILITY_ABSENT")
        self.assertIs(projection_model.mapping_register(), ledger_module,
                      "a refused bind must not have replaced the bound register")

    def test_a_registered_tuple_of_another_family_refuses_as_mismatch_not_as_absence(self):
        """Two different facts, two different tokens: absent from the register is not wrong family."""
        other = next((key for key in self.authority if key[0] != "LIN"), None)
        self.assertIsNotNone(other, "the register lost every non-LIN tuple, so this case proves nothing")
        self.assertIn(other, catalogue_rows(), "the probe triple is not in the register after all")
        refusal = refusal_of(lambda: registered_tuple(*other))
        self.assertEqual(refusal.reason, "TUPLE_TARGET_MISMATCH")
        self.assertIn("this layer projects LIN", str(refusal))
        self.assertEqual(refusal_token(lambda: registered_tuple("Nope", "0", "1")),
                         "LIN_TUPLE_UNREGISTERED")

    def test_a_tuple_part_that_is_not_a_string_refuses_as_shape_not_as_type_error(self):
        for key in (("LIN", 1, "17:0:16"), (["LIN"], "2.2A", "17:0:16"), ("LIN", "  ", "17:0:16")):
            with self.subTest(key=key):
                refusal = refusal_of(lambda key=key: registered_tuple(*key))
                self.assertEqual(refusal.reason, "TUPLE_SHAPE_INVALID", repr(key))
        self.assertEqual(registered_tuple(*self.key)["row_id"], self.row["id"])

    def test_the_seam_is_the_projection_layer_and_the_frame_layer_stays_out_of_it(self):
        for name in ("bind_mapping_register", "register_tuple_row", "registered_tuple",
                     "registered_round_trip", "mapping_register", "unbind_mapping_register",
                     "register_ledger_row"):
            self.assertIn(name, projection_model.__all__, f"{name} missing from the projection __all__")
            self.assertFalse(hasattr(model, name),
                             f"oaif6_lin_frame grew a register seam of its own: {name}")
        self.assertIs(registered_tuple, projection_model.registered_tuple)
        self.assertIs(registered_round_trip, projection_model.registered_round_trip)
        self.assertEqual(projection_model.REGISTER_CAPABILITIES,
                         ("catalogue_rows", "load_ledger", "InteropRefusal"))
        self.assertEqual(projection_model.REGISTER_FAMILY, "LIN")


if __name__ == "__main__":
    unittest.main()
