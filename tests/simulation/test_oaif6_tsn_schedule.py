# SPDX-License-Identifier: Apache-2.0
"""Byte-pinned and authority-pinned tests for the Edition 6 TSN gate control list codec.

Every byte expectation below is written from the declared little-endian field layout -- an entry is
``<qI`` (signed 64-bit time-interval length, then 32-bit gate states), a stream is ``<BQQH`` (wire
version, base time, cycle time, entry count) -- and not read back out of the encoder, so the codec is
pinned rather than merely self-consistent. The tuple law is likewise not restated here: the register row
is read at test time through the bound seam, exactly as
``tests/simulation/test_oaif6_amqp_frames.py:37`` and ``tests/simulation/test_oaif6_binding_seam.py:34``
bind it, and the register-deletion control below rebinds the authority to a copy with this lane's row
removed to prove the answer moves with the register rather than with this file.

What a pass here does not establish. No ``tc`` is invoked, no interface is allocated, and no NIC, switch,
talker or listener is contacted: the far end of every stream below is ZARC's own decoder, so schedule
installation and transmission are NOT RUN, target behaviour is NOT_ESTABLISHED, native 802.1Qbv support
is NOT_CONFERRED, and ``observed_on`` is NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET. Because the
register declares this tuple's loss as ``schedule``, no test below asserts a latency, jitter or ordering
figure either -- there is nothing for such an assertion to be about.
"""
import json
import struct
import types
import unittest

from engineering.integration.oaif import edition6_interop_ledger as ledger_module
from engineering.integration.oaif.edition6_interop_ledger import InteropRefusal, catalogue_rows, load_ledger
from engineering.simulation import oaif6_binding_seam as binding_seam
from engineering.simulation.oaif6_tsn_schedule import (
    ENTRY_SIZE, FAMILY, MAX_ENTRIES, MAX_GATE_STATES, MAX_NANOS, MAX_SAMPLE, MAX_STREAM_BYTES,
    NOT_CONFERRED,
    NOT_ESTABLISHED, NOT_RUN, OBSERVED_ON, REFUSAL_TOKENS, SCOPE_LIMITATION, STREAM_HEADER_SIZE,
    TIMING_CLAIM, TsnRefusal, GateControlListReader, GateEntry, decode_entry, decode_gate_control_list,
    decode_stream_header, edition6_schedule_for_tuple, encode_entry, encode_gate_control_list,
    encode_speed_sample, encode_stream_header, frame_length, gate_control_list, gate_entry,
    reparse_with_reader, resolve_tsn_row, stream_length,
)

#: Bound at import so this lane's register reads reach the real Edition 6 register rather than refusing
#: ``LEDGER_SEAM_UNBOUND``: the same shape the AMQP and seam suites use.
binding_seam.bind_ledger_authority(ledger_module)

#: The one tuple this lane may key to, and the row that states it. Read, never assumed.
TSN_TUPLE = (FAMILY, "OAIF TSN subset 1", "Speed")
ROW_ID = "E6I-30-TSN"
#: A triple no Edition 6 bundle states, so the unregistered refusal is about the register.
ABSENT_TUPLE = (FAMILY, "OAIF TSN subset 1", "SpeedNotInAnyRegister")

#: The layout this module declares, spelled out as octets from the field arithmetic.
BASE_NS, CYCLE_NS = 1000, 10000
TWO_ENTRIES = (gate_entry(0b0001, 4000), gate_entry(0b1110, 6000))
HEADER_HEX = "01" + struct.pack("<Q", BASE_NS).hex() + struct.pack("<Q", CYCLE_NS).hex() + "0200"
ENTRY_ZERO_HEX = "a00f000000000000" + "01000000"        # 4000 ns then gate states 0b0001
ENTRY_ONE_HEX = "7017000000000000" + "0e000000"         # 6000 ns then gate states 0b1110
STREAM_HEX = HEADER_HEX + ENTRY_ZERO_HEX + ENTRY_ONE_HEX


def refusal(call, *args, **kwargs):
    """Run a call that must refuse and hand back the exception, so the reason token can be named."""
    try:
        call(*args, **kwargs)
    except (TsnRefusal, binding_seam.SeamRefusal, InteropRefusal) as caught:
        return caught
    raise AssertionError(f"{call!r} returned instead of refusing")


def bent_catalogue(mutate):
    """The real register with one TSN row copy bent by ``mutate``: a refusal-path authority only."""
    rows = dict(catalogue_rows())
    rows[TSN_TUPLE] = mutate(dict(rows[TSN_TUPLE]))
    return rows


def authority(catalogue=None, rows=None):
    """A bindable stand-in: the real ledger with the catalogue rows or the ledger record replaced."""
    record = json.loads(json.dumps(load_ledger())) if rows is None else \
        rows(record=json.loads(json.dumps(load_ledger())))
    return types.SimpleNamespace(
        catalogue_rows=(ledger_module.catalogue_rows if catalogue is None else (lambda: dict(catalogue))),
        bundle_mapping_rows=ledger_module.bundle_mapping_rows,
        load_ledger=lambda: record, require_admitted=ledger_module.require_admitted,
        assert_no_mandatory_loss=ledger_module.assert_no_mandatory_loss,
        conversion_factor=ledger_module.conversion_factor, InteropRefusal=ledger_module.InteropRefusal)


def without_row(record):
    """The committed ledger with this lane's catalogue row deleted."""
    record["rows"] = [row for row in record["rows"] if row.get("id") != ROW_ID]
    return record


def register_admission(key):
    """(strongest ledger row for a tuple, does the register admit it) -- read from the committed rows.

    Added 2026-12-30 (interoperability wave E integration). This file pinned that the TSN tuple refuses
    admission, which was the register's state the day the lane wrote it and is the state the
    orchestrator's own row edit exists to change: the wave E TSN row is what this module earns. Deriving
    the answer means the assertion still fails if the register and the report disagree in either
    direction, and it names the row the admission is keyed to, which a refusal constant could not.
    """
    rows = [row for row in load_ledger()["rows"]
            if (row["target"], row["edition"], row["selector"]) == key]
    if not rows:
        return None, False
    best = max(rows, key=lambda row: ledger_module.tier_rank(row["evidence_tier"]))
    return best, ledger_module.tier_rank(best["evidence_tier"]) >= \
        ledger_module.tier_rank("METADATA_PROJECTION")


def with_row_field(name, value, record):
    """The committed ledger with one field of this lane's row changed."""
    for row in record["rows"]:
        if row.get("id") == ROW_ID:
            row[name] = value
    return record


def paired(name, value):
    """A bindable authority with register and ledger bent identically on one field.

    Bending only one copy would make the drift check -- which is the point of a different test -- fire
    first; moving both leaves the shape of the row as the only thing the module can object to.
    """
    return authority(
        catalogue=bent_catalogue(lambda row, name=name, value=value: dict(row, **{name: value})),
        rows=lambda record: with_row_field(name, value, record))


class AuthorityBindingTests(unittest.TestCase):
    """The seam binding shape: bound in setUp, restored through ``unbind``/``addCleanup``."""

    def setUp(self):
        previous = binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, previous)

    def test_the_bound_authority_is_the_real_ledger_module(self):
        state = binding_seam.authority_state()
        self.assertEqual(state["authority"], ledger_module.__name__)
        self.assertEqual(state["corpus"], ledger_module.CATALOGUE)
        self.assertEqual(state["native_protocol_support"], "NOT_CONFERRED")

    def test_an_unbound_seam_refuses_before_this_module_reads_anything(self):
        previous = binding_seam.unbind_ledger_authority()
        self.addCleanup(binding_seam.bind_ledger_authority, previous)
        caught = refusal(resolve_tsn_row, *TSN_TUPLE)
        self.assertEqual(caught.reason, "LEDGER_SEAM_UNBOUND")
        self.assertIn("edition6_interop_ledger", str(caught))
        self.assertEqual(refusal(edition6_schedule_for_tuple, *TSN_TUPLE, TWO_ENTRIES,
                                 base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS).reason,
                         "LEDGER_SEAM_UNBOUND")

    def test_the_row_this_module_resolves_is_the_register_own(self):
        row = resolve_tsn_row(*TSN_TUPLE)
        authority_row = catalogue_rows()[TSN_TUPLE]
        self.assertEqual(row["row_id"], ROW_ID)
        self.assertEqual(row["tuple"], list(TSN_TUPLE))
        for name in ("member", "datatype", "unit", "meaning"):
            self.assertEqual(row[name], authority_row[name])
        self.assertEqual(row["declared_loss"], list(authority_row["loss"]))
        self.assertEqual(row["mandatory"], sorted(authority_row["mandatory"]))
        self.assertEqual(row["direction"], "out")
        self.assertEqual(row["timing_claim"], TIMING_CLAIM)

    def test_an_unregistered_tuple_refuses_by_name(self):
        caught = refusal(resolve_tsn_row, *ABSENT_TUPLE)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        for text in ("mappings.json", repr(ABSENT_TUPLE)):
            self.assertIn(text, str(caught))

    def test_an_incomplete_tuple_refuses_before_the_register_is_keyed(self):
        self.assertEqual(refusal(resolve_tsn_row, FAMILY, "OAIF TSN subset 1", "").reason,
                         "TUPLE_INCOMPLETE")
        self.assertEqual(refusal(resolve_tsn_row, "", "OAIF TSN subset 1", "Speed").reason,
                         "TUPLE_INCOMPLETE")

    def test_the_ledger_row_being_deleted_flips_the_answer(self):
        # Positive control first: the same call succeeds against the real register.
        self.assertEqual(resolve_tsn_row(*TSN_TUPLE)["row_id"], ROW_ID)
        binding_seam.bind_ledger_authority(authority(rows=without_row))
        self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, "LEDGER_ROW_ABSENT")
        # And the register itself is untouched by that deletion: a different row still resolves.
        self.assertIn(("FMI", "3.0.2", "Speed"), binding_seam.catalogue_rows())

    def test_a_register_copy_that_drifts_from_the_ledger_is_refused(self):
        binding_seam.bind_ledger_authority(
            authority(catalogue=bent_catalogue(lambda row: dict(row, meaning="packet"))))
        caught = refusal(resolve_tsn_row, *TSN_TUPLE)
        self.assertEqual(caught.reason, "ROW_DISAGREES_WITH_REGISTER")
        self.assertIn("meaning", str(caught))

    def test_a_row_that_is_not_a_stream_or_not_uint16_is_refused(self):
        # Both copies move together, so the shape check is what objects rather than the drift check.
        for name, value, reason in (("member", "property", "MEMBER_UNSUPPORTED"),
                                    ("datatype", "float32", "DATATYPE_UNSUPPORTED"),
                                    ("unit", "km/h", "UNIT_UNSUPPORTED")):
            with self.subTest(reason=reason):
                binding_seam.bind_ledger_authority(paired(name, value))
                self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, reason)

    def test_a_loss_free_row_is_refused_because_a_schedule_is_a_clock_contract(self):
        for loss in ([], ["delivery"]):
            with self.subTest(loss=loss):
                binding_seam.bind_ledger_authority(
                    authority(catalogue=bent_catalogue(lambda row, loss=loss: dict(row, loss=loss))))
                self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason,
                                 "REGISTER_LOSS_UNDECLARED")

    def test_an_inbound_row_is_refused_because_only_a_talker_leg_is_projected(self):
        # direction lives on the ledger row only, so bending the record is the honest control.
        binding_seam.bind_ledger_authority(
            authority(rows=lambda record: with_row_field("direction", "in", record)))
        caught = refusal(edition6_schedule_for_tuple, *TSN_TUPLE, TWO_ENTRIES,
                         base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS)
        self.assertEqual(caught.reason, "DIRECTION_UNSUPPORTED")
        # The row itself still resolves: the refusal is about the leg, not about an unreadable tuple.
        self.assertEqual(resolve_tsn_row(*TSN_TUPLE)["direction"], "in")


class LayoutTests(unittest.TestCase):
    def test_the_sizes_are_the_declared_field_arithmetic(self):
        self.assertEqual(ENTRY_SIZE, struct.calcsize("<qI"))
        self.assertEqual(ENTRY_SIZE, 12)
        self.assertEqual(STREAM_HEADER_SIZE, struct.calcsize("<BQQH"))
        self.assertEqual(STREAM_HEADER_SIZE, 19)
        self.assertEqual(stream_length(0), 19)
        self.assertEqual(stream_length(1), 31)
        self.assertEqual(stream_length(256), 19 + 12 * 256)
        self.assertEqual(MAX_STREAM_BYTES, stream_length(MAX_ENTRIES))

    def test_an_entry_is_little_endian_interval_then_gate_states(self):
        self.assertEqual(encode_entry(gate_entry(0b0001, 4000)), bytes.fromhex(ENTRY_ZERO_HEX))
        self.assertEqual(encode_entry(gate_entry(0b1110, 6000)), bytes.fromhex(ENTRY_ONE_HEX))
        self.assertEqual(encode_entry(gate_entry(0, 1)),
                         bytes.fromhex("0100000000000000" + "00000000"))
        self.assertEqual(encode_entry(gate_entry(MAX_GATE_STATES, MAX_NANOS)),
                         bytes.fromhex(struct.pack("<q", MAX_NANOS).hex() + "ffffffff"))

    def test_the_header_is_version_base_cycle_and_count(self):
        header = encode_stream_header(gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS,
                                                        cycle_time_ns=CYCLE_NS))
        self.assertEqual(header.hex(), HEADER_HEX)
        self.assertEqual(len(header), STREAM_HEADER_SIZE)
        self.assertEqual(header[0], 1)

    def test_a_two_entry_stream_is_pinned_octet_for_octet(self):
        stream = encode_gate_control_list(gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS,
                                                            cycle_time_ns=CYCLE_NS))
        self.assertEqual(stream.hex(), STREAM_HEX)
        self.assertEqual(len(stream), stream_length(2))

    def test_the_sample_is_one_little_endian_uint16(self):
        self.assertEqual(encode_speed_sample(0), b"\x00\x00")
        self.assertEqual(encode_speed_sample(1234), bytes.fromhex("d204"))
        self.assertEqual(encode_speed_sample(MAX_SAMPLE), b"\xff\xff")


class ScheduleLawTests(unittest.TestCase):
    def test_a_list_that_tiles_its_cycle_is_accepted(self):
        schedule = gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS)
        self.assertEqual(schedule.total_ns, 10000)
        self.assertEqual(schedule.tiling_delta_ns, 0)
        self.assertEqual(schedule.entry_count, 2)
        self.assertEqual(schedule.cycle_time_ns, CYCLE_NS)

    def test_a_list_that_under_runs_the_cycle_refuses_naming_the_shortfall(self):
        # The delta this module names is (declared cycle - sum of entries), so an under-run is positive.
        caught = refusal(gate_control_list, (gate_entry(1, 4000),), base_time_ns=0, cycle_time_ns=5000)
        self.assertEqual(caught.reason, "SCHEDULE_DOES_NOT_TILE_CYCLE")
        self.assertIn("+1000 ns", str(caught))
        self.assertEqual(gate_control_list((gate_entry(1, 5000),), base_time_ns=0,
                                           cycle_time_ns=5000).tiling_delta_ns, 0)

    def test_a_list_that_over_runs_the_cycle_refuses_naming_the_excess(self):
        caught = refusal(gate_control_list, (gate_entry(1, 4000), gate_entry(1, 3000)),
                         base_time_ns=0, cycle_time_ns=5000)
        self.assertEqual(caught.reason, "SCHEDULE_DOES_NOT_TILE_CYCLE")
        self.assertIn("-2000 ns", str(caught))

    def test_a_zero_length_or_negative_interval_refuses(self):
        for interval in (0, -1, -10000, -(2**63) - 1, 2**63):
            with self.subTest(interval=interval):
                self.assertEqual(refusal(gate_entry, 1, interval).reason, "ENTRY_INTERVAL_INVALID")

    def test_a_non_integer_interval_refuses_rather_than_rounding(self):
        for interval in (5.0, "500", None, True, False, struct, b"500"):
            with self.subTest(interval=interval):
                self.assertEqual(refusal(gate_entry, 1, interval).reason, "ENTRY_INTERVAL_TYPE")

    def test_a_gate_state_outside_the_encoded_field_refuses(self):
        for mask in (-1, MAX_GATE_STATES + 1, 2**64, "1", 1.0, True, None):
            with self.subTest(mask=mask):
                self.assertEqual(refusal(gate_entry, mask, 100).reason, "GATE_STATE_TYPE")

    def test_a_base_time_outside_the_unsigned_field_refuses(self):
        for base in (-1, 2**64, 1.5, "0", None):
            with self.subTest(base=base):
                reason = refusal(gate_control_list, TWO_ENTRIES, base_time_ns=base,
                                 cycle_time_ns=CYCLE_NS).reason
                self.assertIn(reason, ("ENTRY_INTERVAL_TYPE", "ENTRY_INTERVAL_INVALID"))

    def test_an_empty_or_mis_typed_entry_collection_refuses(self):
        self.assertEqual(refusal(gate_control_list, (), base_time_ns=0, cycle_time_ns=10).reason,
                         "ENTRY_LIST_EMPTY")
        self.assertEqual(refusal(gate_control_list, [gate_entry(1, 10)], base_time_ns=0,
                                 cycle_time_ns=10).reason, "ENTRY_LIST_TYPE")
        self.assertEqual(refusal(gate_control_list, (gate_entry(1, 10), (1, 10)), base_time_ns=0,
                                 cycle_time_ns=20).reason, "ENTRY_TYPE")
        self.assertEqual(refusal(encode_entry, (1, 10)).reason, "ENTRY_TYPE")
        self.assertEqual(refusal(encode_gate_control_list, "not a schedule").reason, "ENTRY_TYPE")

    def test_the_entry_bound_is_256_and_it_is_encodable(self):
        self.assertEqual(refusal(gate_control_list, tuple(gate_entry(1, 1) for _ in range(257)),
                                 base_time_ns=0, cycle_time_ns=257).reason, "ENTRY_COUNT_UNSUPPORTED")
        full = tuple(gate_entry(0b11, 7) for _ in range(MAX_ENTRIES))
        schedule = gate_control_list(full, base_time_ns=0, cycle_time_ns=7 * MAX_ENTRIES)
        self.assertEqual(len(encode_gate_control_list(schedule)), stream_length(MAX_ENTRIES))
        self.assertEqual(decode_gate_control_list(encode_gate_control_list(schedule))["entry_count"],
                         MAX_ENTRIES)

    def test_the_class_arithmetic_is_over_the_list_only(self):
        schedule = gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS)
        self.assertEqual(schedule.classes, 4)
        self.assertEqual(schedule.open_intervals(), ((0, 4000), (1, 6000), (2, 6000), (3, 6000)))
        closed = gate_control_list((gate_entry(0, CYCLE_NS),), base_time_ns=0, cycle_time_ns=CYCLE_NS)
        self.assertEqual(closed.classes, 1)
        self.assertEqual(closed.open_intervals(), ((0, 0),))

    def test_the_dict_spelling_uses_the_field_names_the_verifier_compares(self):
        record = gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS,
                                   cycle_time_ns=CYCLE_NS).to_dict()
        self.assertEqual(record["base_time"], BASE_NS)
        self.assertEqual(record["cycle_time"], CYCLE_NS)
        self.assertEqual([entry["cmd"] for entry in record["entries"]], ["S", "S"])
        self.assertEqual([entry["interval"] for entry in record["entries"]], [4000, 6000])
        self.assertEqual([entry["gatemask"] for entry in record["entries"]], [0b0001, 0b1110])


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.schedule = gate_control_list((gate_entry(0b0001, 1000), gate_entry(0b0010, 2000),
                                          gate_entry(0b0100, 3000), gate_entry(0b1000, 4000)),
                                         base_time_ns=7, cycle_time_ns=10000)
        self.stream = encode_gate_control_list(self.schedule)

    def test_a_stream_round_trips_to_the_list_that_produced_it(self):
        decoded = decode_gate_control_list(self.stream)
        self.assertEqual(decoded["entries"], self.schedule.entries)
        self.assertEqual(decoded["base_time_ns"], 7)
        self.assertEqual(decoded["cycle_time_ns"], 10000)
        self.assertEqual(decoded["tiling_delta_ns"], 0)
        self.assertEqual(decoded["entry_count"], 4)
        self.assertEqual(decoded["octets"], len(self.stream))

    def test_a_two_message_stream_survives_every_byte_split(self):
        stream = self.stream + self.stream
        for cut in range(1, len(stream)):
            with self.subTest(cut=cut):
                reader = GateControlListReader()
                first = reader.feed(stream[:cut])
                second = reader.feed(stream[cut:])
                self.assertEqual(len(first) + len(second), 2, f"split at {cut} lost or duplicated a frame")
                self.assertEqual(reader.buffered_octets, 0)
                reader.close()

    def test_a_single_stream_survives_octet_by_octet_feeding(self):
        for cut in range(1, len(self.stream)):
            with self.subTest(cut=cut):
                reader = GateControlListReader()
                produced = reader.feed(self.stream[:cut])
                self.assertEqual(produced, [])
                self.assertEqual(reader.buffered_octets, cut)
                self.assertEqual(len(reader.feed(self.stream[cut:])), 1)
                reader.close()

    def test_the_projection_re_feeds_its_own_stream(self):
        report = edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                            cycle_time_ns=CYCLE_NS)
        self.assertEqual(report["reader_round_trip"]["entries"], TWO_ENTRIES)
        self.assertEqual(report["expected_stream_octets"], len(report["stream"]))

    def test_every_truncation_refuses_rather_than_guessing_an_entry(self):
        for cut in range(0, len(self.stream)):
            with self.subTest(cut=cut):
                caught = refusal(decode_gate_control_list, self.stream[:cut])
                self.assertIn(caught.reason, ("STREAM_TRUNCATED", "ENTRY_TRUNCATED"))

    def test_a_trailing_tail_is_refused_not_dropped(self):
        self.assertEqual(refusal(decode_gate_control_list, self.stream + b"\x00").reason,
                         "STREAM_TRAILING_BYTES")
        self.assertEqual(refusal(decode_gate_control_list, self.stream[:-1]).reason, "STREAM_TRUNCATED")

    def test_a_short_entry_window_is_refused_at_its_own_offset(self):
        self.assertEqual(refusal(decode_entry, self.stream[:STREAM_HEADER_SIZE + 11],
                                 STREAM_HEADER_SIZE).reason, "ENTRY_TRUNCATED")
        self.assertEqual(decode_entry(self.stream, STREAM_HEADER_SIZE), self.schedule.entries[0])

    def test_an_unknown_wire_version_or_entry_count_is_refused(self):
        foreign = struct.pack("<BQQH", 2, 0, 10000, 1) + encode_entry(gate_entry(1, 10000))
        self.assertEqual(refusal(decode_stream_header, foreign).reason, "STREAM_VERSION_UNSUPPORTED")
        for count in (0, MAX_ENTRIES + 1, 65535):
            with self.subTest(count=count):
                self.assertEqual(refusal(frame_length, struct.pack("<BQQH", 1, 0, 10000, count)).reason,
                                 "ENTRY_COUNT_UNSUPPORTED")

    def test_a_header_only_stream_is_truncated_not_empty(self):
        self.assertEqual(refusal(decode_stream_header, self.stream[:STREAM_HEADER_SIZE - 1]).reason,
                         "STREAM_TRUNCATED")
        self.assertEqual(refusal(frame_length, self.stream[:STREAM_HEADER_SIZE - 1]).reason,
                         "STREAM_TRUNCATED")

    def test_a_runaway_buffer_is_refused_instead_of_absorbed(self):
        reader = GateControlListReader()
        reader.feed(struct.pack("<BQQH", 1, 0, 7 * MAX_ENTRIES, MAX_ENTRIES))
        self.assertEqual(refusal(reader.feed, b"\x00" * MAX_STREAM_BYTES).reason,
                         "STREAM_BUFFER_OVERSIZED")

    def test_an_open_reader_close_refuses_the_tail(self):
        reader = GateControlListReader()
        reader.feed(self.stream + self.stream[:5])
        self.assertEqual(reader.buffered_octets, 5)
        self.assertEqual(refusal(reader.close).reason, "STREAM_TRUNCATED")
        complete = GateControlListReader()
        complete.feed(self.stream)
        complete.close()

    def test_bytes_are_the_only_accepted_buffer(self):
        reader = GateControlListReader()
        self.assertEqual(refusal(reader.feed, bytearray(self.stream)).reason, "STREAM_TYPE")
        self.assertEqual(refusal(decode_gate_control_list, self.stream.decode("latin-1")).reason,
                         "STREAM_TYPE")
        self.assertEqual(refusal(decode_entry, memoryview(self.stream)).reason, "STREAM_TYPE")

    def test_feeding_in_every_chunk_size_reconstructs_the_stream(self):
        joined = self.stream + self.stream + self.stream
        for chunk in (1, 2, 3, 5, 7, 11, 19, 31, len(joined)):
            with self.subTest(chunk=chunk):
                produced = []
                reader = GateControlListReader()
                for start in range(0, len(joined), chunk):
                    produced += reader.feed(joined[start:start + chunk])
                self.assertEqual(len(produced), 3)
                self.assertEqual([out["entry_count"] for out in produced], [4, 4, 4])
                reader.close()

    def test_the_reader_chunk_argument_is_validated(self):
        self.assertEqual(refusal(reparse_with_reader, self.stream, 0).reason, "CHUNK_SIZE_INVALID")


class ProjectionTests(unittest.TestCase):
    """The cited entrypoint: it resolves the tuple, encodes the bytes and reads them back."""

    def setUp(self):
        previous = binding_seam.bind_ledger_authority(ledger_module)
        self.addCleanup(binding_seam.bind_ledger_authority, previous)

    def test_the_projection_encodes_a_registered_schedule(self):
        report = edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                            cycle_time_ns=CYCLE_NS, sample=1234)
        self.assertEqual(report["row_id"], ROW_ID)
        self.assertEqual(report["tuple"], list(TSN_TUPLE))
        self.assertEqual(report["member"], "stream")
        self.assertEqual(report["datatype"], "uint16")
        self.assertEqual(report["declared_loss"], ["schedule"])
        self.assertEqual(report["stream"].hex(), STREAM_HEX)
        self.assertEqual(report["decoded"]["entries"], TWO_ENTRIES)
        self.assertEqual(report["reentry"], TWO_ENTRIES)
        self.assertEqual(report["sample_octets"], 2)
        self.assertEqual(report["sample_stream"], bytes.fromhex("d204"))
        self.assertEqual(report["tiling_delta_ns"], 0)
        self.assertEqual(report["evidence_ceiling"], "SYNTHETIC_EXCHANGE")
        # The ledger's own surface grade for shipped src/ code, taken from the eleven rows already at
        # this tier, not a wider word this lane invented for itself.
        self.assertEqual(report["binding_surface"], "REAL_IMPLEMENTATION")
        self.assertEqual(report["fixture_status"], "SHIPPED_SRC_CODE_NOT_A_TEST_FIXTURE")
        # Rewritten 2026-12-30 (interoperability wave E integration): this asserted a refusal constant
        # that the wave's own row exists to retire. The report's admission half must equal the register's
        # answer, and the row it names must be the strongest one the ledger holds for the tuple.
        best, admits = register_admission(TSN_TUPLE)
        self.assertIsNotNone(best, f"no ledger row carries {TSN_TUPLE}")
        self.assertEqual(report["admission"]["admitted"], admits)
        if admits:
            self.assertIsNone(report["admission"]["reason"])
            self.assertEqual(report["admission"]["row_id"], best["id"])
            self.assertEqual(report["admission"]["evidence_tier"], best["evidence_tier"])
        else:
            self.assertEqual(report["admission"]["reason"], "INTEROP_UNSUPPORTED")

    def test_the_projection_refuses_a_schedule_that_does_not_tile(self):
        caught = refusal(edition6_schedule_for_tuple, *TSN_TUPLE, (gate_entry(1, 4000),),
                         base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS)
        self.assertEqual(caught.reason, "SCHEDULE_DOES_NOT_TILE_CYCLE")

    def test_the_projection_refuses_an_unregistered_tuple(self):
        caught = refusal(edition6_schedule_for_tuple, *ABSENT_TUPLE, TWO_ENTRIES,
                         base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS)
        self.assertEqual(caught.reason, "MAPPING_ROW_ABSENT")
        self.assertIn(repr(ABSENT_TUPLE), str(caught))

    def test_the_projection_refuses_a_sample_wider_than_the_declared_datatype(self):
        for sample in (MAX_SAMPLE + 1, -1, 1.0, "1", None if False else True):
            with self.subTest(sample=sample):
                self.assertIn(refusal(edition6_schedule_for_tuple, *TSN_TUPLE, TWO_ENTRIES,
                                      base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS,
                                      sample=sample).reason,
                              ("SAMPLE_RANGE", "SAMPLE_TYPE"))

    def test_the_projection_flips_when_the_register_copy_has_this_row_deleted(self):
        # The same call, the same schedule: only the register moves.
        self.assertEqual(edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                                    cycle_time_ns=CYCLE_NS)["row_id"], ROW_ID)
        binding_seam.bind_ledger_authority(authority(rows=without_row))
        caught = refusal(edition6_schedule_for_tuple, *TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                         cycle_time_ns=CYCLE_NS)
        self.assertEqual(caught.reason, "LEDGER_ROW_ABSENT")
        binding_seam.bind_ledger_authority(
            authority(catalogue=bent_catalogue(lambda row: {k: v for k, v in row.items()
                                                            if k != "selector"})))
        self.assertEqual(refusal(resolve_tsn_row, FAMILY, "OAIF TSN subset 1", "Speed").reason,
                         "ROW_DISAGREES_WITH_REGISTER")

    def test_the_projection_states_its_scope_in_the_fail_closed_tokens(self):
        report = edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                            cycle_time_ns=CYCLE_NS)
        self.assertEqual(report["schedule_installation"], NOT_RUN)
        self.assertEqual(report["transmission"], NOT_RUN)
        self.assertEqual(report["target_behaviour"], NOT_ESTABLISHED)
        self.assertEqual(report["native_protocol_support"], NOT_CONFERRED)
        self.assertEqual(report["observed_on"], OBSERVED_ON)
        self.assertEqual(report["timing_claim"], TIMING_CLAIM)
        self.assertEqual(report["latency_claim"], "NOT_AVAILABLE")
        self.assertEqual(report["jitter_claim"], "NOT_AVAILABLE")
        self.assertIn("NOT RUN", report["scope_limitation"])
        self.assertIn("NOT_ESTABLISHED", report["scope_limitation"])
        self.assertIn(OBSERVED_ON, report["scope_limitation"])

    def test_the_projection_produces_no_timing_figure(self):
        report = edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                            cycle_time_ns=CYCLE_NS, sample=7)
        timing_like = [key for key in report
                       if any(word in key for word in ("latency", "jitter", "delay", "deadline",
                                                        "offset_ns", "transit"))]
        for key in timing_like:
            self.assertNotIsInstance(report[key], (int, float), f"{key} would be a timing figure")
        self.assertEqual(report["timing_claim"], "NOT_AVAILABLE_DECLARED_LOSS_SCHEDULE")


class ContainmentTests(unittest.TestCase):
    """Rule 5 and rule 4, checked against this module's own text rather than asserted in prose."""

    def setUp(self):
        import pathlib

        self.path = pathlib.Path(__file__).resolve().parents[2] / \
            "src/engineering/simulation/oaif6_tsn_schedule.py"
        self.text = self.path.read_text(encoding="utf-8")

    def test_the_module_touches_no_substrate_and_no_platform(self):
        for banned in ("subprocess", "shutil.which", "import socket", "socket.socket", "AF_PACKET",
                       "SOCK_RAW", "Popen(", "os.system", "tc qdisc", "ioctl"):
            self.assertNotIn(banned, self.text, f"{banned} would make this a platform claim")

    def test_the_module_imports_no_integration_package(self):
        self.assertNotIn("engineering.integration", self.text)
        self.assertIn("from . import oaif6_binding_seam", self.text)

    def test_the_module_does_not_import_the_read_only_verifier_or_the_gate_model(self):
        # tsn_linux runs `tc` and tsn_gate derives its cycle from its entries; neither is a dependency.
        for banned in ("tsn_linux", "tsn_gate"):
            self.assertNotIn(f"from .{banned}", self.text)
            self.assertNotIn(f"import {banned}", self.text)

    def test_no_token_listed_as_emitted_is_invented(self):
        emitted = set(REFUSAL_TOKENS)
        self.assertIn("SCHEDULE_DOES_NOT_TILE_CYCLE", emitted)
        self.assertGreaterEqual(len(emitted), 20)


def refusal_token_covering_cases():
    """One call per listed refusal token, so the module's own token census cannot lie."""
    stream = encode_gate_control_list(gate_control_list(TWO_ENTRIES, base_time_ns=BASE_NS,
                                                        cycle_time_ns=CYCLE_NS))
    cases = {
        "SCHEDULE_DOES_NOT_TILE_CYCLE": (gate_control_list, (gate_entry(1, 5),),
                                         {"base_time_ns": 0, "cycle_time_ns": 6}),
        "ENTRY_INTERVAL_INVALID": (gate_entry, 1, 0),
        "ENTRY_INTERVAL_TYPE": (gate_entry, 1, 1.5),
        "ENTRY_LIST_EMPTY": (gate_control_list, (), {"base_time_ns": 0, "cycle_time_ns": 1}),
        "ENTRY_LIST_TYPE": (gate_control_list, [gate_entry(1, 1)], {"base_time_ns": 0,
                                                                   "cycle_time_ns": 1}),
        "ENTRY_TYPE": (encode_entry, (1, 10)),
        "GATE_STATE_TYPE": (gate_entry, MAX_GATE_STATES + 1, 1),
        "STREAM_TRUNCATED": (decode_gate_control_list, stream[:5]),
        "ENTRY_TRUNCATED": (decode_entry, stream[:STREAM_HEADER_SIZE + 3], STREAM_HEADER_SIZE),
        "STREAM_TRAILING_BYTES": (decode_gate_control_list, stream + b"\x01"),
        "STREAM_TYPE": (decode_gate_control_list, "not bytes"),
        "STREAM_VERSION_UNSUPPORTED": (frame_length, b"\x09" + stream[1:]),
        "ENTRY_COUNT_UNSUPPORTED": (frame_length, struct.pack("<BQQH", 1, 0, 1, 0)),
        "STREAM_BUFFER_OVERSIZED": (GateControlListReader().feed, b"\x01" * (MAX_STREAM_BYTES + 1)),
        "SAMPLE_RANGE": (encode_speed_sample, MAX_SAMPLE + 1),
        "SAMPLE_TYPE": (encode_speed_sample, "12"),
        "CHUNK_SIZE_INVALID": (reparse_with_reader, stream, 0),
        "TUPLE_INCOMPLETE": (resolve_tsn_row, FAMILY, "OAIF TSN subset 1", ""),
    }
    return cases


class RefusalTokenTests(unittest.TestCase):
    """Every token the module lists is actually raised, and nothing listed is unreachable."""

    def test_each_documented_token_is_raised_by_a_named_call(self):
        for token, case in refusal_token_covering_cases().items():
            call, args = case[0], case[1:-1] if isinstance(case[-1], dict) else case[1:]
            kwargs = case[-1] if isinstance(case[-1], dict) else {}
            with self.subTest(token=token):
                self.assertEqual(refusal(call, *args, **kwargs).reason, token)

    def test_the_register_shaped_tokens_are_raised_against_a_bent_copy(self):
        bends = {"MEMBER_UNSUPPORTED": ("member", "property"),
                 "DATATYPE_UNSUPPORTED": ("datatype", "float32"), "UNIT_UNSUPPORTED": ("unit", "m/s")}
        for token, (name, value) in bends.items():
            with self.subTest(token=token):
                self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)
                binding_seam.bind_ledger_authority(paired(name, value))
                self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, token)
        with self.subTest(token="REGISTER_LOSS_UNDECLARED"):
            self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)
            binding_seam.bind_ledger_authority(
                authority(catalogue=bent_catalogue(lambda row: dict(row, loss=[]))))
            self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, "REGISTER_LOSS_UNDECLARED")

    def test_the_ledger_shaped_tokens_are_raised_against_a_bent_record(self):
        for token, rows in {"LEDGER_ROW_ABSENT": without_row}.items():
            with self.subTest(token=token):
                self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)
                binding_seam.bind_ledger_authority(authority(rows=rows))
                self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, token)
        # DIRECTION_UNSUPPORTED is raised by the projection, not by the register read.
        with self.subTest(token="DIRECTION_UNSUPPORTED"):
            self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)
            binding_seam.bind_ledger_authority(
                authority(rows=lambda record: with_row_field("direction", "in", record)))
            self.assertEqual(refusal(edition6_schedule_for_tuple, *TSN_TUPLE, TWO_ENTRIES,
                                     base_time_ns=BASE_NS, cycle_time_ns=CYCLE_NS).reason,
                             "DIRECTION_UNSUPPORTED")
        # ROW_DISAGREES_WITH_REGISTER needs the two copies to disagree, which paired() prevents.
        with self.subTest(token="ROW_DISAGREES_WITH_REGISTER"):
            self.addCleanup(binding_seam.bind_ledger_authority, ledger_module)
            binding_seam.bind_ledger_authority(
                authority(catalogue=bent_catalogue(lambda row: dict(row, unit="rpm"))))
            self.assertEqual(refusal(resolve_tsn_row, *TSN_TUPLE).reason, "ROW_DISAGREES_WITH_REGISTER")

    def test_the_token_census_covers_every_documented_token(self):
        covered = set(refusal_token_covering_cases())
        covered |= {"MEMBER_UNSUPPORTED", "DATATYPE_UNSUPPORTED", "UNIT_UNSUPPORTED",
                    "REGISTER_LOSS_UNDECLARED", "LEDGER_ROW_ABSENT", "ROW_DISAGREES_WITH_REGISTER",
                    "DIRECTION_UNSUPPORTED", "LEDGER_SEAM_UNBOUND"}
        missing = sorted(set(REFUSAL_TOKENS) - covered)
        self.assertEqual(missing, [], f"tokens listed but never provoked: {missing}")


class NoTimingClaimTests(unittest.TestCase):
    def test_the_module_never_emits_a_number_as_a_schedule_claim(self):
        report = edition6_schedule_for_tuple(*TSN_TUPLE, TWO_ENTRIES, base_time_ns=BASE_NS,
                                            cycle_time_ns=CYCLE_NS)
        # Every integer in the report is an input the caller declared or a field width, never a bound.
        for key in ("base_time_ns", "cycle_time_ns", "total_ns", "tiling_delta_ns", "entry_count",
                    "stream_octets", "classes"):
            self.assertIn(key, report)
        self.assertEqual(report["total_ns"], report["cycle_time_ns"])
        self.assertIsNone(report["sample"])
        self.assertTrue(isinstance(report["entries"], tuple))
        self.assertTrue(all(isinstance(entry, GateEntry) for entry in report["entries"]))


if __name__ == "__main__":
    unittest.main()
