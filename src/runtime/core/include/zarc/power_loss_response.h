/* SPDX-License-Identifier: MIT */
#ifndef ZARC_POWER_LOSS_RESPONSE_H
#define ZARC_POWER_LOSS_RESPONSE_H
#include "zarc/core.h"

/* Candidate single-owner benign lab response. The selected product allocates
 * one bounded operation and a conservative hold-up window. The trusted local
 * notification and clock provider must share the same epoch and timebase.
 * This module neither switches power nor guarantees hardware survival.
 * A synchronous callback must return; observed duration is not a WCET proof. */
enum zarc_power_loss_action { ZARC_POWER_LOSS_PERSIST, ZARC_POWER_LOSS_QUIESCE };
struct zarc_power_loss_policy {
    uint32_t epoch, minimum_hold_up_ms, work_budget_ms;
    enum zarc_power_loss_action action;
};
struct zarc_power_loss_report {
    enum zarc_result result;
    uint32_t notified_ms, begin_ms, end_ms;
    bool attempted, callback_succeeded, timing_valid;
};
struct zarc_power_loss_response {
    struct zarc_power_loss_policy policy;
    void *context;
    uint32_t (*clock_ms)(void *);
    bool (*perform)(void *,enum zarc_power_loss_action);
    uint32_t retired_epoch;
    bool bound, consumed;
};
/* Zero initialize before first bind. Binding reads the stored state, so
 * uninitialized storage is not a supported starting point. The bound epoch is
 * the only epoch this instance will ever accept; installing a newly approved
 * policy after recovery requires the release below and a strictly greater
 * epoch, because a replayed older notification must never be accepted. */
static inline enum zarc_result zarc_power_loss_bind(
    struct zarc_power_loss_response *r,const struct zarc_power_loss_policy *p,
    bool admitted,void *context,uint32_t (*clock_ms)(void *),
    bool (*perform)(void *,enum zarc_power_loss_action))
{
    if (!r || !p || !clock_ms || !perform || !p->epoch ||
        !p->work_budget_ms || p->work_budget_ms>=p->minimum_hold_up_ms ||
        (p->action!=ZARC_POWER_LOSS_PERSIST && p->action!=ZARC_POWER_LOSS_QUIESCE))
        return ZARC_INVALID;
    if (!admitted) return ZARC_DENIED;
    if (r->bound) return ZARC_CONFLICT;
    if (p->epoch<=r->retired_epoch) return ZARC_CONFLICT;
    *r=(struct zarc_power_loss_response){.policy=*p,.context=context,
        .clock_ms=clock_ms,.perform=perform,.bound=true};
    return ZARC_OK;
}
/* Retire a completed binding so a newly approved policy can be installed.
 * Refused until the one accepted notification of the bound epoch has been
 * consumed, because an outstanding notification must still reach its
 * callback. The report belongs to the caller and must already be copied out:
 * this call retains only the retired epoch to enforce a strictly increasing
 * policy epoch. */
static inline enum zarc_result zarc_power_loss_release(struct zarc_power_loss_response *r)
{
    if (!r || !r->bound) return ZARC_INVALID;
    if (!r->consumed) return ZARC_CONFLICT;
    *r=(struct zarc_power_loss_response){.retired_epoch=r->policy.epoch};
    return ZARC_OK;
}
/* One accepted notification per bound epoch, including refusal for too little
 * time. No retries or alternate action are inferred. Missing notification
 * does not trigger a response: recovery belongs to the storage contract. */
static inline enum zarc_result zarc_power_loss_notify(
    struct zarc_power_loss_response *r,uint32_t epoch,uint32_t notified_ms,
    bool trusted,struct zarc_power_loss_report *out)
{
    if (!r || !out) return ZARC_INVALID;
    if (!r->bound || !trusted || epoch!=r->policy.epoch) return ZARC_DENIED;
    if (r->consumed) return ZARC_CONFLICT;
    r->consumed=true;
    struct zarc_power_loss_report report={.result=ZARC_UNAVAILABLE,.notified_ms=notified_ms};
    const uint32_t begin=r->clock_ms(r->context);
    report.begin_ms=report.end_ms=begin;
    if (begin<notified_ms || notified_ms>UINT32_MAX-r->policy.minimum_hold_up_ms) {
        *out=report; return report.result;
    }
    const uint32_t elapsed=begin-notified_ms;
    report.timing_valid=true;
    /* Require the full admitted work budget strictly inside the hold-up window. */
    if (elapsed>=r->policy.minimum_hold_up_ms ||
        r->policy.work_budget_ms>=r->policy.minimum_hold_up_ms-elapsed) {
        report.result=ZARC_EXPIRED; *out=report; return report.result;
    }
    report.attempted=true;
    report.callback_succeeded=r->perform(r->context,r->policy.action);
    report.end_ms=r->clock_ms(r->context);
    if (report.end_ms<begin) {
        report.timing_valid=false; report.result=ZARC_UNKNOWN;
    } else if (report.end_ms-begin>r->policy.work_budget_ms ||
               report.end_ms-notified_ms>=r->policy.minimum_hold_up_ms) {
        report.result=ZARC_UNKNOWN; /* effect may have happened; never retry */
    } else {
        report.result=report.callback_succeeded?ZARC_OK:ZARC_UNAVAILABLE;
    }
    *out=report;
    return report.result;
}
#endif
