/* SPDX-License-Identifier: MIT */
#include "src/role_service.h"
#include <assert.h>

int main(void)
{
    for (enum vhl_role role=VHL_BODY; role<=VHL_SAFETY_OBSERVER; ++role) {
        struct vhl_service service;
        struct vhl_status status;
        struct vhl_sample x = {1, 12000, true, true, false};
        assert(vhl_init(&service, role));
        assert(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.request=false;
        assert(vhl_step(&service, &x, &status) && status.mode==VHL_READY);
        x.sequence++; x.request=true;
        assert(vhl_step(&service, &x, &status));
        assert(status.eligible == (role != VHL_SAFETY_OBSERVER));
        x.sequence++; x.supply_mv=9000;
        assert(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.supply_mv=12000;
        assert(vhl_step(&service, &x, &status) && !status.eligible);
        x.sequence++; x.request=false;
        assert(vhl_step(&service, &x, &status) && status.mode==VHL_READY);
        x.sequence++; x.request=true; x.maintenance=true;
        assert(vhl_step(&service, &x, &status) && !status.eligible);
        /* A refused sequence still publishes the observed request rather than
         * a defaulted zero alongside the hold mode. */
        assert(!vhl_step(&service, &x, &status) && !status.eligible);
        assert(status.requested == x.request && status.sequence == x.sequence);
    }
    return 0;
}
