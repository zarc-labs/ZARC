# SPDX-License-Identifier: MIT
"""Model-consistency suite for the lab's behavioural protocol stand-ins.

MODEL_SCOPE: behavioural-approximation, not protocol-conformant. The name of this
file is historical and is kept because audit records cite it; it is NOT a protocol
conformance suite and passing it is not evidence of protocol behaviour.

The suite exercises the existing logical models only. No physical bus, native
controller, wire timing or interoperability claim is made or supported. The CAN
section asserts the stand-in's own labels, including its single-counter
error-passive/bus-off thresholds of >10 and >20, which diverge from CAN 2.0A
separate TEC/REC counters with error-passive above 128 and bus-off above 255.
There is no bit timing, arbitration, bus load, error frame or bus-off recovery in
what is exercised here; `test_can_timing_determinism` only confirms that a caller
supplied label is copied through, which is not a timing property. Each protocol
section validates:
  - Model construction and boundary checks
  - Declared model behaviour (message flow, state labels, encoding)
  - Error handling and fault confinement as the model approximates it
  - Label propagation determinism where the model provides it

Protocols covered:
  1. CAN / CAN FD  (peripherals/can.py + communication_session.py canfd link)
  2. CANopen        (communication_canopen.py)
  3. CAN XL          (communication_canxl.py)
  4. FlexRay         (communication_flexray.py)
  5. ISO-TP          (communication_isotp.py -- logical model only)
  6. J1939           (communication_j1939.py)
  7. ISOBUS          (isobus_gateway.py)
  8. TAPRIO / TSN    (tsn_gate.py)
  9. Ethernet/SOME/IP (service_someip.py + someip_discovery.py)
"""
import struct
import unittest
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# 1. CAN / CAN FD
# ---------------------------------------------------------------------------
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'models', 'peripherals'))
from can import CANMessage, CANController, CANBus


class CANProtocolValidation(unittest.TestCase):
    """Broadcast fan-out, threshold relabelling and label stamping - no timing."""

    def test_can_message_broadcast_to_all_peers(self):
        bus = CANBus(bus_id="test-can")
        c1 = CANController(controller_id="ECU-1")
        c2 = CANController(controller_id="ECU-2")
        c3 = CANController(controller_id="ECU-3")
        for c in (c1, c2, c3):
            bus.connect_controller(c)
        msg = CANMessage(message_id=0x100, data=b'\x01\x02\x03\x04')
        c1.transmit(msg)
        bus.process_transmissions(current_time=1.0)
        self.assertEqual(c2.rx_buffer[0].message_id, 0x100)
        self.assertEqual(c3.rx_buffer[0].message_id, 0x100)
        self.assertEqual(len(c1.rx_buffer), 0)

    def test_can_classic_8byte_limit(self):
        msg = CANMessage(message_id=0x200, data=b'\x00' * 8)
        self.assertEqual(len(msg.data), 8)

    def test_can_fd_64byte_payload(self):
        msg = CANMessage(message_id=0x300, data=b'\x00' * 64)
        self.assertEqual(len(msg.data), 64)

    def test_can_error_count_progression(self):
        ctrl = CANController(controller_id="ERR-1")
        self.assertEqual(ctrl.bus_state, "ACTIVE")
        for _ in range(11):
            ctrl.inject_error()
        self.assertEqual(ctrl.bus_state, "PASSIVE")
        for _ in range(10):
            ctrl.inject_error()
        self.assertEqual(ctrl.bus_state, "BUS_OFF")

    def test_can_bus_off_blocks_transmit(self):
        ctrl = CANController(controller_id="TX-BLOCK")
        ctrl.error_count = 21
        ctrl.bus_state = "BUS_OFF"
        msg = CANMessage(message_id=0x100, data=b'\x01')
        result = ctrl.transmit(msg)
        self.assertFalse(result)

    def test_can_error_recovery(self):
        ctrl = CANController(controller_id="RECOVER")
        for _ in range(25):
            ctrl.inject_error()
        self.assertEqual(ctrl.bus_state, "BUS_OFF")
        ctrl.clear_errors()
        self.assertEqual(ctrl.bus_state, "ACTIVE")
        self.assertEqual(ctrl.error_count, 0)

    def test_can_timing_determinism(self):
        bus = CANBus(bus_id="TIMING")
        c1 = CANController(controller_id="SRC")
        c2 = CANController(controller_id="DST")
        bus.connect_controller(c1)
        bus.connect_controller(c2)
        c1.transmit(CANMessage(message_id=0x50, data=b'\xAA'))
        bus.process_transmissions(current_time=100.0)
        self.assertEqual(c2.rx_buffer[0].timestamp, 100.0)

    def test_can_message_log_completeness(self):
        bus = CANBus(bus_id="LOG")
        c1 = CANController(controller_id="A")
        c2 = CANController(controller_id="B")
        bus.connect_controller(c1)
        bus.connect_controller(c2)
        for i in range(5):
            c1.transmit(CANMessage(message_id=0x100 + i, data=bytes([i])))
        bus.process_transmissions(current_time=1.0)
        self.assertEqual(len(bus.message_log), 5)

    def test_can_receive_returns_none_when_empty(self):
        ctrl = CANController(controller_id="EMPTY")
        self.assertIsNone(ctrl.receive())


# ---------------------------------------------------------------------------
# 2. CANopen
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))
from engineering.simulation.communication_canopen import (
    Monitor, decode, Observation, STATES
)


class CANopenProtocolValidation(unittest.TestCase):
    """Validate CANopen heartbeat monitoring and NMT state observation."""

    def test_canopen_heartbeat_decode(self):
        node, state = decode(0x701, bytes([5]))
        self.assertEqual(node, 1)
        self.assertEqual(state, "OPERATIONAL")

    def test_canopen_all_nmt_states(self):
        for code, name in STATES.items():
            node, state = decode(0x701 + 10, bytes([code]))
            self.assertEqual(node, 11)
            self.assertEqual(state, name)

    def test_canopen_reject_invalid_state(self):
        with self.assertRaises(ValueError):
            decode(0x701, bytes([99]))

    def test_canopen_reject_wrong_payload_length(self):
        with self.assertRaises(ValueError):
            decode(0x701, b'\x05\x00')

    def test_canopen_monitor_lifecycle(self):
        mon = Monitor({1: 100})
        obs = mon.status(1, 0)
        self.assertEqual(obs.state, "UNAVAILABLE")
        obs = mon.observe(0x701, bytes([0]), 1)  # BOOTUP
        self.assertEqual(obs.state, "BOOTUP")
        self.assertEqual(obs.generation, 1)
        obs = mon.observe(0x701, bytes([5]), 2)  # OPERATIONAL
        self.assertEqual(obs.state, "OPERATIONAL")

    def test_canopen_heartbeat_timeout(self):
        mon = Monitor({1: 100})
        mon.observe(0x701, bytes([5]), 1)
        obs = mon.status(1, 200)
        self.assertEqual(obs.state, "UNAVAILABLE")

    def test_canopen_generation_increment_on_bootup(self):
        mon = Monitor({1: 100})
        mon.observe(0x701, bytes([0]), 1)
        self.assertEqual(mon._generations[1], 1)
        mon.observe(0x701, bytes([0]), 2)
        self.assertEqual(mon._generations[1], 2)

    def test_canopen_reject_unadmitted_node(self):
        mon = Monitor({1: 100})
        with self.assertRaises(ValueError):
            mon.observe(0x702, bytes([5]), 1)

    def test_canopen_reject_stale_tick(self):
        mon = Monitor({1: 100})
        mon.observe(0x701, bytes([5]), 10)
        with self.assertRaises(ValueError):
            mon.observe(0x701, bytes([5]), 5)

    def test_canopen_multi_node_monitoring(self):
        mon = Monitor({1: 100, 2: 200, 3: 50})
        mon.observe(0x701, bytes([5]), 1)
        mon.observe(0x702, bytes([4]), 2)  # STOPPED
        mon.observe(0x703, bytes([127]), 3)  # PRE_OPERATIONAL
        self.assertEqual(mon.status(1, 3).state, "OPERATIONAL")
        self.assertEqual(mon.status(2, 3).state, "STOPPED")
        self.assertEqual(mon.status(3, 3).state, "PRE_OPERATIONAL")


# ---------------------------------------------------------------------------
# 3. CAN XL
# ---------------------------------------------------------------------------
from engineering.simulation.communication_canxl import (
    Frame, encode, decode as canxl_decode, MAX_DATA, HEADER as CANXL_HEADER
)


class CANXLProtocolValidation(unittest.TestCase):
    """Validate CAN XL frame encoding/decoding with extended data lengths."""

    def test_canxl_minimum_frame(self):
        frame = Frame(priority=1, sdt=0, acceptance=0, data=b'\x00')
        raw = encode(frame)
        decoded = canxl_decode(raw)
        self.assertEqual(decoded, frame)

    def test_canxl_maximum_frame(self):
        data = bytes(range(256)) * 8  # 2048 bytes
        frame = Frame(priority=0x7FF, sdt=255, acceptance=0xFFFFFFFF, data=data)
        raw = encode(frame)
        decoded = canxl_decode(raw)
        self.assertEqual(decoded.priority, 0x7FF)
        self.assertEqual(len(decoded.data), MAX_DATA)

    def test_canxl_extended_data_lengths(self):
        for size in (1, 8, 12, 32, 64, 128, 256, 512, 1024, 2048):
            frame = Frame(priority=0x100, sdt=0, acceptance=0, data=bytes(size))
            raw = encode(frame)
            decoded = canxl_decode(raw)
            self.assertEqual(len(decoded.data), size)

    def test_canxl_backward_compatibility_classic_size(self):
        frame = Frame(priority=0x100, sdt=0, acceptance=0, data=b'\x01\x02\x03\x04\x05\x06\x07\x08')
        raw = encode(frame)
        decoded = canxl_decode(raw)
        self.assertEqual(len(decoded.data), 8)

    def test_canxl_reject_oversized(self):
        frame = Frame(priority=0, sdt=0, acceptance=0, data=bytes(MAX_DATA + 1))
        with self.assertRaises(ValueError):
            encode(frame)

    def test_canxl_reject_empty(self):
        frame = Frame(priority=0, sdt=0, acceptance=0, data=b'')
        with self.assertRaises(ValueError):
            encode(frame)

    def test_canxl_reject_priority_overflow(self):
        frame = Frame(priority=0x800, sdt=0, acceptance=0, data=b'\x01')
        with self.assertRaises(ValueError):
            encode(frame)

    def test_canxl_reject_corrupt_record(self):
        frame = Frame(priority=1, sdt=0, acceptance=0, data=b'\x01\x02')
        raw = encode(frame)
        with self.assertRaises(ValueError):
            canxl_decode(raw + b'\x00')

    def test_canxl_header_structure(self):
        # Header contains priority, flags, sdt, length, acceptance fields
        self.assertGreater(CANXL_HEADER.size, 8)
        self.assertIn('IBBHI', CANXL_HEADER.format)


# ---------------------------------------------------------------------------
# 4. FlexRay
# ---------------------------------------------------------------------------
from engineering.simulation.communication_flexray import Slot, StaticSchedule, REPETITIONS


class FlexRayProtocolValidation(unittest.TestCase):
    """Validate FlexRay static schedule, time-triggered slots, fault confinement."""

    def test_flexray_slot_creation(self):
        slot = Slot(frame_id=1, channel="A", base_cycle=0, repetition=1, size=8)
        self.assertEqual(slot.frame_id, 1)
        self.assertEqual(slot.channel, "A")

    def test_flexray_all_repetitions(self):
        for rep in REPETITIONS:
            slot = Slot(frame_id=1, channel="A", base_cycle=0, repetition=rep, size=4)
            self.assertEqual(slot.repetition, rep)

    def test_flexray_static_schedule_observe(self):
        sched = StaticSchedule((Slot(1, "A", 0, 1, 8),))
        payload = b'\x01\x02\x03\x04\x05\x06\x07\x08'
        result = sched.observe("A", 1, 0, payload, valid=True)
        self.assertEqual(result, payload)

    def test_flexray_fault_confinement_invalid_link(self):
        sched = StaticSchedule((Slot(1, "A", 0, 1, 8),))
        result = sched.observe("A", 1, 0, b'\x00' * 8, valid=False)
        self.assertIsNone(result)

    def test_flexray_reject_unallocated_slot(self):
        sched = StaticSchedule((Slot(1, "A", 0, 1, 8),))
        with self.assertRaises(ValueError):
            sched.observe("A", 2, 0, b'\x00' * 8, valid=True)

    def test_flexray_reject_wrong_payload_size(self):
        sched = StaticSchedule((Slot(1, "A", 0, 1, 8),))
        with self.assertRaises(ValueError):
            sched.observe("A", 1, 0, b'\x00' * 4, valid=True)

    def test_flexray_reject_invalid_channel(self):
        with self.assertRaises(ValueError):
            Slot(frame_id=1, channel="C", base_cycle=0, repetition=1, size=8)

    def test_flexray_reject_odd_payload_size(self):
        with self.assertRaises(ValueError):
            Slot(frame_id=1, channel="A", base_cycle=0, repetition=1, size=3)

    def test_flexray_reject_overlapping_slots(self):
        with self.assertRaises(ValueError):
            StaticSchedule((
                Slot(1, "A", 0, 2, 8),
                Slot(1, "A", 0, 4, 8),
            ))

    def test_flexray_cycle_multiplexing(self):
        sched = StaticSchedule((Slot(1, "A", 0, 4, 8),))
        payload = b'\x00' * 8
        for cycle in (0, 4, 8, 12, 60):
            result = sched.observe("A", 1, cycle, payload, valid=True)
            self.assertEqual(result, payload)
        with self.assertRaises(ValueError):
            sched.observe("A", 1, 1, payload, valid=True)

    def test_flexray_dual_channel(self):
        sched = StaticSchedule((
            Slot(1, "A", 0, 1, 8),
            Slot(1, "B", 0, 1, 8),
        ))
        payload = b'\x00' * 8
        self.assertEqual(sched.observe("A", 1, 0, payload, valid=True), payload)
        self.assertEqual(sched.observe("B", 1, 0, payload, valid=True), payload)

    def test_flexray_frame_id_range(self):
        with self.assertRaises(ValueError):
            Slot(frame_id=0, channel="A", base_cycle=0, repetition=1, size=8)
        with self.assertRaises(ValueError):
            Slot(frame_id=2048, channel="A", base_cycle=0, repetition=1, size=8)


# ---------------------------------------------------------------------------
# 5. ISO-TP (logical model validation -- kernel API not available on Windows)
# ---------------------------------------------------------------------------
from engineering.simulation.communication_isotp import MAX_PAYLOAD as ISOTP_MAX


class ISOTPProtocolValidation(unittest.TestCase):
    """Validate ISO-TP model boundaries and flow control parameters."""

    def test_isotp_max_payload(self):
        self.assertEqual(ISOTP_MAX, 256)

    def test_isotp_flow_control_parameters(self):
        from engineering.simulation.communication_isotp import FLOW_CONTROL
        bs, stmin, wf = struct.unpack('BBB', FLOW_CONTROL)
        self.assertEqual(bs, 4)
        self.assertEqual(stmin, 1)
        self.assertEqual(wf, 0)

    def test_isotp_segmentation_sizes(self):
        from engineering.simulation.communication_isotp import payload
        for size in (1, 4, 8, 64, 256):
            data = bytes(i % 256 for i in range(size))
            result = payload(data)
            self.assertEqual(len(result), size)

    def test_isotp_reject_oversized(self):
        from engineering.simulation.communication_isotp import payload
        with self.assertRaises(ValueError):
            payload(bytes(ISOTP_MAX + 1))

    def test_isotp_reject_empty(self):
        from engineering.simulation.communication_isotp import payload
        with self.assertRaises(ValueError):
            payload(b'')

    def test_isotp_reject_non_bytes(self):
        from engineering.simulation.communication_isotp import payload
        with self.assertRaises(ValueError):
            payload("not bytes")


# ---------------------------------------------------------------------------
# 6. J1939
# ---------------------------------------------------------------------------
from engineering.simulation.communication_j1939 import (
    decode as j1939_decode, match, Observation as J1939Observation
)


class J1939ProtocolValidation(unittest.TestCase):
    """Validate J1939 PGN handling, address interpretation, transport protocol."""

    def test_j1939_pdu2_decode(self):
        # PGN 0xFF00 (PDU2, PF=0xFF >= 240), source 0x80
        identifier = (6 << 26) | (0xFF00 << 8) | 0x80
        obs = j1939_decode(identifier, b'\x01\x02\x03\x04')
        self.assertEqual(obs.priority, 6)
        self.assertEqual(obs.pgn, 0xFF00)
        self.assertEqual(obs.source, 0x80)
        self.assertIsNone(obs.destination)

    def test_j1939_pdu1_decode(self):
        # PGN 0x0A00 (PDU1, PF=0x0A < 240), dest=0x81, source=0x80
        identifier = (3 << 26) | (0x0A81 << 8) | 0x80
        obs = j1939_decode(identifier, b'\xAA\xBB')
        self.assertEqual(obs.priority, 3)
        self.assertEqual(obs.pgn, 0x0A00)
        self.assertEqual(obs.destination, 0x81)
        self.assertEqual(obs.source, 0x80)

    def test_j1939_match_function(self):
        identifier = (6 << 26) | (0xFF00 << 8) | 0x80
        obs = j1939_decode(identifier, b'\x01')
        self.assertTrue(match(obs, pgn=0xFF00, source=0x80))
        self.assertFalse(match(obs, pgn=0xFF00, source=0x81))
        self.assertFalse(match(obs, pgn=0xFE00, source=0x80))

    def test_j1939_single_frame_only(self):
        with self.assertRaises(ValueError):
            j1939_decode(0x1FFFFFFF, b'')
        with self.assertRaises(ValueError):
            j1939_decode(0x1FFFFFFF, b'\x00' * 9)

    def test_j1939_reject_oversized_identifier(self):
        with self.assertRaises(ValueError):
            j1939_decode(0x20000000, b'\x01')

    def test_j1939_all_priorities(self):
        for prio in range(8):
            identifier = (prio << 26) | (0xEF00 << 8) | 0x00
            obs = j1939_decode(identifier, b'\x01')
            self.assertEqual(obs.priority, prio)

    def test_j1939_transport_protocol_pgn(self):
        # TP.DT PGN 0xEB00 (PF=0xEB=235 < 240, so PDU1 with destination)
        identifier = (6 << 26) | (0xEB00 << 8) | 0x80
        obs = j1939_decode(identifier, b'\x01' * 8)
        self.assertEqual(obs.pgn, 0xEB00)

    def test_j1939_match_rejects_non_observation(self):
        with self.assertRaises(ValueError):
            match("not an observation", pgn=0xEF00, source=0x80)


# ---------------------------------------------------------------------------
# 7. ISOBUS
# ---------------------------------------------------------------------------
from engineering.simulation.isobus_gateway import Gateway, Mapping, observe_record


class ISOBUSProtocolValidation(unittest.TestCase):
    """Validate ISOBUS gateway signal mapping and VT working set observation."""

    def test_isobus_gateway_mapping(self):
        gw = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 2, 'speed'),))
        result = gw.observe(version='v1', pgn=0xEF00, source=0x80, destination=0x81,
                            payload=b'\x34\x12', authorized=True)
        self.assertEqual(result['speed'], 0x1234)

    def test_isobus_multiple_signals(self):
        gw = Gateway('v1', (
            Mapping(0xEF00, 0x80, 0x81, 0, 2, 'speed'),
            Mapping(0xEF00, 0x80, 0x81, 2, 1, 'direction'),
        ))
        result = gw.observe(version='v1', pgn=0xEF00, source=0x80, destination=0x81,
                            payload=b'\x34\x12\x01', authorized=True)
        self.assertEqual(result['speed'], 0x1234)
        self.assertEqual(result['direction'], 1)

    def test_isobus_version_mismatch(self):
        gw = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 2, 'speed'),))
        with self.assertRaises(ValueError):
            gw.observe(version='v2', pgn=0xEF00, source=0x80, destination=0x81,
                       payload=b'\x00\x00', authorized=True)

    def test_isobus_unauthorized_rejected(self):
        gw = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 2, 'speed'),))
        with self.assertRaises(ValueError):
            gw.observe(version='v1', pgn=0xEF00, source=0x80, destination=0x81,
                       payload=b'\x00\x00', authorized=False)

    def test_isobus_unmapped_pgn_rejected(self):
        gw = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 2, 'speed'),))
        with self.assertRaises(ValueError):
            gw.observe(version='v1', pgn=0xFE00, source=0x80, destination=None,
                       payload=b'\x00\x00', authorized=True)

    def test_isobus_pdu2_no_destination(self):
        # PF >= 240 means PDU2 (no destination). 0xF000 has PF=0xF0=240.
        gw = Gateway('v1', (Mapping(0xF000, 0x80, None, 0, 2, 'value'),))
        result = gw.observe(version='v1', pgn=0xF000, source=0x80, destination=None,
                            payload=b'\x01\x00', authorized=True)
        self.assertEqual(result['value'], 1)

    def test_isobus_pdu1_requires_destination(self):
        with self.assertRaises(ValueError):
            Mapping(0x0A00, 0x80, None, 0, 2, 'value')

    def test_isobus_mapping_name_uniqueness(self):
        with self.assertRaises(ValueError):
            Gateway('v1', (
                Mapping(0xEF00, 0x80, 0x81, 0, 1, 'dup'),
                Mapping(0xEF00, 0x80, 0x81, 1, 1, 'dup'),
            ))

    def test_isobus_truncated_signal_rejected(self):
        gw = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 4, 'big'),))
        with self.assertRaises(ValueError):
            gw.observe(version='v1', pgn=0xEF00, source=0x80, destination=0x81,
                       payload=b'\x01\x02', authorized=True)


# ---------------------------------------------------------------------------
# 8. TAPRIO / TSN
# ---------------------------------------------------------------------------
from engineering.simulation.tsn_gate import Entry, GateSchedule


class TAPRIOProtocolValidation(unittest.TestCase):
    """Validate TSN time-aware shaper (TAPRIO) gate schedule and admission."""

    def test_tsn_gate_admit_synchronized(self):
        gate = GateSchedule(
            (Entry(1, 50_000_000), Entry(0, 50_000_000)),
            classes=2, base_ns=0, rate_bps=100_000_000
        )
        result = gate.admit(0, 10_000_000, 64, synchronized=True)
        self.assertEqual(result, "ADMITTED")

    def test_tsn_gate_reject_unsynchronized(self):
        gate = GateSchedule(
            (Entry(1, 50_000_000), Entry(0, 50_000_000)),
            classes=2, base_ns=0, rate_bps=100_000_000
        )
        result = gate.admit(0, 10_000_000, 64, synchronized=False)
        self.assertEqual(result, "SYNC_UNAVAILABLE")

    def test_tsn_gate_closed_for_wrong_tc(self):
        gate = GateSchedule(
            (Entry(1, 50_000_000), Entry(0, 50_000_000)),
            classes=2, base_ns=0, rate_bps=100_000_000
        )
        # TC=1 in first window where mask=1 (only TC0 open)
        result = gate.admit(1, 10_000_000, 64, synchronized=True)
        self.assertEqual(result, "GATE_CLOSED")

    def test_tsn_gate_insufficient_window(self):
        gate = GateSchedule(
            (Entry(1, 100), Entry(0, 50_000_000)),
            classes=2, base_ns=0, rate_bps=100_000_000
        )
        # 100ns window cannot fit 64 bytes at 100Mbps (5120ns needed)
        result = gate.admit(0, 10, 64, synchronized=True)
        self.assertEqual(result, "INSUFFICIENT_WINDOW")

    def test_tsn_gate_not_started(self):
        gate = GateSchedule(
            (Entry(1, 50_000_000), Entry(0, 50_000_000)),
            classes=2, base_ns=1_000_000_000, rate_bps=100_000_000
        )
        result = gate.admit(0, 0, 64, synchronized=True)
        self.assertEqual(result, "NOT_STARTED")

    def test_tsn_cycle_wraps(self):
        gate = GateSchedule(
            (Entry(1, 50_000_000), Entry(2, 50_000_000)),
            classes=3, base_ns=0, rate_bps=100_000_000
        )
        cycle_ns = 100_000_000
        # Second cycle, TC1 window (second entry, mask=2)
        result = gate.admit(1, cycle_ns + 60_000_000, 64, synchronized=True)
        self.assertEqual(result, "ADMITTED")

    def test_tsn_reject_invalid_class_count(self):
        with self.assertRaises(ValueError):
            GateSchedule((Entry(0, 1000),), classes=0, base_ns=0, rate_bps=100)

    def test_tsn_reject_excess_classes(self):
        with self.assertRaises(ValueError):
            GateSchedule((Entry(0, 1000),), classes=9, base_ns=0, rate_bps=100)

    def test_tsn_traffic_scheduling_priority(self):
        gate = GateSchedule(
            (Entry(4, 40_000_000), Entry(2, 30_000_000), Entry(1, 30_000_000)),
            classes=3, base_ns=0, rate_bps=1_000_000_000
        )
        # High-priority TC2 gets first window (mask=4, bit 2 set)
        self.assertEqual(gate.admit(2, 10_000_000, 64, synchronized=True), "ADMITTED")
        self.assertEqual(gate.admit(1, 10_000_000, 64, synchronized=True), "GATE_CLOSED")
        # Medium-priority TC1 in second window (mask=2, bit 1 set)
        self.assertEqual(gate.admit(1, 50_000_000, 64, synchronized=True), "ADMITTED")


# ---------------------------------------------------------------------------
# 9. Ethernet / SOME/IP
# ---------------------------------------------------------------------------
from engineering.simulation.service_someip import (
    packet, parse, sd_entry, sd_packet, parse_sd,
    SERVICE, INSTANCE, MAJOR, MINOR, METHOD, EVENT, GROUP, HEADER
)
from engineering.simulation.someip_discovery import Discovery


class EthernetSomeIPProtocolValidation(unittest.TestCase):
    """Validate SOME/IP serialization, service discovery, event notification."""

    def test_someip_packet_roundtrip(self):
        payload = b'\x01\x02\x03\x04'
        pkt = packet(SERVICE, METHOD, 1, 1, MAJOR, 0, payload)
        svc, member, client, session, major, kind, code, data = parse(pkt)
        self.assertEqual(svc, SERVICE)
        self.assertEqual(member, METHOD)
        self.assertEqual(data, payload)

    def test_someip_return_code(self):
        pkt = packet(SERVICE, METHOD, 1, 1, MAJOR, 0x80, b'\xAA\xBB\xCC\xDD')
        _, _, _, _, _, kind, code, data = parse(pkt)
        self.assertEqual(kind, 0x80)
        self.assertEqual(data, b'\xAA\xBB\xCC\xDD')

    def test_someip_error_response(self):
        pkt = packet(SERVICE, METHOD, 1, 1, MAJOR, 0x81, code=7)
        _, _, _, _, _, kind, code, _ = parse(pkt)
        self.assertEqual(kind, 0x81)
        self.assertEqual(code, 7)

    def test_someip_reject_oversized(self):
        with self.assertRaises(ValueError):
            packet(SERVICE, METHOD, 1, 1, MAJOR, 0, b'\x00' * 300)

    def test_someip_reject_zero_session(self):
        pkt = packet(SERVICE, METHOD, 1, 0, MAJOR, 0)
        with self.assertRaises(ValueError):
            parse(pkt)

    def test_someip_sd_offer_service(self):
        entry = sd_entry(1, 1, MINOR, endpoint=True)
        sd_pkt = sd_packet(1, entry, port=30490)
        session, typ, ttl, last, port = parse_sd(sd_pkt)
        self.assertEqual(typ, 1)
        self.assertEqual(ttl, 1)
        self.assertEqual(last, MINOR)
        self.assertEqual(port, 30490)

    def test_someip_sd_stop_offer(self):
        entry = sd_entry(1, 0, MINOR, endpoint=True)
        sd_pkt = sd_packet(1, entry, port=30490)
        session, typ, ttl, last, port = parse_sd(sd_pkt)
        self.assertEqual(ttl, 0)

    def test_someip_sd_subscribe(self):
        entry = sd_entry(6, 1, GROUP)
        sd_pkt = sd_packet(1, entry)  # No endpoint option for subscribe
        session, typ, ttl, last, port = parse_sd(sd_pkt)
        self.assertEqual(typ, 6)
        self.assertEqual(last, GROUP)
        self.assertIsNone(port)

    def test_someip_discovery_lifecycle(self):
        disc = Discovery()
        avail = disc.status(0)
        self.assertFalse(avail.available)
        self.assertIsNone(avail.port)
        # Offer
        entry = sd_entry(1, 1, MINOR, endpoint=True)
        sd_pkt = sd_packet(1, entry, port=30490)
        avail = disc.offer(sd_pkt, 100)
        self.assertTrue(avail.available)
        self.assertEqual(avail.port, 30490)
        self.assertEqual(avail.generation, 1)
        # Expire
        avail = disc.status(2000)
        self.assertFalse(avail.available)

    def test_someip_discovery_disconnect(self):
        disc = Discovery()
        entry = sd_entry(1, 1, MINOR, endpoint=True)
        sd_pkt = sd_packet(1, entry, port=30490)
        disc.offer(sd_pkt, 100)
        avail = disc.disconnect(200)
        self.assertFalse(avail.available)

    def test_someip_discovery_stop_offer_clears(self):
        disc = Discovery()
        entry = sd_entry(1, 1, MINOR, endpoint=True)
        sd_pkt = sd_packet(1, entry, port=30490)
        disc.offer(sd_pkt, 100)
        stop = sd_packet(2, sd_entry(1, 0, MINOR, endpoint=True), port=30490)
        avail = disc.offer(stop, 200)
        self.assertFalse(avail.available)

    def test_someip_discovery_generation_tracking(self):
        disc = Discovery()
        entry1 = sd_entry(1, 1, MINOR, endpoint=True)
        disc.offer(sd_packet(1, entry1, port=30490), 100)
        self.assertEqual(disc.status(100).generation, 1)
        disc.disconnect(200)
        entry2 = sd_entry(1, 1, MINOR, endpoint=True)
        disc.offer(sd_packet(2, entry2, port=30491), 300)
        self.assertEqual(disc.status(300).generation, 2)

    def test_someip_event_notification(self):
        evt_payload = b'\xDE\xAD'
        evt_pkt = packet(SERVICE, EVENT, 0, 1, MAJOR, 2, evt_payload)
        svc, member, _, _, _, kind, _, data = parse(evt_pkt)
        self.assertEqual(member, EVENT)
        self.assertEqual(kind, 2)
        self.assertEqual(data, evt_payload)


# ---------------------------------------------------------------------------
# Integration: VehicleNetworks multi-protocol orchestration
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'models', 'vehicle-plant'))
from p01_vehicle_networks import VehicleNetworks, CAN_FRONT, CAN_REAR, ETH, LIN, FLEX


class MultiProtocolIntegrationValidation(unittest.TestCase):
    """Validate multi-protocol orchestration through VehicleNetworks."""

    def _observation(self, tick, *, powered=True):
        return {
            "scope": "MODEL_ONLY", "logical_ms": tick * 100,
            "plant": {"speed_mm_s": 1200, "soc_permille": 900},
            "auxiliary_plant": {
                "supply_available": powered,
                "switches": {f"switch_{i}": i == 1 for i in range(1, 9)},
                "voltage_mv": {"front": 12000, "rear": 11900}
            }
        }

    def test_all_protocols_active(self):
        net = VehicleNetworks()
        result = net.advance(self._observation(1), synchronized=True)
        # CAN FD deliveries
        can_links = {r["link"] for r in result["deliveries"]}
        self.assertIn(CAN_FRONT, can_links)
        self.assertIn(CAN_REAR, can_links)
        # Ethernet
        self.assertIn(ETH, can_links)
        # FlexRay
        self.assertEqual(result["flexray"]["status"], "VALID_LOGICAL_ONLY")
        # LIN
        self.assertEqual(result["lin"]["status"], "received")
        # TSN gate
        self.assertIn(result["tsn_gate"], ("ADMITTED", "SYNC_UNAVAILABLE"))

    def test_individual_protocol_failure_isolation(self):
        net = VehicleNetworks()
        result = net.advance(self._observation(1), availability={
            CAN_FRONT: False, FLEX: False, LIN: False
        })
        # CAN_REAR and ETH still work
        can_links = {r["link"] for r in result["deliveries"]}
        self.assertIn(CAN_REAR, can_links)
        # Failed protocols show correct degraded state
        self.assertNotIn(CAN_FRONT, can_links)
        self.assertIsNone(result["flexray"]["payload"])
        self.assertEqual(result["lin"]["status"], "no_response")

    def test_power_loss_shuts_all_protocols(self):
        net = VehicleNetworks()
        result = net.advance(self._observation(1, powered=False))
        self.assertEqual(result["deliveries"], [])
        self.assertEqual(result["lin"]["status"], "no_response")
        self.assertIsNone(result["flexray"]["payload"])

    def test_logical_time_advances_deterministically(self):
        net = VehicleNetworks()
        r1 = net.advance(self._observation(1))
        r2 = net.advance(self._observation(2))
        r3 = net.advance(self._observation(3))
        self.assertEqual(r1["logical_ms"], 100)
        self.assertEqual(r2["logical_ms"], 200)
        self.assertEqual(r3["logical_ms"], 300)


if __name__ == "__main__":
    unittest.main()
