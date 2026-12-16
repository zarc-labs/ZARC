/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/power_budget.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_declaration(void)
{
    struct zarc_power_policy policy;
    memset(&policy, 0, sizeof(policy));

    CHECK(zarc_power_declare(NULL, 1u, ZARC_POWER_LOW, 10u, 1u, false, false) ==
        ZARC_INVALID);
    CHECK(zarc_power_declare(&policy, 0u, ZARC_POWER_LOW, 10u, 1u, false, false) ==
        ZARC_INVALID);
    CHECK(zarc_power_declare(&policy, 1u, (enum zarc_power_state)9, 10u, 1u, false,
        false) == ZARC_INVALID);
    /* An unbounded wake cost cannot be checked against a deadline. */
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_SLEEP, 0u, 1u, false, false) ==
        ZARC_INVALID);
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_SLEEP, 40u, 1u, false, false) ==
        ZARC_OK);
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_OFF, 90u, 0u, false, false) ==
        ZARC_CONFLICT);
    CHECK(zarc_power_declare(&policy, 2u, ZARC_POWER_OFF, 90u, 0u, false, false) ==
        ZARC_OK);
    CHECK(zarc_power_declare(&policy, 3u, ZARC_POWER_LOW, 5u, 0xFu, true, true) ==
        ZARC_OK);
    CHECK(zarc_power_declare(&policy, 4u, ZARC_POWER_ON, 1u, 0xFu, true, true) ==
        ZARC_OK);
    CHECK(zarc_power_declare(&policy, 5u, ZARC_POWER_ON, 1u, 0xFu, true, true) ==
        ZARC_FULL);
    CHECK(policy.count == ZARC_POWER_MODES);
}

static void test_admission_against_need(void)
{
    struct zarc_power_policy policy;
    struct zarc_power_need need;
    memset(&policy, 0, sizeof(policy));
    memset(&need, 0, sizeof(need));
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_SLEEP, 40u, 0x1u, false,
        false) == ZARC_OK);
    CHECK(zarc_power_declare(&policy, 2u, ZARC_POWER_LOW, 5u, 0x3u, true, true) ==
        ZARC_OK);

    CHECK(zarc_power_admit(&policy, 9u, &need) == ZARC_UNAVAILABLE);
    CHECK(zarc_power_admit(&policy, 1u, NULL) == ZARC_INVALID);
    CHECK(zarc_power_admit(NULL, 1u, &need) == ZARC_INVALID);

    /* No deadline and no peripheral need: the deep mode is admissible. */
    CHECK(zarc_power_admit(&policy, 1u, &need) == ZARC_OK);
    CHECK(policy.modes[0].admitted == true);

    /* The wake latency does not fit inside the deadline in force. */
    need.deadline_ms = 10u;
    CHECK(zarc_power_admit(&policy, 1u, &need) == ZARC_EXPIRED);
    CHECK(policy.modes[0].admitted == false);
    CHECK(policy.shortfall_ms == 30u);
    /* The shallow mode does fit. */
    CHECK(zarc_power_admit(&policy, 2u, &need) == ZARC_OK);

    /* A peripheral that the mode does not keep available is unavailable. */
    need.deadline_ms = 0u;
    need.peripheral_mask = 0x2u;
    CHECK(zarc_power_admit(&policy, 1u, &need) == ZARC_UNAVAILABLE);

    /* Time quality and ownership are either preserved or incompatible. */
    need.peripheral_mask = 0x1u;
    need.time_quality = true;
    CHECK(zarc_power_admit(&policy, 1u, &need) == ZARC_INCOMPATIBLE);
    CHECK(zarc_power_admit(&policy, 2u, &need) == ZARC_OK);
    need.time_quality = false;
    need.ownership = true;
    CHECK(zarc_power_admit(&policy, 1u, &need) == ZARC_INCOMPATIBLE);
    CHECK(zarc_power_admit(&policy, 2u, &need) == ZARC_OK);
    CHECK(policy.refusals == 5u);
}

static void test_enter_and_wake(void)
{
    struct zarc_power_policy policy;
    struct zarc_power_need need;
    memset(&policy, 0, sizeof(policy));
    memset(&need, 0, sizeof(need));
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_SLEEP, 40u, 0x1u, true, true) ==
        ZARC_OK);
    CHECK(zarc_power_declare(&policy, 2u, ZARC_POWER_OFF, 90u, 0x0u, false, false) ==
        ZARC_OK);

    CHECK(zarc_power_leave(&policy, 0u) == ZARC_CONFLICT);
    CHECK(zarc_power_enter(&policy, 1u, &need) == ZARC_OK);
    CHECK(policy.active == true);
    CHECK(policy.current == 0u);
    /* Re-entering the mode that is already in force is a conflict. */
    CHECK(zarc_power_enter(&policy, 1u, &need) == ZARC_CONFLICT);

    /* A late wake is reported and counted, but the mode is still left. */
    CHECK(zarc_power_leave(&policy, 41u) == ZARC_EXPIRED);
    CHECK(policy.active == false);
    CHECK(policy.worst_wake_ms == 41u);
    CHECK(policy.violations == 1u);

    CHECK(zarc_power_enter(&policy, 2u, &need) == ZARC_OK);
    CHECK(zarc_power_leave(&policy, 90u) == ZARC_OK);
    CHECK(policy.worst_wake_ms == 90u);
    CHECK(policy.violations == 1u);

    /* A need the mode cannot meet is refused before any transition. */
    need.time_quality = true;
    CHECK(zarc_power_enter(&policy, 2u, &need) == ZARC_INCOMPATIBLE);
    CHECK(policy.active == false);
    need.time_quality = false;
    need.deadline_ms = 20u;
    CHECK(zarc_power_enter(&policy, 1u, &need) == ZARC_EXPIRED);
    CHECK(policy.active == false);
}

static void test_balanced_references(void)
{
    struct zarc_power_policy policy;
    struct zarc_power_need need;
    memset(&policy, 0, sizeof(policy));
    memset(&need, 0, sizeof(need));
    CHECK(zarc_power_declare(&policy, 1u, ZARC_POWER_OFF, 90u, 0x0u, false, false) ==
        ZARC_OK);

    CHECK(zarc_power_reference(&policy, 0) == ZARC_INVALID);
    CHECK(zarc_power_reference(NULL, 1) == ZARC_INVALID);
    CHECK(zarc_power_reference(&policy, -1) == ZARC_CONFLICT);
    CHECK(zarc_power_reference(&policy, 2) == ZARC_OK);
    CHECK(policy.references == 2u);

    /* Power cannot be dropped while a reference is still held. */
    CHECK(zarc_power_enter(&policy, 1u, &need) == ZARC_DENIED);
    CHECK(policy.active == false);
    CHECK(policy.modes[0].admitted == false);

    CHECK(zarc_power_reference(&policy, -1) == ZARC_OK);
    CHECK(zarc_power_reference(&policy, -1) == ZARC_OK);
    CHECK(policy.references == 0u);
    CHECK(zarc_power_enter(&policy, 1u, &need) == ZARC_OK);

    CHECK(zarc_power_reference(&policy, 8) == ZARC_OK);
    CHECK(zarc_power_reference(&policy, 1) == ZARC_FULL);
    CHECK(policy.references == ZARC_POWER_REFERENCES);
    CHECK(zarc_power_reference(&policy, -9) == ZARC_CONFLICT);
    CHECK(policy.references == ZARC_POWER_REFERENCES);
    CHECK(policy.refusals == 4u);
}

int main(void)
{
    test_declaration();
    test_admission_against_need();
    test_enter_and_wake();
    test_balanced_references();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-POWER-BUDGET PASS\n");
    return 0;
}
