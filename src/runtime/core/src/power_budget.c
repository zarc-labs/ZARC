/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/power_budget.h"

#include <string.h>

static struct zarc_power_mode *find(struct zarc_power_policy *policy, uint16_t id)
{
    size_t i;
    for (i = 0; i < policy->count && i < ZARC_POWER_MODES; i++)
        if (policy->modes[i].id == id) return &policy->modes[i];
    return NULL;
}

static unsigned index_of(const struct zarc_power_policy *policy, uint16_t id)
{
    size_t i;
    for (i = 0; i < policy->count && i < ZARC_POWER_MODES; i++)
        if (policy->modes[i].id == id) return (unsigned)i;
    return ZARC_POWER_MODES;
}

enum zarc_result zarc_power_declare(struct zarc_power_policy *policy, uint16_t id,
    enum zarc_power_state state, uint32_t wake_latency_ms, uint32_t peripheral_mask,
    bool time_quality, bool ownership)
{
    struct zarc_power_mode *slot;
    if (policy == NULL) return ZARC_INVALID;
    if (id == 0u) return ZARC_INVALID;
    if ((unsigned)state > (unsigned)ZARC_POWER_OFF) return ZARC_INVALID;
    /* A mode whose cost is unbounded cannot be checked against a deadline. */
    if (wake_latency_ms == 0u) return ZARC_INVALID;
    if (find(policy, id) != NULL) return ZARC_CONFLICT;
    if (policy->count >= ZARC_POWER_MODES) return ZARC_FULL;
    slot = &policy->modes[policy->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->state = state;
    slot->wake_latency_ms = wake_latency_ms;
    slot->peripheral_mask = peripheral_mask;
    slot->time_quality = time_quality;
    slot->ownership = ownership;
    policy->count++;
    return ZARC_OK;
}

enum zarc_result zarc_power_admit(struct zarc_power_policy *policy, uint16_t id,
    const struct zarc_power_need *need)
{
    struct zarc_power_mode *mode;
    uint32_t missing;
    if (policy == NULL || need == NULL) return ZARC_INVALID;
    mode = find(policy, id);
    if (mode == NULL) { policy->refusals++; return ZARC_UNAVAILABLE; }
    /* A mode that cannot satisfy this need stays disabled. */
    mode->admitted = false;
    /* Entering and returning has to fit inside the shortest deadline in force,
     * so the wake latency is the whole cost that may be spent on it. */
    if (need->deadline_ms != 0u && mode->wake_latency_ms > need->deadline_ms) {
        policy->shortfall_ms = mode->wake_latency_ms - need->deadline_ms;
        policy->refusals++;
        return ZARC_EXPIRED;
    }
    missing = need->peripheral_mask & ~mode->peripheral_mask;
    if (missing != 0u) { policy->refusals++; return ZARC_UNAVAILABLE; }
    /* Time quality and device ownership survive the mode or the mode does not
     * apply to this allocation at all. */
    if ((need->time_quality && !mode->time_quality) ||
        (need->ownership && !mode->ownership)) {
        policy->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    mode->admitted = true;
    return ZARC_OK;
}

enum zarc_result zarc_power_enter(struct zarc_power_policy *policy, uint16_t id,
    const struct zarc_power_need *need)
{
    struct zarc_power_mode *mode;
    enum zarc_result result;
    unsigned index;
    if (policy == NULL || need == NULL) return ZARC_INVALID;
    mode = find(policy, id);
    if (mode == NULL) { policy->refusals++; return ZARC_UNAVAILABLE; }
    if (policy->active && policy->current == index_of(policy, id)) {
        policy->refusals++;
        return ZARC_CONFLICT;
    }
    result = zarc_power_admit(policy, id, need);
    if (result != ZARC_OK) return result;
    /* Dropping power with an outstanding reference would leak the reference,
     * so the transition is denied instead of being entered unbalanced. */
    if (policy->references != 0u &&
        (mode->state == ZARC_POWER_SLEEP || mode->state == ZARC_POWER_OFF)) {
        policy->refusals++;
        mode->admitted = false;
        return ZARC_DENIED;
    }
    index = index_of(policy, id);
    policy->current = (uint8_t)index;
    policy->active = true;
    return ZARC_OK;
}

enum zarc_result zarc_power_leave(struct zarc_power_policy *policy,
    uint32_t observed_wake_ms)
{
    const struct zarc_power_mode *mode;
    if (policy == NULL) return ZARC_INVALID;
    if (!policy->active || policy->current >= policy->count) return ZARC_CONFLICT;
    mode = &policy->modes[policy->current];
    if (observed_wake_ms > policy->worst_wake_ms)
        policy->worst_wake_ms = observed_wake_ms;
    policy->active = false;
    /* The mode is left either way: staying in it would be worse than the late
     * wake that is being reported. */
    if (observed_wake_ms > mode->wake_latency_ms) {
        policy->violations++;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_power_reference(struct zarc_power_policy *policy,
    int32_t delta)
{
    if (policy == NULL || delta == 0) return ZARC_INVALID;
    if (delta > 0) {
        if ((uint32_t)delta > ZARC_POWER_REFERENCES - policy->references) {
            policy->refusals++;
            return ZARC_FULL;
        }
        policy->references += (uint32_t)delta;
        return ZARC_OK;
    }
    {
        /* Widened so the most negative delta cannot overflow on negation. */
        uint32_t released = (uint32_t)(-(int64_t)delta);
        /* A release without a matching acquisition is unbalanced, not a
         * no-op. */
        if (released > policy->references) {
            policy->refusals++;
            return ZARC_CONFLICT;
        }
        policy->references -= released;
    }
    return ZARC_OK;
}
