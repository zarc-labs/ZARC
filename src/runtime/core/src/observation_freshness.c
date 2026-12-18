/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/observation_freshness.h"
#include <string.h>

static uint32_t saturating_add(uint32_t left, uint32_t right)
{
    return (right > UINT32_MAX - left) ? UINT32_MAX : left + right;
}

static bool known_quality(uint32_t quality)
{
    return quality == ZARC_OBSERVATION_UNAVAILABLE ||
        quality == ZARC_OBSERVATION_GOOD ||
        quality == ZARC_OBSERVATION_INVALID;
}

/* Translates producer time into receiver time. Returns false when the
 * difference is negative beyond the declared uncertainty, which means the
 * clocks disagree more than the contract allows. */
static bool translate(const struct zarc_freshness_contract *contract,
    uint32_t produced_ms, uint32_t received_ms, uint32_t *transit_ms)
{
    const uint32_t expected = produced_ms + (uint32_t)contract->offset_ms;
    const int32_t delta = (int32_t)(received_ms - expected);
    if (delta < 0) {
        const uint32_t magnitude = (uint32_t)(-(int64_t)delta);
        if (magnitude > contract->uncertainty_ms) return false;
        *transit_ms = 0u;
        return true;
    }
    *transit_ms = (uint32_t)delta;
    return true;
}

static void zero_outputs(uint32_t *transit_ms, uint32_t *age_ms)
{
    if (transit_ms) *transit_ms = 0u;
    if (age_ms) *age_ms = 0u;
}

enum zarc_result zarc_freshness_configure(struct zarc_freshness_tracker *tracker,
    const struct zarc_freshness_contract *contract)
{
    if (!tracker || !contract) return ZARC_INVALID;
    if (!contract->producer_clock || !contract->receiver_clock ||
        !contract->sync_epoch || !contract->uncertainty_ms ||
        !contract->transit_max_ms)
        return ZARC_INVALID;
    if (contract->uncertainty_ms > ZARC_FRESHNESS_BOUND_MAX ||
        contract->transit_max_ms > ZARC_FRESHNESS_BOUND_MAX)
        return ZARC_INVALID;
    if (tracker->configured) return ZARC_CONFLICT;
    struct zarc_freshness_tracker next = {0};
    next.contract = *contract;
    next.configured = true;
    *tracker = next;
    return ZARC_OK;
}

void zarc_freshness_reset(struct zarc_freshness_tracker *tracker)
{
    if (tracker) memset(tracker, 0, sizeof *tracker);
}

static enum zarc_freshness_state refuse(struct zarc_freshness_tracker *tracker,
    uint32_t *transit_ms, uint32_t *age_ms)
{
    zero_outputs(transit_ms, age_ms);
    ++tracker->refusals;
    return ZARC_FRESHNESS_UNKNOWN;
}

enum zarc_freshness_state zarc_freshness_assess(struct zarc_freshness_tracker *tracker,
    const struct zarc_freshness_sample *sample, uint32_t receiver_clock,
    uint32_t received_ms, uint32_t *transit_ms, uint32_t *age_ms)
{
    zero_outputs(transit_ms, age_ms);
    if (!tracker || !sample)
        return ZARC_FRESHNESS_UNKNOWN;
    if (!tracker->configured || tracker->clock_fault)
        return refuse(tracker, transit_ms, age_ms);
    if (receiver_clock != tracker->contract.receiver_clock ||
        sample->clock != tracker->contract.producer_clock ||
        sample->sync_epoch != tracker->contract.sync_epoch)
        return refuse(tracker, transit_ms, age_ms);
    if (!sample->boot_epoch || !sample->generation ||
        !known_quality(sample->quality))
        return refuse(tracker, transit_ms, age_ms);
    if (tracker->receiver_seen &&
        (int32_t)(received_ms - tracker->last_received_ms) < 0) {
        /* The receiver clock moved backwards: no age can be trusted. */
        tracker->clock_fault = true;
        return refuse(tracker, transit_ms, age_ms);
    }
    uint32_t transit = 0;
    if (!translate(&tracker->contract, sample->produced_ms, received_ms, &transit))
        return refuse(tracker, transit_ms, age_ms);
    bool restarted = false;
    if (!tracker->producer_seen) {
        ++tracker->changes;
    } else if (sample->boot_epoch != tracker->last_boot ||
               sample->generation != tracker->last_generation) {
        ++tracker->restarts;
        ++tracker->changes;
        restarted = true;
    }
    /* A repeated or reordered sequence in one producer session is never
     * reported as current, even when its age is acceptable. */
    if (!restarted && tracker->producer_seen &&
        sample->sequence <= tracker->last_sequence)
        return refuse(tracker, transit_ms, age_ms);
    tracker->producer_seen = true;
    tracker->receiver_seen = true;
    tracker->last_boot = sample->boot_epoch;
    tracker->last_generation = sample->generation;
    tracker->last_sequence = sample->sequence;
    tracker->last_produced_ms = sample->produced_ms;
    tracker->last_received_ms = received_ms;
    tracker->last_quality_good = sample->quality == ZARC_OBSERVATION_GOOD;
    const uint32_t conservative = saturating_add(transit,
        tracker->contract.uncertainty_ms);
    if (transit_ms) *transit_ms = transit;
    if (age_ms) *age_ms = conservative;
    if (sample->quality != ZARC_OBSERVATION_GOOD) {
        /* The producer declares the value unusable; keep the identity and
         * timing evidence but never represent it as current. */
        ++tracker->refusals;
        return ZARC_FRESHNESS_STALE;
    }
    if (transit > tracker->contract.transit_max_ms) {
        ++tracker->refusals;
        return ZARC_FRESHNESS_STALE;
    }
    return ZARC_FRESHNESS_VALID;
}

enum zarc_freshness_state zarc_freshness_poll(
    const struct zarc_freshness_tracker *tracker, uint32_t receiver_clock,
    uint32_t now_ms, uint32_t *age_ms)
{
    if (age_ms) *age_ms = 0u;
    if (!tracker || !tracker->configured || tracker->clock_fault ||
        !tracker->producer_seen)
        return ZARC_FRESHNESS_UNKNOWN;
    if (receiver_clock != tracker->contract.receiver_clock ||
        (int32_t)(now_ms - tracker->last_received_ms) < 0)
        return ZARC_FRESHNESS_UNKNOWN;
    uint32_t transit = 0;
    if (!translate(&tracker->contract, tracker->last_produced_ms, now_ms, &transit))
        return ZARC_FRESHNESS_UNKNOWN;
    if (age_ms)
        *age_ms = saturating_add(transit, tracker->contract.uncertainty_ms);
    return !tracker->last_quality_good || transit > tracker->contract.transit_max_ms
        ? ZARC_FRESHNESS_STALE : ZARC_FRESHNESS_VALID;
}

enum zarc_result zarc_freshness_stamp(const struct zarc_freshness_sample *sample,
    int32_t value, const char *producer, struct zarc_native_observation *out)
{
    if (!sample || !producer || !out) return ZARC_INVALID;
    if (!sample->boot_epoch || !sample->generation ||
        !known_quality(sample->quality) ||
        sample->origin > ZARC_OBSERVATION_ORIGIN_MAX)
        return ZARC_INVALID;
    const size_t length = strlen(producer);
    if (!length || length > ZARC_FRESHNESS_PRODUCER_MAX) return ZARC_INVALID;
    memset(out, 0, sizeof *out);
    out->version = 1u;
    out->epoch = sample->boot_epoch;
    out->generation = sample->generation;
    out->tick = sample->produced_ms;
    out->value = value;
    out->quality = sample->quality;
    /* The declared origin travels with the stamped record; stamping never
     * upgrades a simulated or relayed value into a measurement. */
    out->origin = sample->origin;
    memcpy(out->producer, producer, length);
    return ZARC_OK;
}
