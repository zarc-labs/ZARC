/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/power_sequence.h"

#define ZARC_POWER_TIME_MAX 0x7FFFFFFFu

static bool early(uint32_t now_ms, uint32_t since_ms, uint32_t settle_ms)
{
    return (int32_t)(now_ms - since_ms) < (int32_t)settle_ms;
}

static bool late(uint32_t now_ms, uint32_t since_ms, uint32_t limit_ms)
{
    return (int32_t)(now_ms - since_ms) >= (int32_t)limit_ms;
}

enum zarc_result zarc_power_plan_init(struct zarc_power_plan *plan,
    uint32_t step_timeout_ms, uint32_t fallback_mask)
{
    if (!plan) return ZARC_INVALID;
    if (!step_timeout_ms || step_timeout_ms > ZARC_POWER_TIME_MAX)
        return ZARC_INVALID;
    struct zarc_power_plan next = {0};
    next.step_timeout_ms = step_timeout_ms;
    next.fallback_mask = fallback_mask;
    *plan = next;
    return ZARC_OK;
}

enum zarc_result zarc_power_plan_add(struct zarc_power_plan *plan, uint32_t id,
    uint32_t settle_ms, bool required)
{
    if (!plan || !plan->step_timeout_ms) return ZARC_INVALID;
    if (id >= 32u || settle_ms > plan->step_timeout_ms) return ZARC_INVALID;
    if (plan->count >= ZARC_POWER_RAILS) return ZARC_FULL;
    for (uint32_t index = 0; index < plan->count; ++index)
        if (plan->rails[index].id == id) return ZARC_CONFLICT;
    struct zarc_power_rail *rail = &plan->rails[plan->count];
    rail->id = id;
    rail->settle_ms = settle_ms;
    rail->required = required;
    ++plan->count;
    return ZARC_OK;
}

enum zarc_result zarc_power_start(struct zarc_power_sequence *sequence,
    const struct zarc_power_plan *plan, uint32_t now_ms)
{
    if (!sequence || !plan) return ZARC_INVALID;
    if (!plan->count || plan->count > ZARC_POWER_RAILS)
        return ZARC_INVALID;
    if (!plan->step_timeout_ms || plan->step_timeout_ms > ZARC_POWER_TIME_MAX)
        return ZARC_INVALID;
    uint32_t seen = 0;
    for (uint32_t i = 0; i < plan->count; ++i) {
        if (plan->rails[i].id >= 32u || plan->rails[i].settle_ms > plan->step_timeout_ms)
            return ZARC_INVALID;
        const uint32_t bit = 1u << plan->rails[i].id;
        if (seen & bit) return ZARC_INVALID;
        seen |= bit;
    }
    if (plan->fallback_mask & ~seen) return ZARC_INVALID;
    if (sequence->started) return ZARC_CONFLICT;
    struct zarc_power_sequence next = {0};
    next.plan = *plan;
    next.started = true;
    next.last_ms = now_ms;
    *sequence = next;
    return ZARC_OK;
}

static enum zarc_result ascend(struct zarc_power_sequence *sequence,
    uint32_t now_ms, uint32_t feedback_mask)
{
    const struct zarc_power_rail *rail = &sequence->plan.rails[sequence->index];
    const uint32_t bit = 1u << rail->id;
    if (sequence->on_mask & bit) {
        ++sequence->index;
        sequence->last_ms = now_ms;
    } else if (early(now_ms, sequence->last_ms, rail->settle_ms)) {
        return ZARC_UNAVAILABLE;
    } else if (feedback_mask & bit) {
        sequence->on_mask |= bit;
        ++sequence->index;
        ++sequence->steps;
        sequence->last_ms = now_ms;
    } else if (late(now_ms, sequence->last_ms, sequence->plan.step_timeout_ms)) {
        if (rail->required) {
            sequence->faulted = true;
            ++sequence->faults;
            ++sequence->timeouts;
            return ZARC_EXPIRED;
        }
        /* Optional rail: skip it, never pretend it is on. */
        ++sequence->index;
        ++sequence->skipped;
        sequence->last_ms = now_ms;
    } else {
        return ZARC_UNAVAILABLE;
    }
    if (sequence->index >= sequence->plan.count) sequence->complete = true;
    return ZARC_OK;
}

static enum zarc_result descend(struct zarc_power_sequence *sequence,
    uint32_t now_ms, uint32_t feedback_mask)
{
    const struct zarc_power_rail *rail =
        &sequence->plan.rails[sequence->index - 1u];
    const uint32_t bit = 1u << rail->id;
    if (!(sequence->on_mask & bit)) {
        --sequence->index;
        sequence->last_ms = now_ms;
    } else if (early(now_ms, sequence->last_ms, rail->settle_ms)) {
        return ZARC_UNAVAILABLE;
    } else if (!(feedback_mask & bit)) {
        sequence->on_mask &= ~bit;
        --sequence->index;
        ++sequence->steps;
        sequence->last_ms = now_ms;
    } else if (late(now_ms, sequence->last_ms, sequence->plan.step_timeout_ms)) {
        sequence->faulted = true;
        ++sequence->faults;
        ++sequence->timeouts;
        return ZARC_EXPIRED;
    } else {
        return ZARC_UNAVAILABLE;
    }
    if (!sequence->index) sequence->complete = true;
    return ZARC_OK;
}

enum zarc_result zarc_power_advance(struct zarc_power_sequence *sequence,
    uint32_t now_ms, uint32_t feedback_mask)
{
    if (!sequence || !sequence->started) return ZARC_INVALID;
    if (sequence->complete) return ZARC_CONFLICT;
    if (sequence->faulted) return ZARC_DENIED;
    if ((int32_t)(now_ms - sequence->last_ms) < 0) {
        sequence->faulted = true;
        ++sequence->faults;
        return ZARC_INVALID;
    }
    return sequence->descending ? descend(sequence, now_ms, feedback_mask)
                                : ascend(sequence, now_ms, feedback_mask);
}

enum zarc_result zarc_power_down(struct zarc_power_sequence *sequence,
    uint32_t now_ms)
{
    if (!sequence || !sequence->started) return ZARC_INVALID;
    if (sequence->faulted) return ZARC_DENIED;
    if (sequence->descending) return ZARC_CONFLICT;
    sequence->descending = true;
    sequence->complete = false;
    sequence->index = sequence->plan.count;
    sequence->last_ms = now_ms;
    return ZARC_OK;
}

enum zarc_result zarc_power_fallback(struct zarc_power_sequence *sequence)
{
    if (!sequence || !sequence->started) return ZARC_INVALID;
    sequence->on_mask = sequence->plan.fallback_mask;
    sequence->faulted = true;
    sequence->complete = false;
    ++sequence->faults;
    return ZARC_OK;
}

bool zarc_power_complete(const struct zarc_power_sequence *sequence)
{
    if (!sequence || !sequence->started) return false;
    return sequence->complete && !sequence->faulted;
}

uint32_t zarc_power_on(const struct zarc_power_sequence *sequence)
{
    if (!sequence || !sequence->started) return 0;
    return sequence->on_mask;
}
