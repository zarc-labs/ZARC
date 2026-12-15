# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.lin import (
    ChecksumMode, FrameProfile, ScheduleSlot, SlotResponse, SlotStatus,
    decode_frame, encode_frame, execute_schedule, protected_identifier,
)


class LinReferenceTests(unittest.TestCase):
    def test_known_identifiers_and_parity(self):
        for frame_id, expected in ((0, 0x80), (1, 0xC1), (0x12, 0x92),
                                   (0x3C, 0x3C), (0x3D, 0x7D)):
            self.assertEqual(protected_identifier(frame_id), expected)
        for frame_id in (-1, 62, 63, 64, True):
            with self.assertRaises(ValueError):
                protected_identifier(frame_id)

    def test_known_checksum_vectors(self):
        classic = FrameProfile(0, 2, ChecksumMode.CLASSIC)
        enhanced = FrameProfile(0, 2, ChecksumMode.ENHANCED)
        self.assertEqual(encode_frame(classic, b"\xff\x01"), b"\x80\xff\x01\xfe")
        self.assertEqual(encode_frame(enhanced, b"\xff\x01"), b"\x80\xff\x01\x7e")
        self.assertEqual(decode_frame(enhanced, b"\x80\xff\x01\x7e"), b"\xff\x01")

    def test_reject_bad_frames_and_diagnostic_profiles(self):
        profile = FrameProfile(1, 1, ChecksumMode.ENHANCED)
        frame = encode_frame(profile, b"\x05")
        for invalid in (frame[:-1], bytes([frame[0] ^ 0x40]) + frame[1:],
                        frame[:-1] + bytes([frame[-1] ^ 1]),
                        encode_frame(FrameProfile(2, 1, ChecksumMode.ENHANCED), b"\x05")):
            with self.assertRaises(ValueError):
                decode_frame(profile, invalid)
        for args in ((60, 8, ChecksumMode.ENHANCED), (61, 7, ChecksumMode.CLASSIC),
                     (1, 0, ChecksumMode.CLASSIC), (1, 9, ChecksumMode.CLASSIC)):
            with self.assertRaises(ValueError):
                FrameProfile(*args)
        with self.assertRaises(ValueError):
            encode_frame(profile, b"")
        diagnostic = FrameProfile(60, 8, ChecksumMode.CLASSIC)
        self.assertEqual(decode_frame(diagnostic, encode_frame(diagnostic, bytes(8))), bytes(8))

    def test_deterministic_schedule_and_recovery(self):
        profile = FrameProfile(1, 1, ChecksumMode.CLASSIC)
        frame = encode_frame(profile, b"\x05")
        slots = [ScheduleSlot(profile, 10)] * 5
        responses = [SlotResponse(0, frame), None, SlotResponse(1, b"\x00"),
                     SlotResponse(10, frame), SlotResponse(9, frame)]
        results = execute_schedule(slots, responses, 100)
        self.assertEqual([entry.start_ns for entry in results], [100, 110, 120, 130, 140])
        self.assertEqual([entry.status for entry in results], [
            SlotStatus.RECEIVED, SlotStatus.NO_RESPONSE, SlotStatus.INVALID_RESPONSE,
            SlotStatus.LATE_RESPONSE, SlotStatus.RECEIVED,
        ])
        self.assertEqual([entry.payload for entry in results], [b"\x05", None, None, None, b"\x05"])
        self.assertEqual(results, execute_schedule(slots, responses, 100))

    def test_invalid_schedule_rejected(self):
        profile = FrameProfile(1, 1, ChecksumMode.CLASSIC)
        with self.assertRaises(ValueError):
            ScheduleSlot(profile, 0)
        with self.assertRaises(ValueError):
            execute_schedule([], [])
        with self.assertRaises(ValueError):
            execute_schedule([ScheduleSlot(profile, 1)], [])
        with self.assertRaises(ValueError):
            execute_schedule([ScheduleSlot(profile, 1)], [None], 2**63 - 1)

if __name__ == "__main__":
    unittest.main()
