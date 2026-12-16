/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_POWER_BUDGET_H
#define ZARC_POWER_BUDGET_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate power and frequency mode admission contract (ZARC-RT-021).
 *
 * A physical power or frequency mode is described by the wake latency it
 * costs, the peripherals it keeps available, whether synchronized time and
 * device ownership survive entry, and the references held against it. A mode is
 * admitted only when every allocation in force at that moment still holds:
 *
 *   - a local deadline is preserved only while the declared wake latency fits
 *     inside the shortest deadline in force, otherwise the shortfall is
 *     reported and the mode is refused as expired;
 *   - every peripheral the allocations require has to stay available, so a
 *     missing peripheral is unavailable rather than silently absent;
 *   - time quality and device ownership are either preserved or the mode is
 *     incompatible;
 *   - a sleep or off mode may not be entered while a reference is held, so
 *     references stay balanced across every transition.
 *
 * A refused mode is left disabled; it is never entered with the need unmet.
 * The platform performs the actual clock and frequency change. No I/O. */

#define ZARC_POWER_MODES 4u
#define ZARC_POWER_REFERENCES 8u

enum zarc_power_state {
    ZARC_POWER_ON = 0,
    ZARC_POWER_LOW,
    ZARC_POWER_SLEEP,
    ZARC_POWER_OFF
};

/* What the admitted mode has to preserve while it is in force. A zero deadline
 * means no local deadline is currently in force. */
struct zarc_power_need {
    uint32_t deadline_ms;
    uint32_t peripheral_mask;
    bool time_quality;
    bool ownership;
};

struct zarc_power_mode {
    uint16_t id;
    enum zarc_power_state state;
    uint32_t wake_latency_ms;
    uint32_t peripheral_mask;
    bool time_quality;
    bool ownership;
    bool admitted;
};

struct zarc_power_policy {
    struct zarc_power_mode modes[ZARC_POWER_MODES];
    uint8_t count;
    uint8_t current;
    uint32_t references;
    uint32_t refusals;
    uint32_t violations;
    uint32_t shortfall_ms;
    uint32_t worst_wake_ms;
    bool active;
};

/* A mode without a bounded wake latency cannot be checked against a deadline,
 * so it is not a mode. Identifiers are unique and non-zero. */
enum zarc_result zarc_power_declare(struct zarc_power_policy *policy, uint16_t id,
    enum zarc_power_state state, uint32_t wake_latency_ms, uint32_t peripheral_mask,
    bool time_quality, bool ownership);
/* Admission against the needs in force. A refused mode is reported and left
 * disabled; the shortfall against a deadline is published for the caller. */
enum zarc_result zarc_power_admit(struct zarc_power_policy *policy, uint16_t id,
    const struct zarc_power_need *need);
/* Admit and enter in one step. An unadmitted mode is denied, and a sleep or off
 * mode is denied while a reference is held. */
enum zarc_result zarc_power_enter(struct zarc_power_policy *policy, uint16_t id,
    const struct zarc_power_need *need);
/* Leaving a mode costs its declared wake latency. An observed latency beyond
 * the allocation is expired and counted, but the mode is still left. */
enum zarc_result zarc_power_leave(struct zarc_power_policy *policy,
    uint32_t observed_wake_ms);
/* References are balanced: an unmatched release is a conflict and the declared
 * capacity is never exceeded. */
enum zarc_result zarc_power_reference(struct zarc_power_policy *policy,
    int32_t delta);
#ifdef __cplusplus
}
#endif
#endif
