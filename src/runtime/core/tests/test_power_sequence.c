/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/power_sequence.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-POWER-SEQUENCE FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    struct zarc_power_plan plan;
    CHECK(zarc_power_plan_init(&plan, 100, 0x1u) == ZARC_OK);
    CHECK(zarc_power_plan_add(&plan, 0, 10, true) == ZARC_OK);
    CHECK(zarc_power_plan_add(&plan, 0, 10, true) == ZARC_CONFLICT);
    CHECK(zarc_power_plan_add(&plan, 1, 20, true) == ZARC_OK);
    CHECK(zarc_power_plan_add(&plan, 2, 0, false) == ZARC_OK);
    CHECK(zarc_power_plan_add(&plan, 32, 0, true) == ZARC_INVALID);

    struct zarc_power_plan disabled = {0};
    CHECK(zarc_power_plan_init(&disabled, 0, 0) == ZARC_INVALID);
    CHECK(zarc_power_plan_add(&disabled, 0, 10, true) == ZARC_INVALID);

    struct zarc_power_plan no_rails;
    CHECK(zarc_power_plan_init(&no_rails, 100, 0) == ZARC_OK);
    struct zarc_power_sequence empty = {0};
    CHECK(zarc_power_start(&empty, &no_rails, 0) == ZARC_INVALID);
    CHECK(zarc_power_start(&empty, &disabled, 0) == ZARC_INVALID);

    struct zarc_power_sequence sequence = {0};
    CHECK(zarc_power_start(&sequence, &plan, 1000) == ZARC_OK);
    CHECK(zarc_power_start(&sequence, &plan, 1000) == ZARC_CONFLICT);
    CHECK(zarc_power_advance(&sequence, 1005, 0x1u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1010, 0x0u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1010, 0x1u) == ZARC_OK);
    CHECK(zarc_power_on(&sequence) == 0x1u);
    CHECK(zarc_power_advance(&sequence, 1020, 0x2u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1030, 0x2u) == ZARC_OK);
    CHECK(zarc_power_on(&sequence) == 0x3u);
    CHECK(zarc_power_advance(&sequence, 1040, 0x0u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1130, 0x0u) == ZARC_OK);
    CHECK(sequence.skipped == 1);
    CHECK(zarc_power_complete(&sequence));
    CHECK(zarc_power_advance(&sequence, 1140, 0x0u) == ZARC_CONFLICT);

    CHECK(zarc_power_down(&sequence, 1200) == ZARC_OK);
    CHECK(zarc_power_down(&sequence, 1200) == ZARC_CONFLICT);
    CHECK(zarc_power_advance(&sequence, 1200, 0x0u) == ZARC_OK);
    CHECK(zarc_power_advance(&sequence, 1210, 0x2u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1230, 0x0u) == ZARC_OK);
    CHECK(zarc_power_on(&sequence) == 0x1u);
    CHECK(zarc_power_advance(&sequence, 1250, 0x1u) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_advance(&sequence, 1350, 0x1u) == ZARC_EXPIRED);
    CHECK(sequence.faulted);
    CHECK(sequence.timeouts == 1);
    CHECK(zarc_power_advance(&sequence, 1360, 0x0u) == ZARC_DENIED);
    CHECK(zarc_power_fallback(&sequence) == ZARC_OK);
    CHECK(zarc_power_on(&sequence) == 0x1u);
    CHECK(!zarc_power_complete(&sequence));

    struct zarc_power_sequence required = {0};
    CHECK(zarc_power_start(&required, &plan, 2000) == ZARC_OK);
    CHECK(zarc_power_advance(&required, 2100, 0x0u) == ZARC_EXPIRED);
    CHECK(required.faulted);
    CHECK(required.timeouts == 1);
    CHECK(zarc_power_advance(&required, 2110, 0x1u) == ZARC_DENIED);
    struct zarc_power_plan malformed = plan;
    malformed.rails[0].id = 32;
    struct zarc_power_sequence rejected = {0};
    CHECK(zarc_power_start(&rejected, &malformed, 0) == ZARC_INVALID);
    CHECK(zarc_power_plan_add(&plan, 3, 101, true) == ZARC_INVALID);
    CHECK(zarc_power_start(&rejected, &plan, 1000) == ZARC_OK);
    CHECK(zarc_power_advance(&rejected, 999, 0) == ZARC_INVALID);
    CHECK(rejected.faulted);
    printf("ZARC-POWER-SEQUENCE PASS\n");
    return 0;
}
