# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.service_someip import sd_entry, sd_packet
from engineering.simulation.someip_discovery import Discovery


class DiscoveryTests(unittest.TestCase):
    def test_expiry_withdrawal_and_recovery(self):
        d = Discovery()
        offer = sd_packet(1, sd_entry(1, 1, 2, True), 30000)
        self.assertFalse(d.status(0).available)
        self.assertEqual(d.offer(offer, 1).generation, 1)
        self.assertEqual(d.status(1000).port, 30000)
        self.assertFalse(d.status(1001).available)
        self.assertEqual(d.offer(offer, 1002).generation, 2)
        stop = sd_packet(2, sd_entry(1, 0, 2))
        self.assertFalse(d.offer(stop, 1003).available)
        self.assertEqual(d.offer(offer, 1004).generation, 3)
        self.assertFalse(d.disconnect(1005).available)
        with self.assertRaises(ValueError):
            d.offer(sd_packet(3, sd_entry(1, 1, 3, True), 30000), 1006)
        self.assertFalse(d.status(1006).available)

    def test_subscription_lifetime_declared_and_expired(self):
        d = Discovery()
        offer = sd_packet(1, sd_entry(1, 1, 2, True), 30000)
        self.assertEqual(d.subscriptions(0)['state'], 'NONE')
        d.offer(offer, 1)
        self.assertEqual(d.subscriptions(1)['state'], 'NONE')
        d.subscribe(2, ttl_ms=1000)
        self.assertEqual(d.subscriptions(2)['state'], 'ACTIVE')
        # A repeated offer while the service stays available does not change
        # the availability generation and does not extend the declared window.
        d.offer(offer, 500)
        self.assertEqual(d.subscriptions(500)['state'], 'ACTIVE')
        self.assertEqual(d.subscriptions(1001)['state'], 'ACTIVE')
        self.assertEqual(d.subscriptions(1002)['state'], 'LAPSED')

    def test_subscription_does_not_survive_restart_without_regrant(self):
        d = Discovery()
        offer = sd_packet(1, sd_entry(1, 1, 2, True), 30000)
        d.offer(offer, 1)
        d.subscribe(2, ttl_ms=5000)
        self.assertEqual(d.subscriptions(2)['state'], 'ACTIVE')
        stop = sd_packet(2, sd_entry(1, 0, 2))
        d.offer(stop, 10)
        self.assertFalse(d.subscriptions(10)['available'])
        self.assertEqual(d.subscriptions(10)['state'], 'LAPSED')
        # Provider restart: a new availability generation must not silently
        # re-activate a subscription granted before the withdrawal.
        d.offer(offer, 11)
        self.assertTrue(d.subscriptions(11)['available'])
        self.assertEqual(d.subscriptions(11)['state'], 'LAPSED')
        d.subscribe(11, ttl_ms=5000)
        self.assertEqual(d.subscriptions(11)['state'], 'ACTIVE')

    def test_subscription_lapsed_on_offer_expiry_withdrawal(self):
        d = Discovery()
        offer = sd_packet(1, sd_entry(1, 1, 2, True), 30000)
        d.offer(offer, 1)
        d.subscribe(2, ttl_ms=5000)
        self.assertEqual(d.subscriptions(1000)['state'], 'ACTIVE')
        # The one-second offer TTL expires before the declared subscription.
        self.assertEqual(d.subscriptions(1001)['state'], 'LAPSED')
        d.offer(offer, 1002)
        self.assertEqual(d.subscriptions(1002)['state'], 'LAPSED')

    def test_subscription_input_validation(self):
        d = Discovery()
        for ttl in (0, -1, True, 1.5, '60', 2**31):
            with self.subTest(ttl=ttl):
                with self.assertRaises(ValueError):
                    d.subscribe(0, ttl_ms=ttl)
        d.subscribe(5, ttl_ms=100)
        with self.assertRaises(ValueError):
            d.subscribe(4, ttl_ms=100)
        with self.assertRaises(ValueError):
            d.subscribe(2**63 - 1, ttl_ms=100)

if __name__ == "__main__":
    unittest.main()
