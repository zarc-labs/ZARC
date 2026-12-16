/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/actuator_service.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_registration(void)
{
    struct zarc_actuators actuators;
    uint16_t id;
    memset(&actuators, 0, sizeof(actuators));

    CHECK(zarc_actuator_register(&actuators, 0u, 0, 100, 5, ZARC_FALLBACK_HOLD) ==
        ZARC_INVALID);
    CHECK(zarc_actuator_register(&actuators, 1u, 100, 0, 5, ZARC_FALLBACK_HOLD) ==
        ZARC_INVALID);
    CHECK(zarc_actuator_register(&actuators, 1u, 0, 100, 0, ZARC_FALLBACK_HOLD) ==
        ZARC_INVALID);
    CHECK(zarc_actuator_register(&actuators, 1u, 0, 100, 5,
        (enum zarc_actuator_fallback)9) == ZARC_INVALID);
    /* A zero fallback outside the bounds would leave the admitted range. */
    CHECK(zarc_actuator_register(&actuators, 1u, 10, 100, 5, ZARC_FALLBACK_ZERO) ==
        ZARC_INVALID);

    /* Lamp, fan and servo fixtures. */
    CHECK(zarc_actuator_register(&actuators, 1u, 0, 1, 1, ZARC_FALLBACK_DISABLED) ==
        ZARC_OK);
    CHECK(zarc_actuator_register(&actuators, 2u, 0, 100, 5, ZARC_FALLBACK_ZERO) ==
        ZARC_OK);
    CHECK(zarc_actuator_register(&actuators, 3u, -90, 90, 3, ZARC_FALLBACK_HOLD) ==
        ZARC_OK);
    CHECK(zarc_actuator_register(&actuators, 1u, 0, 1, 1, ZARC_FALLBACK_HOLD) ==
        ZARC_CONFLICT);
    id = 4u;
    while (actuators.count < ZARC_ACTUATORS) {
        CHECK(zarc_actuator_register(&actuators, id, 0, 10, 1,
            ZARC_FALLBACK_HOLD) == ZARC_OK);
        id++;
    }
    CHECK(zarc_actuator_register(&actuators, 99u, 0, 10, 1, ZARC_FALLBACK_HOLD) ==
        ZARC_FULL);
}

static void test_command_and_feedback(void)
{
    struct zarc_actuators actuators;
    bool confirmed = true;
    memset(&actuators, 0, sizeof(actuators));
    CHECK(zarc_actuator_register(&actuators, 2u, 0, 100, 5, ZARC_FALLBACK_ZERO) ==
        ZARC_OK);

    CHECK(zarc_actuator_command(&actuators, 9u, 40) == ZARC_UNAVAILABLE);
    CHECK(zarc_actuator_command(&actuators, 2u, 101) == ZARC_INVALID);
    CHECK(zarc_actuator_command(&actuators, 2u, -1) == ZARC_INVALID);
    CHECK(zarc_actuator_command(&actuators, 2u, 40) == ZARC_OK);

    /* Feedback from the command path is not independent evidence. */
    CHECK(zarc_actuator_feedback(&actuators, 2u, 40, false) == ZARC_DENIED);
    CHECK(zarc_actuator_feedback(&actuators, 2u, 200, true) == ZARC_INVALID);
    CHECK(zarc_actuator_confirm(&actuators, 2u, &confirmed) == ZARC_UNAVAILABLE);
    CHECK(confirmed == false);

    CHECK(zarc_actuator_feedback(&actuators, 2u, 43, true) == ZARC_OK);
    CHECK(zarc_actuator_confirm(&actuators, 2u, &confirmed) == ZARC_OK);
    CHECK(confirmed == true);
    /* Divergence beyond the tolerance is a conflict and is counted. */
    CHECK(zarc_actuator_feedback(&actuators, 2u, 60, true) == ZARC_OK);
    CHECK(zarc_actuator_confirm(&actuators, 2u, &confirmed) == ZARC_CONFLICT);
    CHECK(confirmed == false);
    CHECK(actuators.items[0].mismatches == 1u);
    CHECK(actuators.items[0].confirmations == 1u);
}

static void test_fallback(void)
{
    struct zarc_actuators actuators;
    int32_t value = -1;
    bool active = false;
    memset(&actuators, 0, sizeof(actuators));
    CHECK(zarc_actuator_register(&actuators, 1u, 0, 1, 1, ZARC_FALLBACK_DISABLED) ==
        ZARC_OK);
    CHECK(zarc_actuator_register(&actuators, 2u, 0, 100, 5, ZARC_FALLBACK_ZERO) ==
        ZARC_OK);
    CHECK(zarc_actuator_register(&actuators, 3u, -90, 90, 3, ZARC_FALLBACK_HOLD) ==
        ZARC_OK);

    /* Withdrawing without a command is a conflict. */
    CHECK(zarc_actuator_withdraw(&actuators, 1u, &value, &active) == ZARC_CONFLICT);

    CHECK(zarc_actuator_command(&actuators, 1u, 1) == ZARC_OK);
    CHECK(zarc_actuator_withdraw(&actuators, 1u, &value, &active) == ZARC_OK);
    CHECK(value == 0);
    CHECK(active == false);

    CHECK(zarc_actuator_command(&actuators, 2u, 70) == ZARC_OK);
    CHECK(zarc_actuator_withdraw(&actuators, 2u, &value, &active) == ZARC_OK);
    CHECK(value == 0);
    CHECK(active == true);

    /* The hold fallback retains the last applied value. */
    CHECK(zarc_actuator_command(&actuators, 3u, -30) == ZARC_OK);
    CHECK(zarc_actuator_withdraw(&actuators, 3u, &value, &active) == ZARC_OK);
    CHECK(value == -30);
    CHECK(active == true);
    CHECK(zarc_actuator_withdraw(&actuators, 3u, &value, &active) == ZARC_CONFLICT);
    CHECK(zarc_actuator_withdraw(&actuators, 9u, &value, &active) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_registration();
    test_command_and_feedback();
    test_fallback();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-ACTUATOR-SERVICE PASS\n");
    return 0;
}
