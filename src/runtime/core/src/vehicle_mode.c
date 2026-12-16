/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/vehicle_mode.h"

enum zarc_result zarc_vehicle_mode_init(struct zarc_vehicle_mode_state *state,
    const struct zarc_vehicle_mode_policy *policy,
    enum zarc_vehicle_mode initial)
{
    if (!state || !policy) return ZARC_INVALID;
    if ((uint32_t)initial >= (uint32_t)ZARC_MODE_COUNT) return ZARC_INVALID;
    if (state->configured) return ZARC_CONFLICT;
    for (uint32_t index = 0; index < (uint32_t)ZARC_MODE_COUNT; ++index)
        if (policy->allowed[index] & ~((1u << (uint32_t)ZARC_MODE_COUNT) - 1u))
            return ZARC_INVALID;
    struct zarc_vehicle_mode_state next = {0};
    next.policy = *policy;
    next.mode = initial;
    next.configured = true;
    *state = next;
    return ZARC_OK;
}

static bool wake_bit(uint32_t source)
{
    return source && !(source & (source - 1u));
}

bool zarc_vehicle_mode_allows(const struct zarc_vehicle_mode_state *state,
    enum zarc_vehicle_mode target)
{
    if (!state || !state->configured) return false;
    if ((uint32_t)target >= (uint32_t)ZARC_MODE_COUNT) return false;
    return (state->policy.allowed[state->mode] & (1u << (uint32_t)target)) != 0;
}

enum zarc_result zarc_vehicle_mode_transition(
    struct zarc_vehicle_mode_state *state, enum zarc_vehicle_mode target,
    uint32_t wake_source, uint32_t conditions)
{
    if (!state || !state->configured) return ZARC_INVALID;
    if ((uint32_t)target >= (uint32_t)ZARC_MODE_COUNT) return ZARC_INVALID;
    if (target == state->mode) return ZARC_CONFLICT;
    if (!zarc_vehicle_mode_allows(state, target)) {
        ++state->denials;
        return ZARC_DENIED;
    }
    if (wake_source & ~state->policy.wake_sources) {
        ++state->denials;
        return ZARC_DENIED;
    }
    if (wake_source && !wake_bit(wake_source)) {
        ++state->denials;
        return ZARC_DENIED;
    }
    /* Sleep exit needs wake evidence from an admitted source. */
    if (state->mode == ZARC_MODE_SLEEP && !wake_source) {
        ++state->denials;
        return ZARC_DENIED;
    }
    const uint32_t required = state->policy.conditions[target];
    if ((conditions & required) != required) {
        ++state->denials;
        return ZARC_UNAVAILABLE;
    }
    state->mode = target;
    ++state->transitions;
    if (target == ZARC_MODE_WAKE) ++state->wake_events;
    return ZARC_OK;
}

enum zarc_result zarc_host_lifecycle_init(struct zarc_host_lifecycle *host)
{
    if (!host) return ZARC_INVALID;
    if (host->configured) return ZARC_CONFLICT;
    struct zarc_host_lifecycle next = {0};
    next.configured = true;
    *host = next;
    return ZARC_OK;
}

enum zarc_result zarc_host_lifecycle_start(struct zarc_host_lifecycle *host)
{
    if (!host || !host->configured) return ZARC_INVALID;
    if (host->running) return ZARC_CONFLICT;
    host->running = true;
    ++host->starts;
    return ZARC_OK;
}

enum zarc_result zarc_host_lifecycle_stop(struct zarc_host_lifecycle *host)
{
    if (!host || !host->configured) return ZARC_INVALID;
    if (!host->running) return ZARC_CONFLICT;
    host->running = false;
    ++host->stops;
    return ZARC_OK;
}

enum zarc_result zarc_host_lifecycle_restart(struct zarc_host_lifecycle *host)
{
    if (!host || !host->configured) return ZARC_INVALID;
    host->running = true;
    ++host->restarts;
    ++host->starts;
    return ZARC_OK;
}
