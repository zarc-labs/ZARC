/* SPDX-License-Identifier: MIT */
#ifndef ZARC_DIAGNOSTIC_EVENT_H
#define ZARC_DIAGNOSTIC_EVENT_H
#include "zarc/core.h"

/* Single-owner candidate. The product integrator supplies a reviewed immutable
 * policy, a durable independent evidence sink and a serialized clock. No
 * approval or target persistence is inferred by this header. */
enum zarc_diag_quality { ZARC_DIAG_UNKNOWN, ZARC_DIAG_PASS, ZARC_DIAG_FAIL };
enum zarc_diag_status { ZARC_DIAG_UNQUALIFIED, ZARC_DIAG_PENDING, ZARC_DIAG_CONFIRMED, ZARC_DIAG_PASSED };
struct zarc_diag_policy {
    uint16_t code, fail_samples, pass_samples, aging_samples;
    uint32_t stale_ms;
    bool count_without_storage;
};
struct zarc_diag_event {
    enum zarc_diag_quality measured;
    enum zarc_diag_status status;
    uint16_t fails, passes, age, occurrences;
    uint32_t last_ms, frame_ms;
    int32_t frame;
    bool seen, stored, counted, episode_stored, saturated, evidence_failed;
    bool enabled, storage;
};
typedef bool (*zarc_diag_evidence)(void *, uint16_t, uint32_t,
                                   enum zarc_diag_quality, bool, bool, int32_t);
static inline bool zarc_diag_policy_valid(const struct zarc_diag_policy *p)
{
    return p && p->code && p->fail_samples && p->pass_samples &&
           p->aging_samples && p->stale_ms;
}
static inline uint16_t zarc_diag_increment(uint16_t n)
{
    return n == UINT16_MAX ? n : (uint16_t)(n + 1u);
}
static inline void zarc_diag_unqualify(struct zarc_diag_event *e)
{
    e->status = ZARC_DIAG_UNQUALIFIED;
    e->fails = e->passes = e->age = 0;
    e->counted = e->episode_stored = false;
}
/* Evidence is independent of event-memory storage. A failed sink is latched;
 * measured quality is preserved even if qualification or storage is disabled. */
static inline enum zarc_result zarc_diag_sample(
    struct zarc_diag_event *e, const struct zarc_diag_policy *p,
    uint32_t now, enum zarc_diag_quality quality, bool enabled, bool storage,
    int32_t measurement, zarc_diag_evidence sink, void *ctx)
{
    if (!e || !zarc_diag_policy_valid(p) || !sink ||
        (quality != ZARC_DIAG_UNKNOWN && quality != ZARC_DIAG_PASS && quality != ZARC_DIAG_FAIL) ||
        (e->seen && now <= e->last_ms)) return ZARC_INVALID;
    if (e->seen && now - e->last_ms >= p->stale_ms) zarc_diag_unqualify(e);
    e->seen = true;
    e->last_ms = now;
    e->measured = quality;
    e->enabled = enabled;
    e->storage = storage;
    if (!sink(ctx, p->code, now, quality, enabled, storage, measurement))
        e->evidence_failed = true;
    if (!enabled || quality == ZARC_DIAG_UNKNOWN) {
        zarc_diag_unqualify(e);
    } else if (quality == ZARC_DIAG_FAIL) {
        e->fails = zarc_diag_increment(e->fails);
        e->passes = e->age = 0;
        if (e->fails >= p->fail_samples) {
            e->status = ZARC_DIAG_CONFIRMED;
            if (!e->counted && (storage || p->count_without_storage)) {
                if (e->occurrences == UINT16_MAX) e->saturated = true;
                e->occurrences = zarc_diag_increment(e->occurrences);
                e->counted = true;
            }
            if (storage && !e->episode_stored) {
                e->stored = e->episode_stored = true;
                e->frame_ms = now;
                e->frame = measurement;
            }
        } else if (e->status != ZARC_DIAG_CONFIRMED) {
            e->status = ZARC_DIAG_PENDING;
        }
    } else {
        e->fails = 0;
        e->passes = zarc_diag_increment(e->passes);
        if (e->passes >= p->pass_samples) {
            e->status = ZARC_DIAG_PASSED;
            e->counted = e->episode_stored = false;
            if (storage && e->stored) {
                e->age = zarc_diag_increment(e->age);
                if (e->age >= p->aging_samples) {
                    e->stored = false;
                    e->frame_ms = 0;
                    e->frame = 0;
                    e->age = 0;
                }
            }
        } else if (e->status != ZARC_DIAG_CONFIRMED) {
            e->status = ZARC_DIAG_UNQUALIFIED;
        }
    }
    return e->evidence_failed ? ZARC_UNAVAILABLE : ZARC_OK;
}
static inline bool zarc_diag_available(const struct zarc_diag_event *e,
                                        const struct zarc_diag_policy *p, uint32_t now)
{
    return e && zarc_diag_policy_valid(p) && e->seen && e->enabled &&
           !e->evidence_failed && e->status == ZARC_DIAG_PASSED &&
           e->measured == ZARC_DIAG_PASS && now >= e->last_ms &&
           now - e->last_ms < p->stale_ms;
}
/* Dispatch for an allocated benign function. Each dependency must have fresh
 * qualified passing evidence. The owner supplies policy admission; this gate
 * must be on the sole invocation path and is not an actuator safety mechanism. */
struct zarc_diag_dependency {
    const struct zarc_diag_event *event;
    const struct zarc_diag_policy *policy;
};
typedef enum zarc_result (*zarc_diag_function)(void *);
static inline enum zarc_result zarc_diag_dispatch(
    bool policy_admitted, const struct zarc_diag_dependency *deps, size_t count,
    uint32_t now, zarc_diag_function function, void *ctx)
{
    if (!policy_admitted || !function || count > 32 || (count && !deps))
        return ZARC_DENIED;
    for (size_t i = 0; i < count; ++i)
        if (!zarc_diag_available(deps[i].event, deps[i].policy, now))
            return ZARC_DENIED;
    return function(ctx);
}
#endif
