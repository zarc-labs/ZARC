/* SPDX-License-Identifier: Apache-2.0 */
#include "src/role_service.h"
#include "../../../../src/runtime/core/tests/test_check.h"

int main(void)
{
    for (enum vhl_role role=VHL_BODY; role<=VHL_SAFETY_OBSERVER; ++role) {
        struct vhl_service service;
        struct vhl_status status;
        struct vhl_sample x = {1, 12000, true, true, false};
        ZARC_TEST_CHECK(vhl_init(&service, role));
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.request=false;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && status.mode==VHL_READY);
        x.sequence++; x.request=true;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status));
        ZARC_TEST_CHECK(status.eligible == (role != VHL_SAFETY_OBSERVER));
        x.sequence++; x.supply_mv=9000;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.supply_mv=12000;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.request=false;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && status.mode==VHL_READY);
        x.sequence++; x.request=true; x.maintenance=true;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && !status.eligible);
        /* A refused sequence still publishes the observed request rather than
         * a defaulted zero alongside the hold mode. */
        ZARC_TEST_CHECK(!vhl_step(&service, &x, &status) && !status.eligible);
        ZARC_TEST_CHECK(status.requested == x.request && status.sequence == x.sequence);
        const enum vhl_mode unavailable = role == VHL_SAFETY_OBSERVER ? VHL_DEGRADED : VHL_HOLD;
        ZARC_TEST_CHECK(status.mode == unavailable);
        x.sequence++; x.maintenance=false; x.valid=false;
        ZARC_TEST_CHECK(vhl_step(&service, &x, &status) && !status.eligible);
        ZARC_TEST_CHECK(status.mode == unavailable);
    }
    return 0;
}
