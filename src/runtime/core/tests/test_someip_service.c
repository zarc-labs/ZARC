/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/someip_service.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-SOMEIP FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    struct zarc_someip_config config = {0};
    config.max_ttl_ms = 5000;
    struct zarc_someip node = {0};
    CHECK(zarc_someip_init(&node, &config) == ZARC_OK);
    CHECK(zarc_someip_init(&node, &config) == ZARC_CONFLICT);

    struct zarc_someip spare = {0};
    struct zarc_someip_config bad = {0};
    CHECK(zarc_someip_init(&spare, &bad) == ZARC_INVALID);

    bool available = false;
    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 1, 0, 0, 0) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 1, 0, 6000, 0) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&node, 0, 1, 1, 0, 1000, 0) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 0, 0, 1000, 0) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 1, 0, 1000, 0) == ZARC_OK);
    CHECK(zarc_someip_status(&node, 0x1234u, 1, 1, 10, &available) == ZARC_OK);
    CHECK(available);
    CHECK(zarc_someip_status(&node, 0x1234u, 1, 2, 10, &available) ==
        ZARC_INCOMPATIBLE);
    CHECK(!available);
    CHECK(zarc_someip_status(&node, 0x1234u, 2, 1, 10, &available) ==
        ZARC_UNKNOWN);
    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 2, 0, 1000, 20) == ZARC_CONFLICT);

    CHECK(zarc_someip_subscribe(&node, 0x2222u, 0x1234u, 1, 2, 1000, 20) ==
        ZARC_INCOMPATIBLE);
    CHECK(zarc_someip_subscribe(&node, 0x2222u, 0x1234u, 1, 1, 1000, 20) ==
        ZARC_OK);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 30,
        &available) == ZARC_OK);
    CHECK(available);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 2, 30,
        &available) == ZARC_UNKNOWN);

    CHECK(zarc_someip_poll(&node, 1010) == ZARC_OK);
    CHECK(node.expired_services == 1);
    CHECK(zarc_someip_status(&node, 0x1234u, 1, 1, 1010, &available) == ZARC_OK);
    CHECK(!available);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 1010,
        &available) == ZARC_OK);
    CHECK(!available);

    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 1, 0, 1000, 1015) == ZARC_OK);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 1016,
        &available) == ZARC_OK);
    CHECK(available);

    CHECK(zarc_someip_poll(&node, 1020) == ZARC_OK);
    CHECK(node.expired_subscriptions == 1);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 1021,
        &available) == ZARC_UNKNOWN);
    CHECK(!available);

    CHECK(zarc_someip_subscribe(&node, 0x2222u, 0x1234u, 1, 1, 500, 1030) ==
        ZARC_OK);
    CHECK(zarc_someip_stop_offer(&node, 0x1234u, 1, 1, 1040) == ZARC_OK);
    CHECK(node.stops == 1);
    CHECK(zarc_someip_status(&node, 0x1234u, 1, 1, 1041, &available) == ZARC_OK);
    CHECK(!available);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 1042,
        &available) == ZARC_OK);
    CHECK(!available);
    CHECK(zarc_someip_stop_offer(&node, 0x1234u, 1, 1, 1043) == ZARC_UNKNOWN);

    CHECK(zarc_someip_offer(&node, 0x1234u, 1, 2, 1, 1000, 1050) == ZARC_OK);
    CHECK(zarc_someip_status(&node, 0x1234u, 1, 1, 1051, &available) ==
        ZARC_INCOMPATIBLE);
    CHECK(!available);
    CHECK(zarc_someip_subscription_status(&node, 0x2222u, 0x1234u, 1, 1052,
        &available) == ZARC_INCOMPATIBLE);
    CHECK(!available);
    CHECK(zarc_someip_subscribe(&node, 0x2222u, 0x1234u, 1, 2, 1000, 1060) ==
        ZARC_CONFLICT);
    CHECK(node.version_mismatches == 1);

    struct zarc_someip full = {0};
    CHECK(zarc_someip_init(&full, &config) == ZARC_OK);
    for (uint32_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index)
        CHECK(zarc_someip_offer(&full, (uint16_t)(0x2000u + index), 1, 1, 0,
            1000, 0) == ZARC_OK);
    CHECK(zarc_someip_offer(&full, 0x3000u, 1, 1, 0, 1000, 0) == ZARC_FULL);
    for (uint32_t index = 0; index < ZARC_SOMEIP_SUBSCRIPTIONS; ++index)
        CHECK(zarc_someip_subscribe(&full, (uint16_t)(0x4000u + index),
            0x2000u, 1, 1, 1000, 0) == ZARC_OK);
    CHECK(zarc_someip_subscribe(&full, 0x5000u, 0x2000u, 1, 1, 1000, 0) ==
        ZARC_FULL);
    CHECK(zarc_someip_poll(&full, 1000) == ZARC_OK);
    CHECK(zarc_someip_offer(&full, 0x3000u, 1, 1, 0, 1000, 1001) == ZARC_OK);
    CHECK(zarc_someip_subscribe(&full, 0x5000u, 0x3000u, 1, 1, 1000, 1001) == ZARC_OK);

    /* Issue #1212: the expiry instant is a monotonic-clock addition. When
     * now_ms + ttl_ms would pass the signed 32-bit half-space that elapsed()
     * compares in, the offer is refused instead of wrapping the deadline into
     * the past (which would publish an already-expired window as live). */
    struct zarc_someip wrap = {0};
    struct zarc_someip_config wrap_config = {0};
    wrap_config.max_ttl_ms = 0x7FFFFFFFu;
    CHECK(zarc_someip_init(&wrap, &wrap_config) == ZARC_OK);
    /* now + ttl would reach 0x80000000 and wrap the deadline into the past. */
    CHECK(zarc_someip_offer(&wrap, 0x6000u, 1, 1, 0, 0x7FFFFFFFu,
        0x7FFFFFFEu) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&wrap, 0x6000u, 1, 1, 0, 2, 0x7FFFFFFEu) == ZARC_INVALID);
    CHECK(zarc_someip_offer(&wrap, 0x6000u, 1, 1, 0, 1, 0x7FFFFFFFu) == ZARC_INVALID);
    /* The largest representable deadline (0x7FFFFFFF) is still accepted. */
    CHECK(zarc_someip_offer(&wrap, 0x6000u, 1, 1, 0, 1, 0x7FFFFFFEu) == ZARC_OK);
    CHECK(zarc_someip_status(&wrap, 0x6000u, 1, 1, 0x7FFFFFFEu, &available) == ZARC_OK);
    CHECK(available);
    /* One millisecond later the deadline is reached and the instance is
     * reported unavailable, not wrapped into availability. */
    CHECK(zarc_someip_status(&wrap, 0x6000u, 1, 1, 0x7FFFFFFFu + 1u, &available) == ZARC_OK);
    CHECK(!available);
    /* The same boundary applies to subscriptions. */
    CHECK(zarc_someip_subscribe(&wrap, 0x7000u, 0x6000u, 1, 1, 0x7FFFFFFFu,
        0x7FFFFFFEu) == ZARC_INVALID);
    CHECK(zarc_someip_subscribe(&wrap, 0x7000u, 0x6000u, 1, 1, 1, 0x7FFFFFFEu) == ZARC_OK);
    printf("ZARC-SOMEIP PASS\n");
    return 0;
}
