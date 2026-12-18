/* SPDX-License-Identifier: Apache-2.0 */
/* MD-D1-F2: the five host-safe contract headers that previously declared
 * colliding enumerator identifiers (ZARC_PHASE_*, ZARC_MODE_NORMAL,
 * ZARC_HEALTH_UNAVAILABLE) must compile as one translation unit, with every
 * enumerator value pinned to its pre-rename constant. The Zephyr-side pair
 * (zarc/zephyr_health.h vs zarc/service_descriptor.h) cannot be co-included
 * without a Zephyr kernel; its values are pinned by the _Static_assert inside
 * zephyr_health.h and exercised by the rt-015 ztest and the Zephyr fixture. */
#include "zarc/host_adapter.h"
#include "zarc/lifecycle_ownership.h"
#include "zarc/portfolio_evidence.h"
#include "zarc/vehicle_mode.h"
#include "zarc/service_descriptor.h"

#include <stdio.h>

_Static_assert(ZARC_HOST_PHASE_STARTUP == 0 && ZARC_HOST_PHASE_RESET == 1 &&
    ZARC_HOST_PHASE_MAINTENANCE == 2 && ZARC_HOST_PHASE_COMMUNICATION == 3,
    "zarc_host_phase values moved");
_Static_assert(ZARC_PHASE_RESET == 0 && ZARC_PHASE_BOOT == 1 &&
    ZARC_PHASE_RUN == 2 && ZARC_PHASE_MAINTENANCE == 3 &&
    ZARC_PHASE_SHUTDOWN == 4, "zarc_owner_phase values moved");
_Static_assert(ZARC_MODE_CASE_NORMAL == 0 && ZARC_MODE_CASE_HOST_LOSS == 1 &&
    ZARC_MODE_CASE_RESTART == 2 && ZARC_MODE_CASE_OVERLOAD == 3 &&
    ZARC_MODE_CASE_POWER == 4 && ZARC_MODE_CASE_COUNT == 5,
    "zarc_mode_case values moved");
_Static_assert(ZARC_MODE_CASE_MASK == 0x1Fu, "zarc_mode_case mask moved");
_Static_assert(ZARC_MODE_OFF == 0 && ZARC_MODE_NORMAL == 1 &&
    ZARC_MODE_SERVICE == 2 && ZARC_MODE_DEGRADED == 3 &&
    ZARC_MODE_SLEEP == 4 && ZARC_MODE_WAKE == 5 && ZARC_MODE_COUNT == 6,
    "zarc_vehicle_mode values moved");
_Static_assert(ZARC_HEALTH_UNAVAILABLE == 0 && ZARC_HEALTH_STOPPED == 1 &&
    ZARC_HEALTH_DEGRADED == 2 && ZARC_HEALTH_READY == 3,
    "zarc_service_health values moved");

#define CHECK(x) do { if (!(x)) { printf("ZARC-HEADER-COEXISTENCE FAIL line %d\n",__LINE__); return 1; } } while (0)

int main(void)
{
    /* The collision pairs must stay distinct in value space, not just name
     * space: host phase RESET/Maintenance vs owner phase RESET/MAINTENANCE,
     * portfolio NORMAL case (0) vs vehicle NORMAL (1). */
    CHECK((unsigned)ZARC_HOST_PHASE_RESET != (unsigned)ZARC_PHASE_RESET);
    CHECK((unsigned)ZARC_HOST_PHASE_MAINTENANCE != (unsigned)ZARC_PHASE_MAINTENANCE);
    CHECK((unsigned)ZARC_MODE_CASE_NORMAL != (unsigned)ZARC_MODE_NORMAL);
    printf("ZARC-HEADER-COEXISTENCE PASS\n");
    return 0;
}
