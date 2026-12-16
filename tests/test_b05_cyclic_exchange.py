# SPDX-License-Identifier: Apache-2.0
"""Track B05 native cyclic signal exchange regressions (ZARC-CON-030).

The admitted cyclic exchange candidate in src/runtime/core/src/
cyclic_exchange.c is exercised through ctypes against independently derived
expectations: allocated transmit period, receive deadline, missed-window
accounting and the selected unavailable-state policy. No bus or transport is
modelled; the module is caller-clock driven by contract.
"""
import ctypes as c
import unittest

from tests.b05_native_harness import (
    CYCLIC_ABSENT, CYCLIC_HOLD, CYCLIC_STALE, CYCLIC_UNAVAILABLE,
    CYCLIC_VALID, ZARC_CONFLICT, ZARC_EXPIRED, ZARC_INVALID, ZARC_OK,
    ZARC_UNAVAILABLE, CyclicExchange, bind_cyclic, load_protocol_module)


class CyclicExchangeNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = load_protocol_module("cyclic_exchange.c")
        bind_cyclic(cls.api)

    def configured(self, period=10, deadline=5, policy=CYCLIC_HOLD):
        exchange = CyclicExchange()
        result = self.api.zarc_cyclic_init(c.byref(exchange), period, deadline,
            policy)
        self.assertEqual(result, ZARC_OK)
        return exchange

    def test_init_bounds(self):
        exchange = CyclicExchange()
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 0, 5,
            CYCLIC_HOLD), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 10, 0,
            CYCLIC_HOLD), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 4, 5,
            CYCLIC_HOLD), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 10, 5,
            7), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 10, 5,
            CYCLIC_UNAVAILABLE), ZARC_OK)
        # Reconfiguration of an admitted exchange is refused.
        self.assertEqual(self.api.zarc_cyclic_init(c.byref(exchange), 10, 5,
            CYCLIC_HOLD), ZARC_CONFLICT)

    def test_transmit_period_accounting(self):
        exchange = self.configured(period=10, deadline=5)
        late = c.c_bool()
        # The first transmission establishes the phase.
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 100,
            c.byref(late)), ZARC_OK)
        self.assertFalse(late.value)
        self.assertEqual(exchange.tx_count, 1)
        # An early transmission is refused and leaves counters unchanged.
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 105,
            c.byref(late)), ZARC_CONFLICT)
        self.assertFalse(late.value)
        self.assertEqual(exchange.tx_count, 1)
        # Exactly the allocated period is on time.
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 110,
            c.byref(late)), ZARC_OK)
        self.assertFalse(late.value)
        # Later than period plus deadline is late and counted.
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 126,
            c.byref(late)), ZARC_OK)
        self.assertTrue(late.value)
        self.assertEqual(exchange.late, 1)
        self.assertEqual(exchange.tx_count, 3)
        # The period boundary plus exactly the deadline is still on time.
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 136,
            c.byref(late)), ZARC_OK)
        self.assertFalse(late.value)

    def test_receive_deadline_and_missed_windows(self):
        exchange = self.configured(period=10, deadline=5)
        accepted = c.c_bool()
        self.assertEqual(self.api.zarc_cyclic_receive(c.byref(exchange), 0,
            c.byref(accepted)), ZARC_OK)
        self.assertTrue(accepted.value)
        self.assertEqual(self.api.zarc_cyclic_receive(c.byref(exchange), 5,
            c.byref(accepted)), ZARC_OK)
        self.assertTrue(accepted.value)
        self.assertEqual(exchange.rx_count, 2)
        # Age 11 from the moved baseline crosses (11 - 5 - 1) / 10 + 1 = 1
        # deadline window.
        self.assertEqual(self.api.zarc_cyclic_receive(c.byref(exchange), 16,
            c.byref(accepted)), ZARC_EXPIRED)
        self.assertFalse(accepted.value)
        self.assertEqual(exchange.missed, 1)
        self.assertEqual(exchange.rx_count, 2)
        # The refused observation moved the baseline; polling does not
        # inflate the outage count.
        self.assertEqual(self.api.zarc_cyclic_poll(c.byref(exchange), 16),
            ZARC_OK)
        self.assertEqual(exchange.missed, 1)
        # Age 6 after the moved baseline crosses one further window.
        self.assertEqual(self.api.zarc_cyclic_poll(c.byref(exchange), 22),
            ZARC_OK)
        self.assertEqual(exchange.missed, 2)

    def test_poll_counts_only_newly_crossed_windows(self):
        exchange = self.configured(period=10, deadline=5)
        accepted = c.c_bool()
        self.api.zarc_cyclic_receive(c.byref(exchange), 0, c.byref(accepted))
        for now in (6, 7, 8, 9, 15):
            self.assertEqual(self.api.zarc_cyclic_poll(c.byref(exchange), now),
                ZARC_OK)
        # Age 15 crosses exactly one window; repeated polls add nothing more.
        self.assertEqual(exchange.missed, 1)
        self.api.zarc_cyclic_poll(c.byref(exchange), 25)
        self.assertEqual(exchange.missed, 2)

    def test_availability_policy_hold(self):
        exchange = self.configured(period=10, deadline=5, policy=CYCLIC_HOLD)
        age = c.c_uint32(999)
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 0, c.byref(age)), CYCLIC_ABSENT)
        accepted = c.c_bool()
        self.api.zarc_cyclic_receive(c.byref(exchange), 100, c.byref(accepted))
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 104, c.byref(age)), CYCLIC_VALID)
        self.assertEqual(age.value, 4)
        # HOLD retains the last value but reports it stale, never current.
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 106, c.byref(age)), CYCLIC_STALE)
        self.assertEqual(age.value, 6)

    def test_availability_policy_unavailable(self):
        exchange = self.configured(period=10, deadline=5,
            policy=CYCLIC_UNAVAILABLE)
        age = c.c_uint32(999)
        accepted = c.c_bool()
        self.api.zarc_cyclic_receive(c.byref(exchange), 0, c.byref(accepted))
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 4, c.byref(age)), CYCLIC_VALID)
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 6, c.byref(age)), CYCLIC_ABSENT)

    def test_ambiguous_interval_refused(self):
        exchange = self.configured(period=10, deadline=5)
        accepted = c.c_bool()
        self.api.zarc_cyclic_receive(c.byref(exchange), 0, c.byref(accepted))
        age = c.c_uint32(999)
        # An interval of half the counter range or more is ambiguous and is
        # refused rather than interpreted.
        self.assertEqual(self.api.zarc_cyclic_receive(
            c.byref(exchange), 0x80000000, c.byref(accepted)),
            ZARC_UNAVAILABLE)
        self.assertFalse(accepted.value)
        self.assertEqual(self.api.zarc_cyclic_availability(
            c.byref(exchange), 0x80000000, c.byref(age)), CYCLIC_ABSENT)

    def test_unconfigured_object_refused(self):
        exchange = CyclicExchange()
        late = c.c_bool()
        accepted = c.c_bool()
        self.assertEqual(self.api.zarc_cyclic_transmit(c.byref(exchange), 0,
            c.byref(late)), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_receive(c.byref(exchange), 0,
            c.byref(accepted)), ZARC_INVALID)
        self.assertEqual(self.api.zarc_cyclic_poll(c.byref(exchange), 0),
            ZARC_INVALID)


if __name__ == "__main__":
    unittest.main()