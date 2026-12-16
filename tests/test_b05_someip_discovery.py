# SPDX-License-Identifier: Apache-2.0
"""Track B05 native SOME/IP service discovery regressions (ZARC-CON-021).

The admitted discovery state candidate in src/runtime/core/src/
someip_service.c is exercised through ctypes: versioned instances,
availability windows, subscription lifetimes, expiry accounting and the
selected restart behaviour. The module owns no wire format and no sockets;
physical SOME/IP peer interoperability stays with the admitted peer tests.
"""
import ctypes as c
import unittest

from tests.b05_native_harness import (
    ZARC_CONFLICT, ZARC_FULL, ZARC_INCOMPATIBLE, ZARC_INVALID, ZARC_OK,
    ZARC_UNAVAILABLE, ZARC_UNKNOWN, SomeIpNode, bind_someip,
    load_protocol_module)

SERVICE = 0x1234
INSTANCE = 0x0001
CONSUMER = 0x0042
MAX_TTL = 1000


class SomeIpDiscoveryNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = load_protocol_module("someip_service.c")
        bind_someip(cls.api)

    def node(self, max_ttl=MAX_TTL):
        node = SomeIpNode()
        ttl = c.c_uint32(max_ttl)
        self.assertEqual(self.api.zarc_someip_init(c.byref(node),
            c.byref(ttl)), ZARC_OK)
        return node

    def status(self, node, service=SERVICE, instance=INSTANCE, major=1,
               now=0):
        available = c.c_bool()
        result = self.api.zarc_someip_status(c.byref(node), service, instance,
            major, now, c.byref(available))
        return result, available.value

    def subscription_status(self, node, consumer=CONSUMER, now=0):
        available = c.c_bool()
        result = self.api.zarc_someip_subscription_status(c.byref(node),
            consumer, SERVICE, INSTANCE, now, c.byref(available))
        return result, available.value

    def test_init_bounds(self):
        node = SomeIpNode()
        ttl = c.c_uint32(0)
        self.assertEqual(self.api.zarc_someip_init(c.byref(node),
            c.byref(ttl)), ZARC_INVALID)
        node = self.node()
        ttl = c.c_uint32(MAX_TTL)
        self.assertEqual(self.api.zarc_someip_init(c.byref(node),
            c.byref(ttl)), ZARC_CONFLICT)

    def test_offer_requires_identifiers_and_bounded_ttl(self):
        node = self.node()
        for service, instance, major in ((0, INSTANCE, 1),
                                         (SERVICE, 0, 1),
                                         (SERVICE, INSTANCE, 0)):
            self.assertEqual(self.api.zarc_someip_offer(c.byref(node), service,
                instance, major, 1, 100, 0), ZARC_INVALID)
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), SERVICE,
            INSTANCE, 1, 1, MAX_TTL + 1, 0), ZARC_INVALID)

    def test_availability_window_and_expiry(self):
        node = self.node()
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), SERVICE,
            INSTANCE, 1, 7, 100, 0), ZARC_OK)
        self.assertEqual(self.status(node, now=99), (ZARC_OK, True))
        self.assertEqual(node.services[0].minor, 7)
        # Expiry is explicit: the instance is unavailable at the TTL bound.
        self.assertEqual(self.api.zarc_someip_poll(c.byref(node), 100),
            ZARC_OK)
        self.assertEqual(self.status(node, now=100), (ZARC_OK, False))
        self.assertEqual(node.expired_services, 1)
        self.assertEqual(node.offers, 1)
        # A re-offer refreshes the window and counts the offer again.
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), SERVICE,
            INSTANCE, 1, 8, 100, 150), ZARC_OK)
        self.assertEqual(node.services[0].offers, 2)
        self.assertEqual(self.status(node, now=150), (ZARC_OK, True))

    def test_major_version_change_requires_stop(self):
        node = self.node()
        self.api.zarc_someip_offer(c.byref(node), SERVICE, INSTANCE, 1, 1,
            100, 0)
        # A different major version of an offered instance is refused.
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), SERVICE,
            INSTANCE, 2, 1, 100, 10), ZARC_CONFLICT)
        # Status under the wrong major reports the mismatch explicitly.
        self.assertEqual(self.status(node, major=2, now=10),
            (ZARC_INCOMPATIBLE, False))
        self.assertEqual(self.api.zarc_someip_stop_offer(c.byref(node),
            SERVICE, INSTANCE, 1, 20), ZARC_OK)
        self.assertEqual(self.api.zarc_someip_stop_offer(c.byref(node),
            SERVICE, INSTANCE, 2, 20), ZARC_UNKNOWN)
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), SERVICE,
            INSTANCE, 2, 1, 100, 30), ZARC_OK)
        self.assertEqual(self.status(node, major=2, now=30), (ZARC_OK, True))

    def test_stop_offer_and_restart_restores_subscription(self):
        node = self.node()
        self.api.zarc_someip_offer(c.byref(node), SERVICE, INSTANCE, 1, 1,
            MAX_TTL, 0)
        self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node),
            CONSUMER, SERVICE, INSTANCE, 1, 500, 0), ZARC_OK)
        self.assertEqual(self.subscription_status(node, now=10),
            (ZARC_OK, True))
        self.api.zarc_someip_stop_offer(c.byref(node), SERVICE, INSTANCE, 1, 20)
        # Withdrawal makes the instance unavailable; the subscription itself
        # has not expired.
        self.assertEqual(self.subscription_status(node, now=30),
            (ZARC_OK, False))
        # Re-offer after a stop restores the unexpired subscription: this is
        # the selected restart behaviour.
        self.api.zarc_someip_offer(c.byref(node), SERVICE, INSTANCE, 1, 2,
            MAX_TTL, 40)
        self.assertEqual(self.subscription_status(node, now=50),
            (ZARC_OK, True))
        self.assertEqual(node.stops, 1)

    def test_subscription_requires_offered_service_and_matching_version(self):
        node = self.node()
        self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node),
            CONSUMER, SERVICE, INSTANCE, 1, 100, 0), ZARC_UNAVAILABLE)
        self.api.zarc_someip_offer(c.byref(node), SERVICE, INSTANCE, 1, 1,
            MAX_TTL, 0)
        self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node),
            CONSUMER, SERVICE, INSTANCE, 2, 100, 10), ZARC_INCOMPATIBLE)
        self.assertEqual(node.version_mismatches, 1)
        self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node), 0,
            SERVICE, INSTANCE, 1, 100, 10), ZARC_INVALID)

    def test_expired_subscription_is_invalid_while_service_offered(self):
        node = self.node()
        self.api.zarc_someip_offer(c.byref(node), SERVICE, INSTANCE, 1, 1,
            MAX_TTL, 0)
        self.api.zarc_someip_subscribe(c.byref(node), CONSUMER, SERVICE,
            INSTANCE, 1, 100, 0)
        self.assertEqual(self.api.zarc_someip_poll(c.byref(node), 100),
            ZARC_OK)
        self.assertEqual(node.expired_subscriptions, 1)
        # The service is still offered but the subscription expired: the
        # consumer has no valid availability claim.
        self.assertEqual(self.subscription_status(node, now=110),
            (ZARC_UNKNOWN, False))
        self.assertEqual(self.status(node, now=110), (ZARC_OK, True))

    def test_unknown_instance(self):
        node = self.node()
        self.assertEqual(self.status(node, now=0), (ZARC_UNKNOWN, False))

    def test_capacity_bounds(self):
        node = self.node()
        for index in range(8):
            self.assertEqual(self.api.zarc_someip_offer(c.byref(node),
                0x100 + index, INSTANCE, 1, 1, MAX_TTL, 0), ZARC_OK)
        self.assertEqual(self.api.zarc_someip_offer(c.byref(node), 0x999,
            INSTANCE, 1, 1, MAX_TTL, 0), ZARC_FULL)
        # Subscriptions are bounded independently of the service table.
        for consumer in range(1, 9):
            self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node),
                consumer, 0x101, INSTANCE, 1, MAX_TTL, 0), ZARC_OK)
        self.assertEqual(self.api.zarc_someip_subscribe(c.byref(node), 99,
            0x101, INSTANCE, 1, MAX_TTL, 0), ZARC_FULL)


if __name__ == "__main__":
    unittest.main()