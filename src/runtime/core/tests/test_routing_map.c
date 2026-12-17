/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/routing_map.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_route_mapping route(uint32_t id, uint32_t version,
    enum zarc_route_conversion conversion, enum zarc_route_drop drop)
{
    struct zarc_route_mapping value;
    memset(&value, 0, sizeof(value));
    value.id = id;
    value.version = version;
    value.source_network = 1u;
    value.source_signal = (uint16_t)(0x100u + id);
    value.target_network = 2u;
    value.target_signal = (uint16_t)(0x200u + id);
    value.conversion = conversion;
    value.numerator = 1;
    value.denominator = 1;
    value.offset = 0;
    value.freshness_ms = 100u;
    value.drop = drop;
    value.authority_declared = true;
    return value;
}

static void test_map_generation(void)
{
    struct zarc_routing_map map;
    struct zarc_route_mapping value;
    const struct zarc_route_mapping *resolved = NULL;
    memset(&map, 0, sizeof(map));

    value = route(1u, 3u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    CHECK(zarc_routing_add(&map, &value) == ZARC_INVALID);
    CHECK(zarc_routing_declare(&map, "", 3u) == ZARC_INVALID);
    CHECK(zarc_routing_declare(&map, "map", 0u) == ZARC_INVALID);
    CHECK(zarc_routing_declare(&map, "map", 3u) == ZARC_OK);
    CHECK(map.version == 3u);

    CHECK(zarc_routing_add(&map, NULL) == ZARC_INVALID);
    value = route(0u, 3u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    CHECK(zarc_routing_add(&map, &value) == ZARC_INVALID);
    value = route(1u, 3u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    value.authority_declared = false;
    CHECK(zarc_routing_add(&map, &value) == ZARC_DENIED);
    /* A route generated for another map version is a mapping mismatch. */
    value = route(1u, 2u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    CHECK(zarc_routing_add(&map, &value) == ZARC_INCOMPATIBLE);
    value = route(1u, 3u, ZARC_CONV_SCALE_OFFSET, ZARC_DROP_REFUSE);
    value.denominator = 0;
    CHECK(zarc_routing_add(&map, &value) == ZARC_INVALID);
    value = route(1u, 3u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    value.freshness_ms = 0u;
    CHECK(zarc_routing_add(&map, &value) == ZARC_INVALID);

    value = route(1u, 3u, ZARC_CONV_IDENTITY, ZARC_DROP_REFUSE);
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    CHECK(zarc_routing_add(&map, &value) == ZARC_CONFLICT);
    CHECK(map.refusals == 2u);
    CHECK(zarc_routing_resolve(&map, 1u, 0x101u, &resolved) == ZARC_OK);
    CHECK(resolved != NULL);
    CHECK(zarc_routing_resolve(&map, 1u, 0x999u, &resolved) == ZARC_UNAVAILABLE);
}

static void test_translation(void)
{
    struct zarc_routing_map map;
    struct zarc_route_mapping value;
    enum zarc_route_disposition disposition = ZARC_ROUTE_UNMAPPED;
    int32_t out = -1;

    memset(&map, 0, sizeof(map));
    CHECK(zarc_routing_declare(&map, "map", 1u) == ZARC_OK);
    value = route(1u, 1u, ZARC_CONV_SCALE_OFFSET, ZARC_DROP_REFUSE);
    value.numerator = 10;
    value.denominator = 2;
    value.offset = 5;
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    value = route(2u, 1u, ZARC_CONV_IDENTITY, ZARC_DROP_LAST_KNOWN);
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    value = route(3u, 1u, ZARC_CONV_IDENTITY, ZARC_DROP_ZERO);
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);

    CHECK(zarc_routing_translate(&map, 1u, 0x101u, 7, 1000u, 1050u, &out,
        &disposition) == ZARC_OK);
    CHECK(disposition == ZARC_ROUTE_CONVERTED);
    CHECK(out == 40);

    /* Unknown source: unmapped and the output is untouched. */
    out = -1;
    CHECK(zarc_routing_translate(&map, 9u, 0x101u, 7, 1000u, 1050u, &out,
        &disposition) == ZARC_UNAVAILABLE);
    CHECK(disposition == ZARC_ROUTE_UNMAPPED);
    CHECK(out == -1);

    /* Stale with refuse: dropped, and the output carries the defined
     * neutral zero instead of the caller's previous contents. */
    out = -1;
    CHECK(zarc_routing_translate(&map, 1u, 0x101u, 7, 1000u, 1200u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_DROPPED_STALE);
    CHECK(out == 0);

    /* Stale with last-known before any accepted value: nothing to publish, so
     * the output is the defined neutral zero. */
    out = -1;
    CHECK(zarc_routing_translate(&map, 1u, 0x102u, 3, 1000u, 1200u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_DROPPED_STALE);
    CHECK(out == 0);

    CHECK(zarc_routing_translate(&map, 1u, 0x102u, 3, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);
    CHECK(out == 3);
    out = -1;
    CHECK(zarc_routing_translate(&map, 1u, 0x102u, 9, 1000u, 1200u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_LAST_KNOWN);
    CHECK(out == 3);

    /* Stale with zero: the target receives the declared zero. */
    CHECK(zarc_routing_translate(&map, 1u, 0x103u, 11, 1000u, 1005u, &out,
        &disposition) == ZARC_OK);
    CHECK(out == 11);
    CHECK(zarc_routing_translate(&map, 1u, 0x103u, 12, 1000u, 1300u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_DROPPED_STALE);
    CHECK(out == 0);
}

static void test_endpoint_restart(void)
{
    struct zarc_routing_map map;
    struct zarc_route_mapping value;
    enum zarc_route_disposition disposition = ZARC_ROUTE_UNMAPPED;
    int32_t out = 0;

    memset(&map, 0, sizeof(map));
    CHECK(zarc_routing_declare(&map, "map", 1u) == ZARC_OK);
    value = route(1u, 1u, ZARC_CONV_IDENTITY, ZARC_DROP_LAST_KNOWN);
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    value = route(2u, 1u, ZARC_CONV_IDENTITY, ZARC_DROP_LAST_KNOWN);
    value.source_network = 8u;
    value.source_signal = 0x808u;
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);

    CHECK(zarc_routing_translate(&map, 1u, 0x101u, 5, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);
    CHECK(zarc_routing_translate(&map, 8u, 0x808u, 6, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);

    /* Restarting network 1 clears only network 1's cached value. */
    CHECK(zarc_routing_endpoint_restart(&map, 1u) == ZARC_OK);
    out = -1;
    CHECK(zarc_routing_translate(&map, 1u, 0x101u, 5, 1000u, 1200u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_DROPPED_STALE);
    CHECK(out == 0);
    CHECK(zarc_routing_translate(&map, 8u, 0x808u, 6, 1000u, 1200u, &out,
        &disposition) == ZARC_EXPIRED);
    CHECK(disposition == ZARC_ROUTE_LAST_KNOWN);
    CHECK(out == 6);

    CHECK(zarc_routing_endpoint_restart(&map, 42u) == ZARC_UNAVAILABLE);
}

/* MD-D1-02: out-of-range scale arithmetic saturates and is disclosed; it never
 * wraps into the opposite sign. */
static void test_scale_saturation(void)
{
    struct zarc_routing_map map;
    struct zarc_route_mapping value;
    enum zarc_route_disposition disposition = ZARC_ROUTE_UNMAPPED;
    int32_t out = 0;

    memset(&map, 0, sizeof(map));
    CHECK(zarc_routing_declare(&map, "clamp", 1u) == ZARC_OK);
    value = route(1u, 1u, ZARC_CONV_SCALE_OFFSET, ZARC_DROP_REFUSE);
    value.numerator = 1000;
    value.denominator = 1;
    value.offset = 0;
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);

    /* 2 500 000 * 1000 = 2.5e9 exceeds INT32_MAX; the wrapped result would be
     * -1794967296, so a wrap is directly observable. */
    CHECK(zarc_routing_translate(&map, 1u, 0x101u, 2500000, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);
    CHECK(disposition == ZARC_ROUTE_CONVERTED);
    CHECK(out == INT32_MAX);
    CHECK(map.conversions_clamped == 1u);

    /* Symmetrically at the negative bound: -2 500 000 * 1000 would wrap to
     * +1794967296 truncated to 1794967295-ish positive. */
    CHECK(zarc_routing_translate(&map, 1u, 0x101u, -2500000, 1000u, 1020u, &out,
        &disposition) == ZARC_OK);
    CHECK(out == INT32_MIN);
    CHECK(map.conversions_clamped == 2u);

    /* The offset is inside the saturation window, not applied after truncation. */
    memset(&map, 0, sizeof(map));
    CHECK(zarc_routing_declare(&map, "clamp", 1u) == ZARC_OK);
    value = route(2u, 1u, ZARC_CONV_SCALE_OFFSET, ZARC_DROP_REFUSE);
    value.numerator = 1;
    value.denominator = 1;
    value.offset = 2000000000;
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    CHECK(zarc_routing_translate(&map, 1u, 0x102u, 2000000000, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);
    CHECK(out == INT32_MAX);
    CHECK(map.conversions_clamped == 1u);
    /* In-range arithmetic is untouched and never counted as clamped. */
    memset(&map, 0, sizeof(map));
    CHECK(zarc_routing_declare(&map, "clamp", 1u) == ZARC_OK);
    value = route(3u, 1u, ZARC_CONV_SCALE_OFFSET, ZARC_DROP_REFUSE);
    value.numerator = 3;
    value.denominator = 2;
    value.offset = -4;
    CHECK(zarc_routing_add(&map, &value) == ZARC_OK);
    CHECK(zarc_routing_translate(&map, 1u, 0x103u, 10, 1000u, 1010u, &out,
        &disposition) == ZARC_OK);
    CHECK(out == 11);
    CHECK(map.conversions_clamped == 0u);
    CHECK(map.refusals == 0u);
}

int main(void)
{
    test_map_generation();
    test_translation();
    test_scale_saturation();
    test_endpoint_restart();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-ROUTING-MAP PASS\n");
    return 0;
}
