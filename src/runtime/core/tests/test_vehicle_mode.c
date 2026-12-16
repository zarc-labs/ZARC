/* SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "zarc/vehicle_mode.h"

#define CHECK(x) do { if (!(x)) { printf("ZARC-VEHICLE-MODE FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    struct zarc_vehicle_mode_policy policy = {0};
    policy.allowed[ZARC_MODE_OFF] = 1u << ZARC_MODE_NORMAL;
    policy.allowed[ZARC_MODE_NORMAL] = (1u << ZARC_MODE_SERVICE) |
        (1u << ZARC_MODE_DEGRADED) | (1u << ZARC_MODE_SLEEP);
    policy.allowed[ZARC_MODE_SERVICE] = 1u << ZARC_MODE_NORMAL;
    policy.allowed[ZARC_MODE_DEGRADED] = 1u << ZARC_MODE_NORMAL;
    policy.allowed[ZARC_MODE_SLEEP] = 1u << ZARC_MODE_WAKE;
    policy.allowed[ZARC_MODE_WAKE] = 1u << ZARC_MODE_NORMAL;
    policy.conditions[ZARC_MODE_NORMAL] =
        ZARC_MODE_CONDITION_NETWORK | ZARC_MODE_CONDITION_APPLICATIONS;
    policy.wake_sources = ZARC_WAKE_CAN | ZARC_WAKE_IGNITION;

    struct zarc_vehicle_mode_state state = {0};
    CHECK(zarc_vehicle_mode_init(&state, &policy, ZARC_MODE_OFF) == ZARC_OK);
    CHECK(zarc_vehicle_mode_init(&state, &policy, ZARC_MODE_OFF) ==
        ZARC_CONFLICT);

    const uint32_t ready =
        ZARC_MODE_CONDITION_NETWORK | ZARC_MODE_CONDITION_APPLICATIONS;
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_NORMAL, 0, 0) ==
        ZARC_UNAVAILABLE);
    CHECK(state.mode == ZARC_MODE_OFF);
    CHECK(state.denials == 1);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_NORMAL, 0, ready) ==
        ZARC_OK);
    CHECK(state.mode == ZARC_MODE_NORMAL);
    CHECK(state.transitions == 1);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_OFF, 0, ready) ==
        ZARC_DENIED);
    CHECK(state.mode == ZARC_MODE_NORMAL);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_NORMAL, 0, ready) ==
        ZARC_CONFLICT);
    CHECK(state.transitions == 1);
    CHECK(zarc_vehicle_mode_allows(&state, ZARC_MODE_SLEEP));
    CHECK(!zarc_vehicle_mode_allows(&state, ZARC_MODE_OFF));

    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_SLEEP, 0, 0) ==
        ZARC_OK);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_WAKE, 0, 0) ==
        ZARC_DENIED);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_WAKE, ZARC_WAKE_ETHERNET,
        0) == ZARC_DENIED);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_WAKE,
        ZARC_WAKE_CAN | ZARC_WAKE_IGNITION, 0) == ZARC_DENIED);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_WAKE, ZARC_WAKE_CAN,
        0) == ZARC_OK);
    CHECK(state.mode == ZARC_MODE_WAKE);
    CHECK(state.wake_events == 1);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_NORMAL, 0, 0) ==
        ZARC_UNAVAILABLE);
    CHECK(zarc_vehicle_mode_transition(&state, ZARC_MODE_NORMAL, 0, ready) ==
        ZARC_OK);
    CHECK(zarc_vehicle_mode_transition(&state, (enum zarc_vehicle_mode)
        ZARC_MODE_COUNT, 0, ready) == ZARC_INVALID);

    struct zarc_host_lifecycle host = {0};
    CHECK(zarc_host_lifecycle_init(&host) == ZARC_OK);
    CHECK(zarc_host_lifecycle_init(&host) == ZARC_CONFLICT);
    CHECK(zarc_host_lifecycle_start(&host) == ZARC_OK);
    CHECK(zarc_host_lifecycle_restart(&host) == ZARC_OK);
    CHECK(host.restarts == 1);
    CHECK(zarc_host_lifecycle_stop(&host) == ZARC_OK);
    CHECK(!host.running);
    const uint32_t transitions = state.transitions;
    CHECK(state.mode == ZARC_MODE_NORMAL);
    CHECK(state.transitions == transitions);
    printf("ZARC-VEHICLE-MODE PASS\n");
    return 0;
}
