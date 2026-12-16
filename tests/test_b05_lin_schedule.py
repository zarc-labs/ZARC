# SPDX-License-Identifier: Apache-2.0
"""Track B05 native LIN schedule regressions (ZARC-ADOPT-012).

The admitted LIN controller/responder binding contract in
src/runtime/core/src/lin_schedule.c is exercised through ctypes: admitted
role and baud band, commander-owned schedule tables, frame-for-frame
responder adoption, schedule conformance, frame timeout supervision and
sleep/wake. No bus timing or physical layer is modelled; physical LIN peer
evidence stays deferred to the admitted physical fixtures.
"""
import ctypes as c
import unittest

from tests.b05_native_harness import (
    LIN_COMMANDER, LIN_OPERATIONAL, LIN_RESPONDER, LIN_SLEEP, ZARC_CONFLICT,
    ZARC_DENIED, ZARC_EXPIRED, ZARC_FULL, ZARC_INCOMPATIBLE, ZARC_INVALID,
    ZARC_OK, ZARC_UNAVAILABLE, LinBinding, LinFrame, bind_lin,
    load_protocol_module)

DIAGNOSTIC_ID = 60


def frame(identifier, length=8, slot=10, diagnostic=False, enhanced=False):
    return LinFrame(id=identifier, length=length, slot_ms=slot,
        diagnostic=diagnostic, checksum_enhanced=enhanced)


class LinScheduleNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = load_protocol_module("lin_schedule.c")
        bind_lin(cls.api)

    def bind(self, role=LIN_COMMANDER, baud=19200, version=2, timebase=1000):
        binding = LinBinding()
        result = self.api.zarc_lin_bind(c.byref(binding), role, baud, version,
            timebase)
        self.assertEqual(result, ZARC_OK)
        return binding

    def add(self, binding, *frames):
        for item in frames:
            result = self.api.zarc_lin_frame_add(c.byref(binding),
                c.byref(item))
            yield result

    def test_bind_admits_only_supported_roles_and_baud(self):
        binding = LinBinding()
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding), 5, 19200,
            1, 1000), ZARC_INVALID)
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding),
            LIN_COMMANDER, 999, 1, 1000), ZARC_INCOMPATIBLE)
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding),
            LIN_COMMANDER, 20001, 1, 1000), ZARC_INCOMPATIBLE)
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding),
            LIN_COMMANDER, 19200, 0, 1000), ZARC_INVALID)
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding),
            LIN_COMMANDER, 19200, 1, 0), ZARC_INVALID)
        binding = self.bind()
        self.assertTrue(binding.bound)
        self.assertEqual(binding.state, LIN_SLEEP)
        # The admitted band boundaries are accepted.
        self.assertEqual(self.api.zarc_lin_bind(c.byref(binding),
            LIN_RESPONDER, 1000, 1, 1000), ZARC_OK)
        self.assertEqual(binding.role, LIN_RESPONDER)

    def test_commander_owns_the_schedule_table(self):
        binding = self.bind()
        results = list(self.add(binding, frame(0x10), frame(0x20, length=4,
            slot=20)))
        self.assertEqual(results, [ZARC_OK, ZARC_OK])
        self.assertEqual(binding.frame_count, 2)
        # Duplicate identifiers and invalid frames are refused; the table is
        # unchanged.
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(0x10))), ZARC_CONFLICT)
        for bad in (frame(64), frame(0x30, length=0), frame(0x30, length=9),
                    frame(0x30, slot=0)):
            self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
                c.byref(bad)), ZARC_INVALID)
        self.assertEqual(binding.frame_count, 2)
        # Diagnostic identifiers are the reserved pair with enhanced checksum.
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(DIAGNOSTIC_ID, diagnostic=True))), ZARC_INVALID)
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(DIAGNOSTIC_ID, diagnostic=True, enhanced=True))),
            ZARC_OK)
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(DIAGNOSTIC_ID))), ZARC_INVALID)

    def test_responder_never_owns_a_table(self):
        binding = self.bind(role=LIN_RESPONDER)
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(0x10))), ZARC_DENIED)
        self.assertEqual(binding.refusals, 1)

    def test_table_capacity_bound(self):
        binding = self.bind()
        for index in range(8):
            self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
                c.byref(frame(0x10 + index))), ZARC_OK)
        self.assertEqual(self.api.zarc_lin_frame_add(c.byref(binding),
            c.byref(frame(0x18))), ZARC_FULL)

    def test_responder_adoption_must_match_frame_for_frame(self):
        binding = self.bind(role=LIN_RESPONDER, version=2, timebase=1000)
        peer = (LinFrame * 2)(frame(0x10), frame(0x20, length=4, slot=20))
        # A commander never adopts an external schedule.
        commander = self.bind()
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(commander), peer, 2,
            2, 1000), ZARC_DENIED)
        # Diverging version or time base is incompatible.
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(binding), peer, 2,
            3, 1000), ZARC_INCOMPATIBLE)
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(binding), peer, 2,
            2, 500), ZARC_INCOMPATIBLE)
        self.assertEqual(binding.refusals, 2)
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(binding), peer, 2,
            2, 1000), ZARC_OK)
        self.assertTrue(binding.peer_adopted)
        self.assertEqual(binding.state, LIN_OPERATIONAL)
        # Re-adoption must match the admitted table exactly.
        diverging = (LinFrame * 2)(frame(0x10, length=8, slot=11),
            frame(0x20, length=4, slot=20))
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(binding), diverging,
            2, 2, 1000), ZARC_INCOMPATIBLE)
        self.assertEqual(self.api.zarc_lin_adopt(c.byref(binding), peer, 2,
            2, 1000), ZARC_OK)

    def test_frame_conformance_requires_operational_state(self):
        binding = self.bind()
        list(self.add(binding, frame(0x10, length=8), frame(0x20, length=4,
            slot=20)))
        allowed = c.c_bool()
        # Sleep refuses schedule traffic before wake.
        self.assertEqual(self.api.zarc_lin_frame_allowed(c.byref(binding),
            0x10, 8, c.byref(allowed)), ZARC_DENIED)
        self.assertEqual(self.api.zarc_lin_wake(c.byref(binding)), ZARC_OK)
        self.assertEqual(binding.state, LIN_OPERATIONAL)
        self.assertEqual(self.api.zarc_lin_frame_allowed(c.byref(binding),
            0x10, 8, c.byref(allowed)), ZARC_OK)
        self.assertTrue(allowed.value)
        # A length divergence is incompatible; an unknown identifier is not
        # part of the admitted schedule.
        self.assertEqual(self.api.zarc_lin_frame_allowed(c.byref(binding),
            0x10, 4, c.byref(allowed)), ZARC_INCOMPATIBLE)
        self.assertFalse(allowed.value)
        self.assertEqual(self.api.zarc_lin_frame_allowed(c.byref(binding),
            0x30, 8, c.byref(allowed)), ZARC_UNAVAILABLE)

    def test_frame_timeout_supervision(self):
        binding = self.bind()
        list(self.add(binding, frame(0x10, slot=10)))
        self.api.zarc_lin_wake(c.byref(binding))
        self.assertEqual(self.api.zarc_lin_supervise(c.byref(binding), 0x10,
            100, 105), ZARC_OK)
        # Later than the allocated slot is a counted timeout.
        self.assertEqual(self.api.zarc_lin_supervise(c.byref(binding), 0x10,
            100, 111), ZARC_EXPIRED)
        self.assertEqual(binding.timeouts, 1)
        self.assertEqual(self.api.zarc_lin_supervise(c.byref(binding), 0x30,
            100, 101), ZARC_UNAVAILABLE)
        # Supervision before wake is refused.
        sleeping = self.bind()
        list(self.add(sleeping, frame(0x10, slot=10)))
        self.assertEqual(self.api.zarc_lin_supervise(c.byref(sleeping), 0x10,
            0, 1), ZARC_DENIED)

    def test_sleep_and_wake_lifecycle(self):
        binding = self.bind()
        # A wake without an admitted schedule has nothing to operate.
        self.assertEqual(self.api.zarc_lin_wake(c.byref(binding)),
            ZARC_DENIED)
        list(self.add(binding, frame(0x10)))
        self.api.zarc_lin_wake(c.byref(binding))
        self.assertEqual(self.api.zarc_lin_sleep(c.byref(binding)), ZARC_OK)
        self.assertEqual(binding.state, LIN_SLEEP)
        self.assertEqual(self.api.zarc_lin_sleep(c.byref(binding)),
            ZARC_CONFLICT)
        self.assertEqual(self.api.zarc_lin_wake(c.byref(binding)), ZARC_OK)
        self.assertEqual(binding.state, LIN_OPERATIONAL)
        self.assertEqual(self.api.zarc_lin_wake(c.byref(binding)),
            ZARC_CONFLICT)


if __name__ == "__main__":
    unittest.main()