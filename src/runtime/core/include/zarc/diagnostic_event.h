/* SPDX-License-Identifier: MIT */
#ifndef ZARC_DIAGNOSTIC_EVENT_H
#define ZARC_DIAGNOSTIC_EVENT_H
#include "zarc/core.h"

/* Single-owner candidate. The product integrator supplies a reviewed immutable
 * policy, a durable independent evidence sink and a serialized clock. No
 * approval or target persistence is inferred by this header.
 *
 * Initial state: every zarc_diag_event and every zarc_diag_history value must be
 * zero-initialized before it is first passed to this interface. An all-zero
 * object means "no observation yet"; sample, save, restore and recover all rely
 * on that meaning, and a partially initialized event is not supported. */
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
    uint32_t last_ms, frame_ms, frame_epoch;
    int32_t frame;
    bool seen, stored, counted, episode_stored, saturated, evidence_failed;
    bool enabled, storage;
    struct zarc_diag_policy bound_policy;
    bool policy_bound;
};
typedef bool (*zarc_diag_evidence)(void *, uint16_t, uint32_t,
                                   enum zarc_diag_quality, bool, bool, int32_t);
static inline bool zarc_diag_policy_valid(const struct zarc_diag_policy *p)
{
    return p && p->code && p->fail_samples && p->pass_samples &&
           p->aging_samples && p->stale_ms;
}
static inline bool zarc_diag_policy_equal(const struct zarc_diag_policy *a,
                                          const struct zarc_diag_policy *b)
{
    return a->code == b->code && a->fail_samples == b->fail_samples &&
           a->pass_samples == b->pass_samples && a->aging_samples == b->aging_samples &&
           a->stale_ms == b->stale_ms && a->count_without_storage == b->count_without_storage;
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
 * measured quality is preserved even if qualification or storage is disabled.
 * After a sink failure, in-memory history is incomplete evidence even if
 * later samples succeed; evidence_failed remains latched. Preserve it for
 * disposition and create a fresh event only under an approved owner reset. */
 *
 * Clock lifecycle: now is a single 32-bit millisecond counter that must
 * increase strictly between consecutive samples. This interface never wraps a
 * counter in place. A counter rollover or a boot restart is a discontinuity:
 * the owner must persist history with zarc_diag_save_history, then restore it
 * into a freshly zero-initialized event driven by the new serialized clock.
 * Feeding a wrapped counter would alias old and new evidence and is refused. */
static inline enum zarc_result zarc_diag_sample(
    struct zarc_diag_event *e, const struct zarc_diag_policy *p,
    uint32_t now, enum zarc_diag_quality quality, bool enabled, bool storage,
    int32_t measurement, zarc_diag_evidence sink, void *ctx)
{
    if (!e || !zarc_diag_policy_valid(p) || !sink ||
        (quality != ZARC_DIAG_UNKNOWN && quality != ZARC_DIAG_PASS && quality != ZARC_DIAG_FAIL) ||
        (e->seen && now <= e->last_ms)) return ZARC_INVALID;
    if (e->policy_bound && !zarc_diag_policy_equal(&e->bound_policy, p))
        return ZARC_CONFLICT;
    e->bound_policy = *p;
    e->policy_bound = true;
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
                e->frame_epoch = 0; /* a new capture must reassert its trusted epoch */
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
                    e->frame_epoch = 0;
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
    return e && zarc_diag_policy_valid(p) && e->policy_bound && zarc_diag_policy_equal(&e->bound_policy, p) && e->seen && e->enabled &&
           !e->evidence_failed && e->status == ZARC_DIAG_PASSED &&
           e->measured == ZARC_DIAG_PASS && now >= e->last_ms &&
           now - e->last_ms < p->stale_ms;
}
/* Historical storage record: intentionally no current health, qualification
 * state, or authority. Store implementations must serialize fields explicitly,
 * authenticate the record and protect against rollback; never persist C padding.
 * The frame epoch is assigned by the trusted capture owner, not inferred from
 * a reset clock. A selected product defines the storage implementation. */
#define ZARC_DIAG_HISTORY_VERSION 2u
struct zarc_diag_history {
    uint32_t version, frame_epoch, frame_ms;
    struct zarc_diag_policy policy;
    uint16_t occurrences;
    int32_t frame;
    bool stored, saturated;
    /* True when the evidence sink or a prior record could not be trusted while
     * the recorded episode was captured. An incomplete record is historical
     * only: it must never be read back as a fully recorded episode. */
    bool incomplete;
};
typedef bool (*zarc_diag_history_write)(void *, const struct zarc_diag_history *);
typedef bool (*zarc_diag_history_read)(void *, struct zarc_diag_history *);
static inline bool zarc_diag_history_valid(const struct zarc_diag_history *h,
                                            const struct zarc_diag_policy *p)
{
    return h && zarc_diag_policy_valid(p) &&
           h->version == ZARC_DIAG_HISTORY_VERSION &&
           zarc_diag_policy_equal(&h->policy, p) &&
           (!h->saturated || h->occurrences == UINT16_MAX) &&
           (h->stored ? (h->frame_epoch && h->occurrences) :
            (!h->frame_epoch && !h->frame_ms && !h->frame));
}
/* frame_epoch tracks the source of the retained freeze frame, not the current
 * boot epoch. The owner supplies it from its trusted capture record and must
 * retain it across restarts until frame replacement. The event keeps the epoch
 * it accepted, so re-saving the same frame under a different epoch is refused
 * instead of silently re-associating the measurement with another capture. */
static inline enum zarc_result zarc_diag_save_history(
    struct zarc_diag_event *e, uint32_t frame_epoch,
    zarc_diag_history_write write, void *ctx)
{
    if (!e || !e->policy_bound || !write) return ZARC_INVALID;
    if (e->stored && !frame_epoch) return ZARC_INVALID;
    if (e->stored && e->frame_epoch && e->frame_epoch != frame_epoch)
        return ZARC_CONFLICT;
    const struct zarc_diag_history h = {
        .version=ZARC_DIAG_HISTORY_VERSION,
        .frame_epoch=e->stored ? frame_epoch : 0,
        .frame_ms=e->stored ? e->frame_ms : 0,
        .policy=e->bound_policy, .occurrences=e->occurrences,
        .frame=e->stored ? e->frame : 0,
        .stored=e->stored, .saturated=e->saturated,
        .incomplete=e->evidence_failed
    };
    if (!zarc_diag_history_valid(&h, &e->bound_policy)) return ZARC_INVALID;
    if (!write(ctx, &h)) {
        e->evidence_failed = true;
        return ZARC_UNAVAILABLE;
    }
    e->frame_epoch = e->stored ? frame_epoch : 0;
    return ZARC_OK;
}
/* Zero-initialized reset state only. The reader must establish integrity and
 * authorized freshness before returning true. No stored health is restored. */
static inline enum zarc_result zarc_diag_restore_history(
    struct zarc_diag_event *e, const struct zarc_diag_policy *p,
    zarc_diag_history_read read, void *ctx, uint32_t *frame_epoch)
{
    if (!e || !zarc_diag_policy_valid(p) || !read || !frame_epoch)
        return ZARC_INVALID;
    if (e->seen || e->policy_bound || e->evidence_failed) return ZARC_CONFLICT;
    struct zarc_diag_history h = {0};
    if (!read(ctx, &h)) {
        e->evidence_failed = true;
        return ZARC_UNAVAILABLE;
    }
    if (!zarc_diag_history_valid(&h, p)) {
        e->evidence_failed = true;
        return ZARC_INCOMPATIBLE;
    }
    /* An incomplete record restores its frame and counters, but it re-latches
     * the evidence failure so restored history is never mistaken for a fully
     * recorded episode. */
    *e = (struct zarc_diag_event){
        .bound_policy=*p, .policy_bound=true, .occurrences=h.occurrences,
        .stored=h.stored, .saturated=h.saturated, .frame_ms=h.frame_ms, .frame=h.frame,
        .frame_epoch=h.frame_epoch, .evidence_failed=h.incomplete
    };
    *frame_epoch = h.frame_epoch;
    return ZARC_OK;
}
/* Controlled recovery after a latched evidence failure, whether the failure
 * came from the sample sink, history storage or history restoration. The owner
 * must verify the replacement sink or storage provider independently; this call
 * only records that decision. The incomplete occurrence count and freeze frame
 * are discarded because their evidence chain cannot be repaired, live
 * qualification is cleared, and the policy binding is retained so a different
 * policy still conflicts. Fresh samples are required before anything is usable. */
static inline enum zarc_result zarc_diag_recover(struct zarc_diag_event *e,
                                                 bool replacement_verified)
{
    if (!e) return ZARC_INVALID;
    if (!e->evidence_failed) return ZARC_CONFLICT;
    if (!replacement_verified) return ZARC_DENIED;
    const struct zarc_diag_policy policy = e->bound_policy;
    const bool policy_bound = e->policy_bound;
    *e = (struct zarc_diag_event){.bound_policy=policy, .policy_bound=policy_bound};
    return ZARC_OK;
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
