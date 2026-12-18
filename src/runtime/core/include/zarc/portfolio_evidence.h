/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_PORTFOLIO_EVIDENCE_H
#define ZARC_PORTFOLIO_EVIDENCE_H
#include "zarc/core.h"

/* Single-owner, no I/O. IDs identify externally retained immutable records.
 * These are measured/reviewed outcomes, not product qualification. */
enum zarc_portfolio_verdict { ZARC_PORT_OPEN, ZARC_PORT_MET, ZARC_PORT_MISSED };
enum zarc_pilot_task { ZARC_PILOT_BUILD, ZARC_PILOT_PORT, ZARC_PILOT_DIAGNOSIS,
    ZARC_PILOT_REVERIFY, ZARC_PILOT_TASK_COUNT };
struct zarc_pilot_plan {
    uint32_t pilot,participant,environment,configuration,task_model,
        staffing_model,workload,assurance_scope,protocol;
    uint64_t evidence;
};
struct zarc_pilot_measure {
    uint64_t elapsed_ms,person_ms,manual_steps,attempts,failures;
    bool started,successful,closed;
};
struct zarc_pilot {
    struct zarc_pilot_plan plan;
    struct zarc_pilot_measure tasks[ZARC_PILOT_TASK_COUNT];
    uint64_t last_ms,begin_ms;
    enum zarc_pilot_task active;
    bool bound,running;
};
static inline enum zarc_result zarc_pilot_bind(struct zarc_pilot *p,
    const struct zarc_pilot_plan *plan,bool independently_admitted)
{
    if (!p || !plan || !plan->pilot || !plan->participant || !plan->environment ||
        !plan->configuration || !plan->task_model || !plan->staffing_model ||
        !plan->workload || !plan->assurance_scope || !plan->protocol || !plan->evidence)
        return ZARC_INVALID;
    if (!independently_admitted) return ZARC_DENIED;
    if (p->bound) return ZARC_CONFLICT;
    p->plan=*plan; p->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_pilot_begin(struct zarc_pilot *p,
    enum zarc_pilot_task task,uint64_t now)
{
    if (!p || !p->bound || (unsigned)task>=ZARC_PILOT_TASK_COUNT || now<p->last_ms)
        return ZARC_INVALID;
    if (p->running || p->tasks[task].started) return ZARC_CONFLICT;
    p->active=task; p->begin_ms=p->last_ms=now; p->running=true;
    p->tasks[task].started=true; return ZARC_OK;
}
/* Record one completed attempt, with independently recorded aggregate
 * person-time and manual actions. Do not infer labor from wall time. Failed
 * attempts remain in the total through the first successful result. */
static inline enum zarc_result zarc_pilot_attempt(struct zarc_pilot *p,
    uint64_t now,uint64_t person_ms,uint64_t manual_steps,bool success,bool final)
{
    if (!p || !p->bound || !p->running || now<p->last_ms) return ZARC_INVALID;
    struct zarc_pilot_measure *m=&p->tasks[p->active];
    if (m->attempts==UINT64_MAX || (!success && m->failures==UINT64_MAX) ||
        person_ms>UINT64_MAX-m->person_ms || manual_steps>UINT64_MAX-m->manual_steps)
        return ZARC_FULL;
    ++m->attempts; if (!success) ++m->failures;
    m->person_ms+=person_ms; m->manual_steps+=manual_steps;
    m->elapsed_ms=now-p->begin_ms; p->last_ms=now;
    if (success || final) { m->successful=success; m->closed=true; p->running=false; }
    return ZARC_OK;
}
/* ADOPT-081: proposed first-build target, not a universal admission limit. */
static inline enum zarc_portfolio_verdict zarc_pilot_first_build(const struct zarc_pilot *p)
{
    if (!p || !p->bound || !p->tasks[ZARC_PILOT_BUILD].closed) return ZARC_PORT_OPEN;
    const struct zarc_pilot_measure *m=&p->tasks[ZARC_PILOT_BUILD];
    return m->successful && m->elapsed_ms<=UINT64_C(1800000)?ZARC_PORT_MET:ZARC_PORT_MISSED;
}
struct zarc_pilot_comparison {
    enum zarc_portfolio_verdict verdict;
    uint64_t candidate_person_ms,baseline_person_ms,candidate_steps,baseline_steps;
    bool comparable;
};
/* TEC-009 / VER-017: compare only an externally approved equivalent
 * protocol. Different participant/config identities remain retained. */
static inline struct zarc_pilot_comparison zarc_pilot_compare_port(
    const struct zarc_pilot *p,const struct zarc_pilot *baseline,bool equivalence_approved)
{
    struct zarc_pilot_comparison r={ZARC_PORT_OPEN,0,0,0,0,false};
    if (!p || !baseline || !p->bound || !baseline->bound || !equivalence_approved ||
        p->plan.pilot==baseline->plan.pilot || p->plan.protocol!=baseline->plan.protocol ||
        p->plan.task_model!=baseline->plan.task_model ||
        p->plan.staffing_model!=baseline->plan.staffing_model ||
        p->plan.workload!=baseline->plan.workload || p->plan.assurance_scope!=baseline->plan.assurance_scope)
        return r;
    const struct zarc_pilot_measure *a=&p->tasks[ZARC_PILOT_PORT],*b=&baseline->tasks[ZARC_PILOT_PORT];
    if (!a->closed || !b->closed || !b->successful || !b->person_ms) return r;
    r.comparable=true; r.candidate_person_ms=a->person_ms; r.baseline_person_ms=b->person_ms;
    r.candidate_steps=a->manual_steps; r.baseline_steps=b->manual_steps;
    r.verdict=a->successful && a->person_ms<b->person_ms?ZARC_PORT_MET:ZARC_PORT_MISSED;
    return r;
}

/* OUT-001: independent review of owned capability justification.
 * Three alternative classes must each have an externally retained review.
 * A suitable alternative prevents an owned-gap recommendation. */
enum zarc_alternative_kind { ZARC_ALT_NATIVE, ZARC_ALT_UPSTREAM, ZARC_ALT_EXTERNAL,
    ZARC_ALT_COUNT };
enum zarc_alternative_result { ZARC_ALT_UNREVIEWED, ZARC_ALT_ADEQUATE, ZARC_ALT_GAP };
struct zarc_alternative_review {
    uint64_t evidence;
    enum zarc_alternative_result result;
};
struct zarc_ownership_review {
    uint32_t capability,need,profile,configuration,owner,reviewer,exit_path,benefit_metric;
    uint64_t legal_technical_review,benefit_evidence,independent_review;
    struct zarc_alternative_review alternatives[ZARC_ALT_COUNT];
};
static inline enum zarc_portfolio_verdict zarc_ownership_justified(
    const struct zarc_ownership_review *r,bool independence_verified)
{
    if (!r || !r->capability || !r->need || !r->profile || !r->configuration ||
        !r->owner || !r->reviewer || r->owner==r->reviewer || !r->exit_path ||
        !r->legal_technical_review || !r->independent_review || !independence_verified)
        return ZARC_PORT_OPEN;
    bool incomplete=false;
    for (unsigned i=0;i<ZARC_ALT_COUNT;++i) {
        const struct zarc_alternative_review *a=&r->alternatives[i];
        if (a->evidence && a->result==ZARC_ALT_ADEQUATE) return ZARC_PORT_MISSED;
        if (!a->evidence || a->result!=ZARC_ALT_GAP) incomplete=true;
    }
    return incomplete || !r->benefit_metric || !r->benefit_evidence?
        ZARC_PORT_OPEN:ZARC_PORT_MET;
}

/* OUT-004: per-function/mode observation reconciliation. Caller supplies
 * approved per-mode bounds and actual independently measured raw quantities.
 * A virtual observation cannot satisfy a physical measurement obligation.
 * Enumerator names carry the ZARC_MODE_CASE_ prefix so this enum can share a
 * translation unit with zarc/vehicle_mode.h, whose zarc_vehicle_mode reserves
 * ZARC_MODE_NORMAL with a different value (MD-D1-F2). Values 0..5 are
 * unchanged; only the source identifiers were qualified. */
enum zarc_mode_case { ZARC_MODE_CASE_NORMAL, ZARC_MODE_CASE_HOST_LOSS,
    ZARC_MODE_CASE_RESTART, ZARC_MODE_CASE_OVERLOAD, ZARC_MODE_CASE_POWER,
    ZARC_MODE_CASE_COUNT };
_Static_assert(ZARC_MODE_CASE_NORMAL == 0 && ZARC_MODE_CASE_HOST_LOSS == 1 &&
    ZARC_MODE_CASE_RESTART == 2 && ZARC_MODE_CASE_OVERLOAD == 3 &&
    ZARC_MODE_CASE_POWER == 4 && ZARC_MODE_CASE_COUNT == 5,
    "zarc_mode_case wire values are frozen; rename only, never renumber");
#define ZARC_MODE_CASE_MASK ((1u<<ZARC_MODE_CASE_COUNT)-1u)
struct zarc_mode_budget {
    uint64_t max_latency_us,max_ram_bytes,max_energy_uj;
    bool autonomous_required;
};
struct zarc_mode_plan {
    uint32_t target,configuration,function,mode,required;
    uint64_t allocation_evidence;
    struct zarc_mode_budget budget[ZARC_MODE_CASE_COUNT];
};
struct zarc_mode_sample {
    uint32_t target,configuration,function,mode;
    enum zarc_mode_case scenario;
    uint64_t latency_us,ram_bytes,energy_uj,evidence;
    bool physical,measurements_valid,function_ok,autonomous;
};
struct zarc_mode_campaign {
    struct zarc_mode_plan plan;
    struct zarc_mode_sample samples[ZARC_MODE_CASE_COUNT];
    uint32_t observed,missed,physical_valid;
    bool bound;
};
static inline enum zarc_result zarc_mode_bind(struct zarc_mode_campaign *c,
    const struct zarc_mode_plan *p,bool approved)
{
    if (!c || !p || !p->target || !p->configuration || !p->function || !p->mode ||
        !p->allocation_evidence || !p->required || (p->required&~ZARC_MODE_CASE_MASK))
        return ZARC_INVALID;
    if (!approved) return ZARC_DENIED;
    if (c->bound) return ZARC_CONFLICT;
    for (unsigned i=0;i<ZARC_MODE_CASE_COUNT;++i)
        if ((p->required&(1u<<i)) && (!p->budget[i].max_latency_us ||
            !p->budget[i].max_ram_bytes || !p->budget[i].max_energy_uj)) return ZARC_INVALID;
    c->plan=*p; c->bound=true; return ZARC_OK;
}
static inline enum zarc_result zarc_mode_observe(struct zarc_mode_campaign *c,
    const struct zarc_mode_sample *s)
{
    if (!c || !c->bound || !s || !s->evidence || (unsigned)s->scenario>=ZARC_MODE_CASE_COUNT)
        return ZARC_INVALID;
    const struct zarc_mode_plan *p=&c->plan;
    const uint32_t bit=1u<<s->scenario;
    if (s->target!=p->target || s->configuration!=p->configuration ||
        s->function!=p->function || s->mode!=p->mode || !(p->required&bit)) return ZARC_DENIED;
    if (c->observed&bit) return ZARC_CONFLICT;
    c->samples[s->scenario]=*s; c->observed|=bit;
    const struct zarc_mode_budget *b=&p->budget[s->scenario];
    if (s->physical && s->measurements_valid) c->physical_valid|=bit;
    if (s->measurements_valid && (!s->function_ok || s->latency_us>b->max_latency_us ||
        s->ram_bytes>b->max_ram_bytes || s->energy_uj>b->max_energy_uj ||
        (b->autonomous_required && !s->autonomous))) c->missed|=bit;
    return ZARC_OK;
}
static inline enum zarc_portfolio_verdict zarc_mode_result(const struct zarc_mode_campaign *c)
{
    if (!c || !c->bound) return ZARC_PORT_OPEN;
    if (c->missed) return ZARC_PORT_MISSED;
    return (c->physical_valid&c->plan.required)==c->plan.required?ZARC_PORT_MET:ZARC_PORT_OPEN;
}
#endif
