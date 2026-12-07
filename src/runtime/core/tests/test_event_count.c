/* SPDX-License-Identifier: MIT */
#include "zarc/event_count.h"
#include <assert.h>

int main(void)
{
    struct zarc_event_count c = {0}, other = {0};
    uint32_t n = 99;
    assert(zarc_event_count_take(&c, 1, &n) == ZARC_UNAVAILABLE && n == 99);
    for (unsigned i = 0; i < 100; ++i)
        assert(zarc_event_count_record(&c, 1) == ZARC_OK);
    assert(zarc_event_count_take(&c, 30, &n) == ZARC_OK && n == 30);
    assert(zarc_event_count_record(&c, 5) == ZARC_OK);
    assert(zarc_event_count_take(&c, 100, &n) == ZARC_OK && n == 75);
    assert(c.pending == 0 && other.pending == 0);
    assert(zarc_event_count_record(&c, UINT32_MAX) == ZARC_OK);
    assert(zarc_event_count_record(&c, 1) == ZARC_FULL && c.overflow);
    assert(zarc_event_count_take(&c, 1, &n) == ZARC_UNKNOWN && n == 75);
    assert(zarc_event_count_record(&c, 1) == ZARC_FULL);
    assert(zarc_event_count_record(&other, 2) == ZARC_OK);
    assert(zarc_event_count_take(&other, 1, &n) == ZARC_OK && n == 1);
    assert(zarc_event_count_record(&other, 0) == ZARC_INVALID);
    assert(zarc_event_count_take(&other, 0, &n) == ZARC_INVALID);
    assert(zarc_event_count_take(&other, 1, 0) == ZARC_INVALID);
    return 0;
}
