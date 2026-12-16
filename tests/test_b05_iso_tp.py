# SPDX-License-Identifier: Apache-2.0
"""Track B05 native ISO-TP (ISO 15765-2) profile regressions (ZARC-CON-019).

The admitted ISO-TP candidate in src/runtime/core/src/isotp.c is exercised
directly through ctypes and cross-checked against an independent Python
framing model written from the protocol description in this file. The native
module is transport agnostic: no CAN driver, socket or bus timing exists here,
so physical ISO-TP over a real CAN/CAN FD interface stays deferred to the
physical evidence governed separately.
"""
import ctypes as c
import unittest

from tests.b05_native_harness import (
    ISOTP_FAIL_BUSY, ISOTP_FAIL_FLOW_CONTROL, ISOTP_FAIL_LENGTH,
    ISOTP_FAIL_OVERFLOW, ISOTP_FAIL_SEQUENCE, ISOTP_FAIL_TIMEOUT,
    ISOTP_FAIL_UNEXPECTED, ISOTP_NO_FAILURE, ZARC_CONFLICT, ZARC_DENIED,
    ZARC_EXPIRED, ZARC_INVALID, ZARC_OK, ZARC_UNAVAILABLE,
    IsoTpConfig, IsoTpReceiver, IsoTpSender, bind_isotp,
    load_protocol_module)  # noqa: F401  (ISOTP_FAIL_FLOW_CONTROL unused after
                           # overflow assertion; kept for failure-code coverage)

PAYLOAD_MAX = 4095


# Independent Python model of the admitted framing profile. The module emits
# classic 12-bit lengths, zero-pads frames and numbers consecutive frames
# modulo 16. Single frames use a legal data length and CAN FD escape when
# the payload exceeds the classic seven-byte limit.
def model_single(payload, frame_size):
    start = 1 if len(payload) <= 7 else 2
    width = next(n for n in (8, 12, 16, 20, 24, 32, 48, 64)
                 if n >= start + len(payload) and n <= frame_size)
    frame = bytearray(width)
    frame[start - 1] = len(payload)
    frame[start:start + len(payload)] = payload
    return bytes(frame)


def model_segmented(payload, frame_size):
    frames = []
    first = bytearray(frame_size)
    first[0] = 0x10 | ((len(payload) >> 8) & 0x0F)
    first[1] = len(payload) & 0xFF
    chunk = min(frame_size - 2, len(payload))
    first[2:2 + chunk] = payload[:chunk]
    frames.append(bytes(first))
    offset, sequence = chunk, 1
    while offset < len(payload):
        frame = bytearray(frame_size)
        frame[0] = 0x20 | (sequence & 0x0F)
        part = min(frame_size - 1, len(payload) - offset)
        frame[1:1 + part] = payload[offset:offset + part]
        frames.append(bytes(frame))
        sequence = (sequence + 1) & 0x0F
        offset += part
    return frames


def model_frames(payload, frame_size):
    if len(payload) <= 7 or (frame_size > 8 and len(payload) <= frame_size - 2):
        return [model_single(payload, frame_size)]
    return model_segmented(payload, frame_size)


def model_flow_control(status, block_size, stmin, frame_size):
    frame = bytearray(frame_size)
    frame[0] = 0x30 | (status & 0x0F)
    if status == 0:  # Continue To Send carries the announced bounds.
        frame[1] = block_size
        frame[2] = stmin
    return bytes(frame)


class IsoTpNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = load_protocol_module("isotp.c")
        buffer, frame_array = bind_isotp(cls.api)
        # staticmethod: plain functions stored on the class would bind as methods.
        cls.buffer = staticmethod(buffer)
        cls.frame_array = staticmethod(frame_array)

    def config(self, frame_size=8, block_size=0, stmin=0, max_wait=0,
               n_bs=50, n_cr=50):
        cfg = IsoTpConfig(frame_size=frame_size, block_size=block_size,
                          stmin_ms=stmin, max_wait=max_wait,
                          n_bs_ms=n_bs, n_cr_ms=n_cr)
        return cfg

    def validate(self, cfg):
        return self.api.zarc_isotp_config_validate(c.byref(cfg))

    def test_config_bounds(self):
        self.assertEqual(self.validate(self.config(8)), ZARC_OK)
        self.assertEqual(self.validate(self.config(64)), ZARC_OK)
        self.assertEqual(self.validate(self.config(7)), ZARC_INVALID)
        self.assertEqual(self.validate(self.config(65)), ZARC_INVALID)
        self.assertEqual(self.validate(self.config(9)), ZARC_INVALID)
        bad = self.config(8); bad.stmin_ms = 128
        self.assertEqual(self.validate(bad), ZARC_INVALID)
        bad = self.config(8); bad.n_bs_ms = 0
        self.assertEqual(self.validate(bad), ZARC_INVALID)

    def test_single_frame_golden_vector(self):
        payload = bytes([0x02, 0x49, 0x00])
        cfg = self.config()
        sender = IsoTpSender()
        frame = self.frame_array(8)
        length = c.c_size_t()
        result = self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg),
            self.buffer(payload), len(payload), 0, frame, 8, c.byref(length))
        self.assertEqual(result, ZARC_OK)
        self.assertEqual(length.value, 8)
        self.assertEqual(bytes(frame), model_single(payload, 8))
        self.assertTrue(self.api.zarc_isotp_sender_complete(c.byref(sender)))
        self.assertEqual(self.api.zarc_isotp_sender_failure(c.byref(sender)),
                         ISOTP_NO_FAILURE)

    def test_segmented_golden_vectors_classic_and_fd(self):
        for frame_size in (8, 64):
            for size in (1, 7, 8, 10, 11, 14, 15, 30, 31, 46, 47, 62, 63, 64, 65, 255, 256, 1000, PAYLOAD_MAX):
                payload = bytes((i * 7 + size) & 0xFF for i in range(size))
                cfg = self.config(frame_size)
                sender = IsoTpSender()
                data = self.buffer(payload)
                frame = self.frame_array(frame_size)
                length = c.c_size_t()
                self.assertEqual(
                    self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg),
                        data, size, 0, frame, frame_size, c.byref(length)),
                    ZARC_OK)
                emitted = [bytes(frame[:length.value])]
                now = 1
                while not self.api.zarc_isotp_sender_complete(c.byref(sender)):
                    if sender.waiting_flow_control:
                        fc = self.buffer(model_flow_control(0, 0, 0, frame_size))
                        self.assertEqual(self.api.zarc_isotp_send_flow_control(
                            c.byref(sender), fc, frame_size, now), ZARC_OK)
                    self.assertEqual(self.api.zarc_isotp_send_next(
                        c.byref(sender), now, frame, frame_size,
                        c.byref(length)), ZARC_OK)
                    emitted.append(bytes(frame[:length.value]))
                    now += 1
                self.assertEqual(emitted, model_frames(payload, frame_size),
                                 "framing mismatch at frame_size %d size %d"
                                 % (frame_size, size))

    def test_payload_above_maximum_refused(self):
        cfg = self.config(64)
        sender = IsoTpSender()
        payload = self.buffer(b"x" * (PAYLOAD_MAX + 1))
        frame = self.frame_array(64)
        length = c.c_size_t()
        self.assertEqual(self.api.zarc_isotp_send_begin(c.byref(sender),
            c.byref(cfg), payload, PAYLOAD_MAX + 1, 0, frame, 64,
            c.byref(length)), ZARC_INVALID)

    def test_receiver_reassembles_model_frames(self):
        for frame_size in (8, 64):
            for size in (1, 7, 8, 100, 300, 4095):
                payload = bytes((i * 13 + frame_size) & 0xFF for i in range(size))
                cfg = self.config(frame_size)
                receiver = IsoTpReceiver()
                storage = self.frame_array(size)
                self.assertEqual(self.api.zarc_isotp_receiver_open(
                    c.byref(receiver), c.byref(cfg), storage, size), ZARC_OK)
                fc = self.frame_array(frame_size)
                fc_length = c.c_size_t()
                for index, frame in enumerate(model_frames(payload, frame_size)):
                    result = self.api.zarc_isotp_receive(c.byref(receiver),
                        self.buffer(frame), len(frame), index, fc, frame_size,
                        c.byref(fc_length))
                    self.assertEqual(result, ZARC_OK)
                    complete = self.api.zarc_isotp_receiver_complete(
                        c.byref(receiver))
                    if index == 0 and frame[0] >> 4 == 1:
                        self.assertFalse(complete)
                        self.assertEqual(fc_length.value, frame_size)
                        self.assertEqual(fc[0], 0x30)
                    else:
                        self.assertEqual(fc_length.value, 0)
                self.assertTrue(self.api.zarc_isotp_receiver_complete(
                    c.byref(receiver)))
                self.assertEqual(self.api.zarc_isotp_receiver_length(
                    c.byref(receiver)), size)
                self.assertEqual(bytes(storage[:size]), payload)

    def test_receiver_block_size_bounds(self):
        cfg = self.config(8, block_size=2, stmin=0)
        receiver = IsoTpReceiver()
        payload = bytes(range(27))
        storage = self.frame_array(27)
        self.assertEqual(self.api.zarc_isotp_receiver_open(
            c.byref(receiver), c.byref(cfg), storage, 27), ZARC_OK)
        fc = self.frame_array(8)
        fc_length = c.c_size_t()
        frames = model_segmented(payload, 8)
        flow_controls = 0
        for index, frame in enumerate(frames):
            self.api.zarc_isotp_receive(c.byref(receiver), self.buffer(frame),
                8, index, fc, 8, c.byref(fc_length))
            if fc_length.value:
                flow_controls += 1
                self.assertEqual(fc[0], 0x30)
                self.assertEqual(fc[1], 2)
                self.assertEqual(fc[2], 0)
        # First frame plus one per completed block of two consecutive frames.
        self.assertEqual(flow_controls, 2)
        self.assertEqual(bytes(storage), payload)

    def test_receiver_sequence_gap_refused(self):
        cfg = self.config(8)
        receiver = IsoTpReceiver()
        storage = self.frame_array(100)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 100)
        fc = self.frame_array(8)
        fc_length = c.c_size_t()
        frames = model_segmented(bytes(range(100)), 8)
        self.api.zarc_isotp_receive(c.byref(receiver), self.buffer(frames[0]),
            8, 0, fc, 8, c.byref(fc_length))
        bad = bytearray(frames[1]); bad[0] = 0x25  # skipped sequence number
        result = self.api.zarc_isotp_receive(c.byref(receiver),
            self.buffer(bytes(bad)), 8, 1, fc, 8, c.byref(fc_length))
        self.assertEqual(result, ZARC_DENIED)
        self.assertEqual(self.api.zarc_isotp_receiver_failure(
            c.byref(receiver)), ISOTP_FAIL_SEQUENCE)
        # A failed receiver latches: further frames are refused.
        self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver),
            self.buffer(frames[2]), 8, 2, fc, 8, c.byref(fc_length)),
            ZARC_DENIED)

    def test_receiver_new_first_frame_restarts(self):
        cfg = self.config(8)
        receiver = IsoTpReceiver()
        storage = self.frame_array(100)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 100)
        fc = self.frame_array(8)
        fc_length = c.c_size_t()
        first = model_segmented(bytes(range(100)), 8)[0]
        self.api.zarc_isotp_receive(c.byref(receiver), self.buffer(first),
            8, 0, fc, 8, c.byref(fc_length))
        replacement = model_segmented(bytes(range(40)), 8)[0]
        self.api.zarc_isotp_receive(c.byref(receiver), self.buffer(replacement),
            8, 1, fc, 8, c.byref(fc_length))
        self.assertEqual(receiver.restarts, 1)
        self.assertEqual(receiver.expected, 40)

    def test_receiver_timeout_latches(self):
        cfg = self.config(8, n_cr=10)
        receiver = IsoTpReceiver()
        storage = self.frame_array(100)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 100)
        fc = self.frame_array(8)
        fc_length = c.c_size_t()
        first = model_segmented(bytes(range(100)), 8)[0]
        self.api.zarc_isotp_receive(c.byref(receiver), self.buffer(first),
            8, 0, fc, 8, c.byref(fc_length))
        self.assertEqual(self.api.zarc_isotp_receiver_poll(
            c.byref(receiver), 9), ZARC_OK)
        self.assertEqual(self.api.zarc_isotp_receiver_poll(
            c.byref(receiver), 10), ZARC_EXPIRED)
        self.assertEqual(self.api.zarc_isotp_receiver_failure(
            c.byref(receiver)), ISOTP_FAIL_TIMEOUT)

    def test_receiver_overflow_reports_flow_control(self):
        cfg = self.config(64)
        receiver = IsoTpReceiver()
        storage = self.frame_array(64)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 64)
        first = bytearray(64)
        first[0] = 0x10 | (200 >> 8)
        first[1] = 200 & 0xFF
        fc = self.frame_array(64)
        fc_length = c.c_size_t()
        result = self.api.zarc_isotp_receive(c.byref(receiver),
            self.buffer(bytes(first)), 64, 0, fc, 64, c.byref(fc_length))
        self.assertEqual(result, ZARC_DENIED)
        self.assertEqual(fc_length.value, 64)
        self.assertEqual(fc[0], 0x32)  # FlowStatus = Overflow
        self.assertEqual(self.api.zarc_isotp_receiver_failure(
            c.byref(receiver)), ISOTP_FAIL_OVERFLOW)

    def test_receiver_refuses_first_frame_for_single_frame_payload(self):
        cfg = self.config(64)
        receiver = IsoTpReceiver()
        storage = self.frame_array(64)
        self.assertEqual(self.api.zarc_isotp_receiver_open(
            c.byref(receiver), c.byref(cfg), storage, 64), ZARC_OK)
        invalid = bytes([0x10, 8]) + bytes(62)
        fc = self.frame_array(64)
        length = c.c_size_t()
        self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver),
            self.buffer(invalid), 64, 0, fc, 64, c.byref(length)), ZARC_DENIED)
        self.assertEqual(length.value, 0)
        self.assertFalse(self.api.zarc_isotp_receiver_complete(c.byref(receiver)))

    def test_receiver_single_frame_escape_form(self):
        payload = bytes(range(10))
        escape = bytearray(64)
        escape[0] = 0x00
        escape[1] = len(payload)
        escape[2:2 + len(payload)] = payload
        cfg = self.config(64)
        receiver = IsoTpReceiver()
        storage = self.frame_array(10)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 10)
        fc = self.frame_array(64)
        fc_length = c.c_size_t()
        self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver),
            self.buffer(bytes(escape)), 64, 0, fc, 64, c.byref(fc_length)),
            ZARC_OK)
        self.assertEqual(bytes(storage), payload)
        # The escape form is illegal on classic-width frames.
        classic = self.config(8)
        receiver2 = IsoTpReceiver()
        storage2 = self.frame_array(10)
        self.api.zarc_isotp_receiver_open(c.byref(receiver2), c.byref(classic),
            storage2, 10)
        self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver2),
            self.buffer(bytes(escape)), 8, 0, fc, 8, c.byref(fc_length)),
            ZARC_DENIED)
        self.assertEqual(self.api.zarc_isotp_receiver_failure(
            c.byref(receiver2)), ISOTP_FAIL_LENGTH)

    def test_sender_flow_control_wait_bound(self):
        cfg = self.config(8, max_wait=1)
        sender = IsoTpSender()
        payload = self.buffer(bytes(range(30)))
        frame = self.frame_array(8)
        length = c.c_size_t()
        self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg), payload,
            30, 0, frame, 8, c.byref(length))
        wait = self.buffer(model_flow_control(1, 0, 0, 8))
        self.assertEqual(self.api.zarc_isotp_send_flow_control(
            c.byref(sender), wait, 8, 1), ZARC_OK)
        self.assertEqual(self.api.zarc_isotp_send_flow_control(
            c.byref(sender), wait, 8, 2), ZARC_UNAVAILABLE)
        self.assertEqual(self.api.zarc_isotp_sender_failure(c.byref(sender)),
            ISOTP_FAIL_BUSY)

    def test_sender_overflow_flow_control_denied(self):
        cfg = self.config(8)
        sender = IsoTpSender()
        payload = self.buffer(bytes(range(30)))
        frame = self.frame_array(8)
        length = c.c_size_t()
        self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg), payload,
            30, 0, frame, 8, c.byref(length))
        overflow = self.buffer(model_flow_control(2, 0, 0, 8))
        self.assertEqual(self.api.zarc_isotp_send_flow_control(
            c.byref(sender), overflow, 8, 1), ZARC_DENIED)
        self.assertEqual(self.api.zarc_isotp_sender_failure(c.byref(sender)),
            ISOTP_FAIL_OVERFLOW)

    def test_sender_stmin_bounds_next_frame(self):
        cfg = self.config(8)
        sender = IsoTpSender()
        payload = self.buffer(bytes(range(30)))
        frame = self.frame_array(8)
        length = c.c_size_t()
        self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg), payload,
            30, 0, frame, 8, c.byref(length))
        cts = self.buffer(model_flow_control(0, 0, 2, 8))
        self.assertEqual(self.api.zarc_isotp_send_flow_control(
            c.byref(sender), cts, 8, 10), ZARC_OK)
        # One millisecond early is refused without emitting anything.
        self.assertEqual(self.api.zarc_isotp_send_next(
            c.byref(sender), 11, frame, 8, c.byref(length)), ZARC_CONFLICT)
        self.assertEqual(length.value, 0)
        self.assertEqual(self.api.zarc_isotp_send_next(
            c.byref(sender), 12, frame, 8, c.byref(length)), ZARC_OK)
        self.assertEqual(frame[0], 0x21)
        self.assertEqual(bytes(frame[1:8]), bytes(payload[6:13]))

    def test_sender_wait_frame_timeout(self):
        cfg = self.config(8, n_bs=10)
        sender = IsoTpSender()
        payload = self.buffer(bytes(range(30)))
        frame = self.frame_array(8)
        length = c.c_size_t()
        self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg), payload,
            30, 0, frame, 8, c.byref(length))
        self.assertEqual(self.api.zarc_isotp_sender_poll(
            c.byref(sender), 9), ZARC_OK)
        self.assertEqual(self.api.zarc_isotp_sender_poll(
            c.byref(sender), 10), ZARC_EXPIRED)
        self.assertEqual(self.api.zarc_isotp_sender_failure(c.byref(sender)),
            ISOTP_FAIL_TIMEOUT)

    def test_sender_unexpected_frame_type_denied(self):
        cfg = self.config(8)
        sender = IsoTpSender()
        payload = self.buffer(bytes(range(30)))
        frame = self.frame_array(8)
        length = c.c_size_t()
        self.api.zarc_isotp_send_begin(c.byref(sender), c.byref(cfg), payload,
            30, 0, frame, 8, c.byref(length))
        wrong = self.buffer(model_single(b"\x01", 8))  # a single frame, not FC
        self.assertEqual(self.api.zarc_isotp_send_flow_control(
            c.byref(sender), wrong, 8, 1), ZARC_DENIED)
        self.assertEqual(self.api.zarc_isotp_sender_failure(c.byref(sender)),
            ISOTP_FAIL_UNEXPECTED)

    def test_sender_loopback_round_trip(self):
        # Native sender frames feed the native receiver: the admitted profile
        # interoperates with itself across the selected boundary sizes.
        for frame_size in (8, 64):
            for size in (5, 8, 64, 256, 4095):
                payload = bytes((i * 3 + size) & 0xFF for i in range(size))
                cfg = self.config(frame_size)
                sender = IsoTpSender()
                receiver = IsoTpReceiver()
                storage = self.frame_array(size)
                self.api.zarc_isotp_receiver_open(c.byref(receiver),
                    c.byref(cfg), storage, size)
                data = self.buffer(payload)
                frame = self.frame_array(frame_size)
                length = c.c_size_t()
                fc = self.frame_array(frame_size)
                fc_length = c.c_size_t()
                now = 0
                self.assertEqual(self.api.zarc_isotp_send_begin(
                    c.byref(sender), c.byref(cfg), data, size, now, frame,
                    frame_size, c.byref(length)), ZARC_OK)
                self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver), frame,
                    length.value, now, fc, frame_size, c.byref(fc_length)), ZARC_OK)
                now += 1
                if fc_length.value:
                    self.assertEqual(self.api.zarc_isotp_send_flow_control(
                        c.byref(sender), fc, frame_size, now), ZARC_OK)
                while not self.api.zarc_isotp_sender_complete(c.byref(sender)):
                    self.assertEqual(self.api.zarc_isotp_send_next(
                        c.byref(sender), now, frame, frame_size,
                        c.byref(length)), ZARC_OK)
                    self.assertEqual(self.api.zarc_isotp_receive(
                        c.byref(receiver), frame, length.value, now, fc,
                        frame_size, c.byref(fc_length)), ZARC_OK)
                    if fc_length.value:
                        self.assertEqual(self.api.zarc_isotp_send_flow_control(
                            c.byref(sender), fc, frame_size, now), ZARC_OK)
                    now += 1
                self.assertTrue(self.api.zarc_isotp_receiver_complete(
                    c.byref(receiver)))
                self.assertEqual(bytes(storage[:size]), payload)

    def test_unexpected_frame_kind_refused(self):
        cfg = self.config(8)
        receiver = IsoTpReceiver()
        storage = self.frame_array(8)
        self.api.zarc_isotp_receiver_open(c.byref(receiver), c.byref(cfg),
            storage, 8)
        fc = self.frame_array(8)
        fc_length = c.c_size_t()
        flow = self.buffer(model_flow_control(0, 0, 0, 8))
        self.assertEqual(self.api.zarc_isotp_receive(c.byref(receiver), flow,
            8, 0, fc, 8, c.byref(fc_length)), ZARC_DENIED)
        self.assertEqual(self.api.zarc_isotp_receiver_failure(
            c.byref(receiver)), ISOTP_FAIL_UNEXPECTED)


if __name__ == "__main__":
    unittest.main()