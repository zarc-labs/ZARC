/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_VEHICLE_MODE_H
#define ZARC_VEHICLE_MODE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate vehicle mode coordination (ZARC-SVC-018). Modes, wake sources,
 * prerequisites and permitted transitions are explicit policy; a denied or
 * unready transition leaves the mode unchanged and is counted. Sleep exit
 * requires wake evidence from an admitted source, so a mode change cannot be
 * fabricated by a caller that only restarted the host.
 *
 * The host lifecycle is a separate object: restarting or stopping the host
 * report never changes the vehicle mode, which keeps the two lifecycles
 * independent. No heap, no timers. */
enum zarc_vehicle_mode {
    ZARC_MODE_OFF = 0,
    ZARC_MODE_NORMAL,
    ZARC_MODE_SERVICE,
    ZARC_MODE_DEGRADED,
    ZARC_MODE_SLEEP,
    ZARC_MODE_WAKE,
    ZARC_MODE_COUNT
};

/* Prerequisite condition bits supplied by the caller for a transition. */
#define ZARC_MODE_CONDITION_NETWORK 0x1u
#define ZARC_MODE_CONDITION_APPLICATIONS 0x2u
#define ZARC_MODE_CONDITION_SHUTDOWN 0x4u

/* Wake source bits. */
#define ZARC_WAKE_CAN 0x1u
#define ZARC_WAKE_ETHERNET 0x2u
#define ZARC_WAKE_IGNITION 0x4u
#define ZARC_WAKE_DIAGNOSTIC 0x8u
#define ZARC_WAKE_INTERNAL 0x10u

struct zarc_vehicle_mode_policy {
    /* Bit target set permitted from each source mode. */
    uint32_t allowed[ZARC_MODE_COUNT];
    /* Prerequisite condition bits required to enter each target mode. */
    uint32_t conditions[ZARC_MODE_COUNT];
    uint32_t wake_sources;
};

struct zarc_vehicle_mode_state {
    struct zarc_vehicle_mode_policy policy;
    enum zarc_vehicle_mode mode;
    uint32_t transitions;
    uint32_t denials;
    uint32_t wake_events;
    bool configured;
};

struct zarc_host_lifecycle {
    uint32_t starts, stops, restarts;
    bool running;
    bool configured;
};

enum zarc_result zarc_vehicle_mode_init(struct zarc_vehicle_mode_state *state,
    const struct zarc_vehicle_mode_policy *policy,
    enum zarc_vehicle_mode initial);
enum zarc_result zarc_vehicle_mode_transition(
    struct zarc_vehicle_mode_state *state, enum zarc_vehicle_mode target,
    uint32_t wake_source, uint32_t conditions);
bool zarc_vehicle_mode_allows(const struct zarc_vehicle_mode_state *state,
    enum zarc_vehicle_mode target);

enum zarc_result zarc_host_lifecycle_init(struct zarc_host_lifecycle *host);
enum zarc_result zarc_host_lifecycle_start(struct zarc_host_lifecycle *host);
enum zarc_result zarc_host_lifecycle_stop(struct zarc_host_lifecycle *host);
/* Restarts the host report only; the vehicle mode is untouched. */
enum zarc_result zarc_host_lifecycle_restart(struct zarc_host_lifecycle *host);
#ifdef __cplusplus
}
#endif
#endif
