/* SPDX-License-Identifier: MIT */
#include "zarc/event_count.h"


static int event_count_test(void)
{
    struct zarc_event_count c = {0}, other = {0};
    uint32_t n = 99;
    CHECK(zarc_event_count_take(&c, 1, &n) == ZARC_UNAVAILABLE && n == 99);
    for (unsigned i = 0; i < 100; ++i)
        CHECK(zarc_event_count_record(&c, 1) == ZARC_OK);
    CHECK(zarc_event_count_take(&c, 30, &n) == ZARC_OK && n == 30);
    CHECK(zarc_event_count_record(&c, 5) == ZARC_OK);
    CHECK(zarc_event_count_take(&c, 100, &n) == ZARC_OK && n == 75);
    CHECK(c.pending == 0 && other.pending == 0);
    CHECK(zarc_event_count_record(&c, UINT32_MAX) == ZARC_OK);
    CHECK(zarc_event_count_record(&c, 1) == ZARC_FULL && c.overflow);
    CHECK(zarc_event_count_take(&c, 1, &n) == ZARC_UNKNOWN && n == 75);
    CHECK(zarc_event_count_record(&c, 1) == ZARC_FULL);
    CHECK(zarc_event_count_reset(&c, false) == ZARC_CONFLICT && c.overflow);
    CHECK(zarc_event_count_reset(&c, true) == ZARC_OK && !c.pending && !c.overflow);
    CHECK(zarc_event_count_take(&c, 1, &n) == ZARC_UNAVAILABLE && n == 75);
    CHECK(zarc_event_count_reset(0, true) == ZARC_INVALID);
    CHECK(zarc_event_count_record(&other, 2) == ZARC_OK);
    CHECK(zarc_event_count_take(&other, 1, &n) == ZARC_OK && n == 1);
    CHECK(zarc_event_count_record(&other, 0) == ZARC_INVALID);
    CHECK(zarc_event_count_take(&other, 0, &n) == ZARC_INVALID);
    CHECK(zarc_event_count_take(&other, 1, 0) == ZARC_INVALID);
    CHECK(zarc_event_count_reinitialize(NULL) == ZARC_INVALID);
    CHECK(zarc_event_count_reinitialize(&c) == ZARC_OK);
    CHECK(!c.overflow && !c.pending && other.pending == 1);
    CHECK(zarc_event_count_record(&c, 2) == ZARC_OK);
    CHECK(zarc_event_count_take(&c, 2, &n) == ZARC_OK && n == 2);
    return 0;
}
