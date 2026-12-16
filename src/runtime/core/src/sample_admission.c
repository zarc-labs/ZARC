/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/sample_admission.h"

#include <string.h>

static struct zarc_admission_policy *find(struct zarc_admission *set, uint16_t consumer)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_ADMISSION_CONSUMERS; i++)
        if (set->consumers[i].consumer == consumer) return &set->consumers[i];
    return NULL;
}

static void reject(struct zarc_admission_result *out, enum zarc_admission_reason reason,
    uint32_t age_ms)
{
    out->verdict = ZARC_ADMIT_UNAVAILABLE;
    out->reason = reason;
    out->age_ms = age_ms;
    out->valid = false;
    out->value = 0;
}

enum zarc_result zarc_admission_declare(struct zarc_admission *set, uint16_t consumer,
    uint32_t clock, int32_t min_value, int32_t max_value, uint32_t max_age_ms,
    uint32_t uncertainty_ms, enum zarc_admission_verdict out_of_range,
    bool cross_clock)
{
    struct zarc_admission_policy *slot;
    if (set == NULL) return ZARC_INVALID;
    if (consumer == 0u || clock == 0u) return ZARC_INVALID;
    if (min_value >= max_value) return ZARC_INVALID;
    if (max_age_ms == 0u) return ZARC_INVALID;
    if (out_of_range != ZARC_ADMIT_DEGRADED && out_of_range != ZARC_ADMIT_UNAVAILABLE)
        return ZARC_INVALID;
    /* A cross-clock translation without a declared uncertainty would claim an
     * exact translation between two clocks. */
    if (cross_clock && uncertainty_ms == 0u) return ZARC_INVALID;
    if (find(set, consumer) != NULL) return ZARC_CONFLICT;
    if (set->count >= ZARC_ADMISSION_CONSUMERS) return ZARC_FULL;
    slot = &set->consumers[set->count];
    memset(slot, 0, sizeof(*slot));
    slot->consumer = consumer;
    slot->clock = clock;
    slot->min_value = min_value;
    slot->max_value = max_value;
    slot->max_age_ms = max_age_ms;
    slot->uncertainty_ms = uncertainty_ms;
    slot->out_of_range = out_of_range;
    slot->cross_clock = cross_clock;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_admission_admit(struct zarc_admission *set, uint16_t consumer,
    const struct zarc_sensor_sample *sample, uint32_t now_ms,
    struct zarc_admission_result *out)
{
    const struct zarc_admission_policy *policy;
    uint64_t age;
    if (set == NULL || out == NULL) return ZARC_INVALID;
    memset(out, 0, sizeof(*out));
    policy = find(set, consumer);
    if (policy == NULL) {
        set->refusals++;
        reject(out, ZARC_ADMIT_REASON_NONE, 0u);
        return ZARC_INVALID;
    }
    /* Missing input is an input condition, not a programming error, so it takes
     * the allocated response instead of failing the call. */
    if (sample == NULL) {
        set->unavailable++;
        reject(out, ZARC_ADMIT_REASON_MISSING, 0u);
        return ZARC_OK;
    }
    /* Without a producer identity the sample cannot be placed in any epoch. */
    if (sample->epoch == 0u) {
        set->unavailable++;
        reject(out, ZARC_ADMIT_REASON_MISSING, 0u);
        return ZARC_OK;
    }
    /* Anything other than GOOD is unavailable, including a declared invalid
     * measurement: neither may be read as a zero. */
    if (sample->quality != (uint8_t)ZARC_SENSOR_QUALITY_GOOD) {
        set->unavailable++;
        reject(out, ZARC_ADMIT_REASON_QUALITY, 0u);
        return ZARC_OK;
    }
    /* A capture stamp of zero is not a timestamp. */
    if (sample->tick_ms == 0u) {
        set->unavailable++;
        reject(out, ZARC_ADMIT_REASON_CLOCK, 0u);
        return ZARC_OK;
    }
    if (sample->tick_ms > now_ms) {
        set->unavailable++;
        reject(out, ZARC_ADMIT_REASON_FUTURE, 0u);
        return ZARC_OK;
    }
    age = now_ms - sample->tick_ms;
    if (policy->cross_clock) age += policy->uncertainty_ms;
    if (age > policy->max_age_ms) {
        set->unavailable++;
        /* Preserve the full age for admission; saturate only the public
         * 32-bit diagnostic field when the sum is not representable. */
        reject(out, ZARC_ADMIT_REASON_STALE,
            age > UINT32_MAX ? UINT32_MAX : (uint32_t)age);
        return ZARC_OK;
    }
    /* Out of the declared domain the value is never valid; the allocation says
     * whether the consumer sees it as degraded or as unavailable. */
    if (sample->value < policy->min_value || sample->value > policy->max_value) {
        out->reason = ZARC_ADMIT_REASON_RANGE;
        out->age_ms = (uint32_t)age;
        out->valid = false;
        if (policy->out_of_range == ZARC_ADMIT_DEGRADED) {
            out->verdict = ZARC_ADMIT_DEGRADED;
            out->value = sample->value;
            set->degraded++;
        } else {
            out->verdict = ZARC_ADMIT_UNAVAILABLE;
            out->value = 0;
            set->unavailable++;
        }
        return ZARC_OK;
    }
    out->verdict = ZARC_ADMIT_VALID;
    out->reason = ZARC_ADMIT_REASON_NONE;
    out->value = sample->value;
    out->age_ms = (uint32_t)age;
    out->valid = true;
    set->admitted++;
    return ZARC_OK;
}

enum zarc_result zarc_stream_bind(struct zarc_sample_stream *stream, uint32_t epoch,
    bool ordered)
{
    if (stream == NULL) return ZARC_INVALID;
    if (epoch == 0u) return ZARC_INVALID;
    memset(stream, 0, sizeof(*stream));
    stream->epoch = epoch;
    stream->ordered = ordered;
    return ZARC_OK;
}

enum zarc_result zarc_stream_accept(struct zarc_sample_stream *stream, uint32_t epoch,
    uint32_t sequence, enum zarc_stream_delivery *delivery)
{
    if (stream == NULL || delivery == NULL) return ZARC_INVALID;
    if (epoch == 0u) { stream->refused++; return ZARC_INVALID; }
    /* A newer producer epoch is a restart, and its sequence starts over. */
    if (epoch != stream->epoch) {
        if (epoch < stream->epoch) {
            stream->refused++;
            *delivery = ZARC_STREAM_LOST_EPOCH;
            return ZARC_OK;
        }
        stream->epoch = epoch;
        stream->last_sequence = sequence;
        stream->restarts++;
        stream->accepted++;
        stream->seen = true;
        *delivery = ZARC_STREAM_RESTART;
        return ZARC_OK;
    }
    if (!stream->seen) {
        stream->last_sequence = sequence;
        stream->accepted++;
        stream->seen = true;
        *delivery = ZARC_STREAM_NEW;
        return ZARC_OK;
    }
    if (sequence == stream->last_sequence) {
        stream->duplicates++;
        *delivery = ZARC_STREAM_DUPLICATE;
        return ZARC_OK;
    }
    /* An unordered profile makes no ordering claim, so a differing sequence is
     * simply a different sample rather than a reordering. */
    if (!stream->ordered) {
        stream->last_sequence = sequence;
        stream->accepted++;
        *delivery = ZARC_STREAM_NEW;
        return ZARC_OK;
    }
    if (sequence > stream->last_sequence) {
        stream->last_sequence = sequence;
        stream->accepted++;
        *delivery = ZARC_STREAM_NEW;
        return ZARC_OK;
    }
    /* Below the last sequence: a wrap if the distance is more than half the
     * space, a genuine out-of-order sample otherwise. */
    if ((uint32_t)(stream->last_sequence - sequence) > ZARC_ADMISSION_SEQUENCE_HALF) {
        stream->last_sequence = sequence;
        stream->accepted++;
        stream->wraps++;
        *delivery = ZARC_STREAM_WRAP;
        return ZARC_OK;
    }
    stream->out_of_order++;
    *delivery = ZARC_STREAM_OUT_OF_ORDER;
    return ZARC_OK;
}
