/* SPDX-License-Identifier: Apache-2.0 */
#ifndef VHL_ROLE_SERVICE_H
#define VHL_ROLE_SERVICE_H
#include <stdbool.h>
#include <stdint.h>

/* Virtual bench status service, not an actuator driver or safety controller.
 * Input values are normalized candidate observations from a local adapter.
 * Every call publishes a new immutable status; no physical authority. */
enum vhl_role { VHL_BODY=3, VHL_POWER=4, VHL_SAFETY_OBSERVER=5 };
enum vhl_mode { VHL_HOLD, VHL_READY, VHL_DEGRADED };
struct vhl_sample {
    uint32_t sequence;
    uint16_t supply_mv;
    bool valid, request, maintenance;
};
struct vhl_status {
    uint32_t sequence;
    enum vhl_mode mode;
    bool requested, eligible;
};
struct vhl_service {
    enum vhl_role role;
    uint32_t sequence;
    bool initialized, armed;
};
bool vhl_init(struct vhl_service *service, enum vhl_role role);
bool vhl_step(struct vhl_service *service, const struct vhl_sample *sample,
              struct vhl_status *status);
#endif
