/* SPDX-License-Identifier: MIT */
#include "zarc/grouped_signals.h"


static int grouped_signals_test(void)
{
    struct zarc_signal_group g = {0};
    struct zarc_group_snapshot out = {0};
    CHECK(zarc_group_init(&g, 1, 0x8003u) == ZARC_OK);
    CHECK(zarc_group_publish(&g, &out) == ZARC_UNAVAILABLE);
    CHECK(zarc_group_begin(&g, 1, 1) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 1, 0, INT32_MIN) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 1, 0, INT32_MIN) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 1, 0, 3) == ZARC_CONFLICT);
    CHECK(zarc_group_publish(&g, &out) == ZARC_UNAVAILABLE);
    CHECK(!out.complete && out.received == 1 && out.values[0] == INT32_MIN);
    CHECK(zarc_group_put(&g, 1, 1, 1, 4) == ZARC_CONFLICT);
    CHECK(zarc_group_begin(&g, 1, 2) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 1, 1, 4) == ZARC_UNAVAILABLE);
    CHECK(zarc_group_put(&g, 1, 2, 1, 42) == ZARC_OK);
    CHECK(zarc_group_begin(&g, 1, 3) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 2, 0, 5) == ZARC_UNAVAILABLE);
    CHECK(zarc_group_put(&g, 1, 3, 0, -8) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 3, 15, INT32_MAX) == ZARC_OK);
    CHECK(zarc_group_put(&g, 1, 3, 2, 5) == ZARC_INVALID);
    CHECK(zarc_group_put(&g, 1, 3, 16, 5) == ZARC_INVALID);
    CHECK(zarc_group_put(&g, 1, 3, 1, 12) == ZARC_OK);
    CHECK(zarc_group_publish(&g, &out) == ZARC_OK);
    CHECK(out.complete && out.generation == 3 && out.received == 0x8003u);
    CHECK(out.values[0] == -8 && out.values[1] == 12 && out.values[15] == INT32_MAX);
    /* Publication is a repeatable snapshot read: a second publish of the same
     * sealed generation returns the identical snapshot. */
    struct zarc_group_snapshot repeated = {0};
    CHECK(zarc_group_publish(&g, &repeated) == ZARC_OK);
    CHECK(repeated.epoch == out.epoch && repeated.generation == out.generation &&
          repeated.received == out.received && repeated.complete);
    CHECK(repeated.values[0] == -8 && repeated.values[1] == 12 &&
          repeated.values[15] == INT32_MAX);
    CHECK(repeated.values[2] == 0);
    CHECK(zarc_group_begin(&g, 1, 3) == ZARC_CONFLICT);
    CHECK(zarc_group_begin(&g, 1, UINT32_MAX) == ZARC_CONFLICT);
    CHECK(zarc_group_init(&g, 1, 3) == ZARC_CONFLICT);
    CHECK(zarc_group_init(&g, 2, 3) == ZARC_OK);
    /* Generation exhaustion is permanent for the group; wrapping is refused. */
    g.generation = UINT32_MAX;
    CHECK(zarc_group_begin(&g, 2, UINT32_MAX) == ZARC_FULL);
    g.generation = 0;
    CHECK(zarc_group_begin(&g, 1, 4) == ZARC_UNAVAILABLE);
    CHECK(zarc_group_begin(&g, 2, 1) == ZARC_OK);
    CHECK(zarc_group_publish(&g, &out) == ZARC_UNAVAILABLE);
    CHECK(!out.complete && out.received == 0 && out.values[0] == 0);
    return 0;
}
