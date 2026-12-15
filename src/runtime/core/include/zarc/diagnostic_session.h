/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DIAGNOSTIC_SESSION_H
#define ZARC_DIAGNOSTIC_SESSION_H
#include "zarc/diagnostic_readonly.h"

/* WP-16 selected local diagnostic lifecycle. Only the existing read-only
 * journal operations are admitted. The transport owner supplies the trusted
 * principal and monotonic clock, never a request payload. No remote listener,
 * credential mechanism, programming, reset or actuator service. */
struct zarc_local_diag_session {
    uint32_t epoch, principal, clock_ms, deadline_ms, remaining;
    bool active;
};

/* Zero-initialize before first open. A closed or expired epoch cannot be
 * reopened. No automatic extension of the admitted lifetime or budget. */
static inline enum zarc_result zarc_local_diag_open(struct zarc_local_diag_session *s,
    uint32_t epoch,uint32_t principal,uint32_t now,uint32_t lifetime,
    uint32_t budget,bool authorized)
{
    if (!s || !epoch || !principal || !lifetime || !budget ||
        budget>1024u || lifetime>UINT32_MAX-now) return ZARC_INVALID;
    if (!authorized) return ZARC_DENIED;
    if (s->active || epoch<=s->epoch || now<s->clock_ms) return ZARC_CONFLICT;
    *s=(struct zarc_local_diag_session){.epoch=epoch,.principal=principal,
        .clock_ms=now,.deadline_ms=now+lifetime,.remaining=budget,.active=true};
    return ZARC_OK;
}

static inline void zarc_local_diag_close(struct zarc_local_diag_session *s)
{
    if (s) { s->active=false; s->remaining=0; }
}

/* No output on lifecycle refusal; a protocol negative response is an
 * admitted exchange, consumes the same bounded budget, and never mutates
 * the journal medium. Failed reads may latch journal unavailability.
 * Calls are serialized by the existing journal owner. */
static inline enum zarc_result zarc_local_diag_exchange(struct zarc_local_diag_session *s,
    struct zarc_diag_journal *j,uint32_t epoch,uint32_t principal,uint32_t now,
    bool authorized,const uint8_t *request,size_t size,uint8_t *out,size_t capacity,
    size_t *written)
{
    if (!s || !request || !size || size>65u || !out ||
        capacity<ZARC_P01_DIAG_RESPONSE_MAX || !written) return ZARC_INVALID;
    if (!authorized || epoch!=s->epoch || principal!=s->principal) return ZARC_DENIED;
    if (!s->active) return ZARC_UNAVAILABLE;
    if (now<s->clock_ms) {
        zarc_local_diag_close(s);
        return ZARC_CONFLICT;
    }
    s->clock_ms=now;
    if (now>=s->deadline_ms || !s->remaining) {
        zarc_local_diag_close(s);
        return ZARC_EXPIRED;
    }
    --s->remaining;
    const size_t n=zarc_diag_readonly_exchange(j,true,request,size,out,capacity);
    if (!s->remaining) zarc_local_diag_close(s);
    if (!n) return ZARC_UNAVAILABLE;
    *written=n;
    return ZARC_OK;
}
#endif
