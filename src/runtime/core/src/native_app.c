/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_app.h"
#include "zarc/native_diagnostic_gate.h"
#include <string.h>
static enum zarc_result reject(struct zarc_native_app *r,enum zarc_result result)
{
    if (r && r->refused!=UINT32_MAX) ++r->refused;
    return result;
}
static bool active(const struct zarc_native_app *r) { return r && r->running && !r->faulted; }
bool zarc_native_ready(const struct zarc_native_app *r)
{
    return active(r) && !r->busy && zarc_ready(&r->logical);
}
enum zarc_result zarc_native_init(struct zarc_native_app *r,uint8_t capacity,uint16_t resources,void *platform,
                                  uint32_t (*clock_ms)(void *),int (*resource)(void *,uint8_t,uint32_t))
{
    if (!r || !capacity || capacity>ZARC_MAX_SERVICES || !clock_ms || !resource) return ZARC_INVALID;
    memset(r,0,sizeof *r); r->capacity=capacity; r->allowed=resources; r->epoch=1;
    r->platform=platform; r->clock_ms=clock_ms; r->resource=resource; return ZARC_OK;
}
enum zarc_result zarc_native_attach_records(struct zarc_native_app *r,struct zarc_records *records)
{
    if (!r || !r->capacity || !records || !records->configured) return ZARC_INVALID;
    if (r->records || r->running || r->busy || r->started || r->epoch!=1 || r->faulted)
        return ZARC_CONFLICT;
    r->records=records; return ZARC_OK;
}
static void record_runtime(struct zarc_native_app *r,enum zarc_record_class kind,
    uint32_t tick,uint32_t service,uint32_t code,uint32_t value)
{
    if (r->records) (void)zarc_records_offer(r->records,kind,r->epoch,tick,service,code,value);
}
enum zarc_result zarc_native_register(struct zarc_native_app *r,const struct zarc_native_descriptor *d)
{
    if (!r || !d || !r->capacity || !d->id || !d->deadline_ms || d->dependency_count>=ZARC_MAX_SERVICES ||
        (d->resources&~r->allowed) || !d->start || !d->stop || !d->pause || !d->resume || !d->event) return ZARC_INVALID;
    if (d->abi!=ZARC_NATIVE_APP_ABI) return ZARC_INCOMPATIBLE;
    if (r->logical.admitted || r->busy) return ZARC_CONFLICT;
    struct zarc_native_observation probe={.version=1,.epoch=1};
    memcpy(probe.producer,d->producer,sizeof probe.producer);
    if (zarc_native_observation_validate(&probe)!=ZARC_OK) return ZARC_INVALID;
    for (uint8_t i=0;i<r->count;++i)
        if (r->app[i].id==d->id || !strcmp(r->app[i].producer,d->producer) || (r->app[i].resources&d->resources)) return ZARC_CONFLICT;
    for (uint8_t i=0;i<d->dependency_count;++i) {
        if (!d->dependencies[i] || d->dependencies[i]==d->id) return ZARC_INVALID;
        for (uint8_t j=0;j<i;++j) if (d->dependencies[j]==d->dependencies[i]) return ZARC_INVALID;
    }
    if (r->count==r->capacity) return ZARC_FULL;
    r->app[r->count++]=*d; return ZARC_OK;
}
enum zarc_result zarc_native_route_add(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource)
{
    if (!r || resource>=ZARC_MAX_RESOURCES) return ZARC_INVALID;
    if (r->logical.admitted || r->busy) return ZARC_CONFLICT;
    const int s=zarc_native_app_find(r,source);
    if (s<0 || zarc_native_app_find(r,destination)<0 || !(r->app[s].resources&(1u<<resource))) return ZARC_DENIED;
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) return ZARC_CONFLICT;
    if (r->route_count==ZARC_NATIVE_ROUTES) return ZARC_FULL;
    r->routes[r->route_count++]=(struct zarc_native_route){source,destination,resource}; return ZARC_OK;
}
enum zarc_result zarc_native_compose(struct zarc_native_app *r)
{
    if (!r || !r->count) return ZARC_INVALID;
    if (r->logical.admitted || r->busy) return ZARC_CONFLICT;
    struct zarc_service services[ZARC_MAX_SERVICES]={0};
    for (uint8_t i=0;i<r->count;++i) {
        services[i].resources=r->app[i].resources; services[i].mandatory=r->app[i].mandatory;
        for (uint8_t j=0;j<r->app[i].dependency_count;++j) {
            int dep=zarc_native_app_find(r,r->app[i].dependencies[j]); if (dep<0) return ZARC_INVALID;
            services[i].dependencies|=(uint16_t)(1u<<dep);
        }
    }
    enum zarc_result result=zarc_compose(&r->logical,services,r->count);
    if (result!=ZARC_OK) return result;
    uint16_t done=0;
    for (uint8_t n=0;n<r->count;++n) {
        int chosen=-1;
        for (uint8_t i=0;i<r->count;++i)
            if (!(done&(1u<<i)) && !(services[i].dependencies&~done) &&
                (chosen<0 || r->app[i].id<r->app[chosen].id)) chosen=i;
        if (chosen<0) { memset(&r->logical,0,sizeof r->logical); return ZARC_CONFLICT; }
        r->order[n]=(uint8_t)chosen; done|=(uint16_t)(1u<<chosen);
    }
    return ZARC_OK;
}
enum zarc_result zarc_native_discover(const struct zarc_native_app *r,uint32_t id,uint32_t abi,enum zarc_state *state)
{
    int i=zarc_native_app_find(r,id); if (i<0 || !state) return ZARC_UNAVAILABLE;
    if (r->app[i].abi!=abi) return ZARC_INCOMPATIBLE;
    *state=r->faulted?ZARC_FAULT:r->logical.admitted?r->logical.services[i].state:ZARC_STOPPED; return ZARC_OK;
}
struct lifecycle {
    const struct zarc_native_lifecycle_policy *policy;
    struct zarc_native_transition_report *report;
};
static const struct zarc_native_transition_limits *limits_for(
    const struct zarc_native_transition_limits *limits,size_t count,uint32_t id)
{
    for (size_t i=0;i<count;++i)
        if (limits[i].id==id) return &limits[i];
    return NULL;
}
static bool valid_policy(const struct zarc_native_app *r,const struct zarc_native_lifecycle_policy *p)
{
    if (!r || !r->logical.admitted || !p || !p->limits || p->count!=r->count ||
        (p->fault_policy!=ZARC_NATIVE_FAIL_STOP && p->fault_policy!=ZARC_NATIVE_CONTAIN_DEPENDENTS)) return false;
    for (uint8_t i=0;i<r->count;++i) {
        const struct zarc_native_transition_limits *l=limits_for(p->limits,p->count,r->app[i].id);
        if (!l || !l->start_ms || !l->stop_ms || !l->pause_ms || !l->resume_ms) return false;
    }
    return true;
}
enum zarc_result zarc_native_bind_lifecycle_policy(struct zarc_native_app *r,
    const struct zarc_native_lifecycle_policy *p)
{
    if (!valid_policy(r,p)) return ZARC_INVALID;
    if (r->busy || r->running || r->started || r->faulted || r->lifecycle_policy_bound)
        return ZARC_CONFLICT;
    for (uint8_t i=0;i<r->count;++i)
        r->bound_lifecycle_limits[i]=*limits_for(p->limits,p->count,r->app[i].id);
    r->bound_lifecycle_fault_policy=p->fault_policy;
    r->lifecycle_policy_bound=true;
    return ZARC_OK;
}
static bool matches_bound_policy(const struct zarc_native_app *r,
    const struct zarc_native_lifecycle_policy *p)
{
    if (p->fault_policy!=r->bound_lifecycle_fault_policy) return false;
    for (uint8_t i=0;i<r->count;++i) {
        const struct zarc_native_transition_limits *bound=&r->bound_lifecycle_limits[i];
        const struct zarc_native_transition_limits *limit=limits_for(p->limits,p->count,bound->id);
        if (bound->start_ms!=limit->start_ms || bound->stop_ms!=limit->stop_ms ||
            bound->pause_ms!=limit->pause_ms || bound->resume_ms!=limit->resume_ms) return false;
    }
    return true;
}
static enum zarc_result transition(struct zarc_native_app *r,uint8_t i,enum zarc_native_transition_kind kind,
                                   struct lifecycle *c,bool *completed)
{
    struct zarc_native_descriptor *d=&r->app[i];
    int (*fn)(void *)=kind==ZARC_NATIVE_START?d->start:kind==ZARC_NATIVE_STOP?d->stop:
                     kind==ZARC_NATIVE_PAUSE?d->pause:d->resume;
    if (!c) { *completed=fn(d->context)==0; return *completed?ZARC_OK:ZARC_UNAVAILABLE; }
    const struct zarc_native_transition_limits *l=limits_for(c->report->limits,c->report->policy_count,d->id);
    uint32_t limit=kind==ZARC_NATIVE_START?l->start_ms:kind==ZARC_NATIVE_STOP?l->stop_ms:
                   kind==ZARC_NATIVE_PAUSE?l->pause_ms:l->resume_ms;
    uint32_t begin=r->clock_ms(r->platform);
    *completed=fn(d->context)==0;
    uint32_t end=r->clock_ms(r->platform);
    bool timing_valid=end>=begin &&
        (!r->lifecycle_clock_seen || begin>=r->lifecycle_clock_high_water);
    /* Keep the high-water across checked lifecycle operations, even when
     * cleanup must proceed after a clock failure. Never lower it on refusal. */
    if (!r->lifecycle_clock_seen || begin>r->lifecycle_clock_high_water)
        r->lifecycle_clock_high_water=begin;
    if (end>r->lifecycle_clock_high_water) r->lifecycle_clock_high_water=end;
    r->lifecycle_clock_seen=true;
    enum zarc_result result=!timing_valid?ZARC_INVALID:!*completed?ZARC_UNAVAILABLE:
                            end-begin>limit?ZARC_EXPIRED:ZARC_OK;
    struct zarc_native_transition_report *report=c->report;
    if (report->count<ZARC_NATIVE_TRANSITION_RECORDS) {
        report->records[report->count++]=(struct zarc_native_transition_record){
            d->id,begin,end,limit,kind,result,*completed,timing_valid};
    } else if (report->omitted!=UINT32_MAX) ++report->omitted;
    record_runtime(r,result==ZARC_OK?ZARC_RECORD_LOG:ZARC_RECORD_FAULT,end,d->id,(uint32_t)kind,(uint32_t)result);
    return result;
}
/* A lifecycle boundary revokes live diagnostic qualification even when the
 * controller epoch does not change. Historical memory and sticky evidence
 * failure remain untouched. Only the serialized owner invokes this helper. */
static void diagnostic_invalidate(struct zarc_native_diagnostic_gate *g)
{
    if (!g || !g->bound || g->count>ZARC_NATIVE_DIAG_EVENTS) return;
    for (size_t j=0;j<g->count;++j) {
        struct zarc_diag_event *e=&g->events[j];
        zarc_diag_unqualify(e);
        e->seen=false; e->enabled=false; e->storage=false;
        e->measured=ZARC_DIAG_UNKNOWN; e->last_ms=0;
    }
    g->epoch=0;
}
static bool stop_mask(struct zarc_native_app *r,uint16_t mask,struct lifecycle *c)
{
    bool ok=true;
    for (uint8_t n=r->count;n>0;--n) {
        uint8_t i=r->order[n-1]; uint16_t bit=(uint16_t)(1u<<i);
        if (mask&bit) diagnostic_invalidate(r->diagnostic[i]);
        if ((mask&r->started)&bit) {
            bool blocked=false;
            for (uint8_t j=0;j<r->count;++j)
                if ((r->started&(1u<<j)) && (r->logical.services[j].dependencies&bit)) blocked=true;
            if (blocked) {
                ok=false; r->logical.services[i].hardware_ready=false;
                if (c && c->report->blocked_count<ZARC_MAX_SERVICES)
                    c->report->blocked_cleanup[c->report->blocked_count++]=r->app[i].id;
                continue;
            }
            bool completed=false;
            if (transition(r,i,ZARC_NATIVE_STOP,c,&completed)!=ZARC_OK) ok=false;
            /* Late successful cleanup is not a timely transition, but must not
             * be retried as if the resource were still owned. */
            if (completed) r->started&=(uint16_t)~bit;
        }
        if (mask&bit) r->logical.services[i].hardware_ready=false;
    }
    return ok;
}
static bool stop_all(struct zarc_native_app *r,struct lifecycle *c)
{
    bool ok=stop_mask(r,UINT16_MAX,c);
    zarc_stop(&r->logical); r->running=false; r->active=0; return ok;
}
/* A failed cleanup is retained for an explicit later stop. Escalation
 * releases other independent services but never retries an attempted closure. */
static enum zarc_result fail_remaining(struct zarc_native_app *r,struct lifecycle *c,uint16_t attempted)
{
    r->faulted=true;
    (void)stop_mask(r,(uint16_t)~attempted,c);
    zarc_stop(&r->logical); r->running=false; r->active=0; r->busy=false;
    return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result fail(struct zarc_native_app *r,struct lifecycle *c)
{
    return fail_remaining(r,c,0);
}
static enum zarc_result contain(struct zarc_native_app *r,uint8_t failed,struct lifecycle *c)
{
    if (!c || c->report->fault_policy!=ZARC_NATIVE_CONTAIN_DEPENDENTS) return fail(r,c);
    uint16_t mask=(uint16_t)(1u<<failed);
    for (uint8_t pass=0;pass<r->count;++pass)
        for (uint8_t i=0;i<r->count;++i)
            if (r->logical.services[i].dependencies&mask) mask|=(uint16_t)(1u<<i);
    /* Revoke logical authority before calling any cleanup callback, including
     * quiescent dependents. Independent running services are left unchanged. */
    r->active=0;
    for (uint8_t i=0;i<r->count;++i)
        if (mask&(1u<<i)) {
            r->logical.services[i].state=ZARC_FAULT;
            r->logical.services[i].hardware_ready=false;
        }
    if (!stop_mask(r,mask,c)) return fail_remaining(r,c,mask);
    r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
static bool startup_in_time(struct zarc_native_app *r,uint32_t begin,uint32_t *previous,uint32_t budget,struct lifecycle *c)
{
    if (!budget) return true;
    const uint32_t now=r->clock_ms(r->platform);
    enum zarc_result result=now<*previous?ZARC_INVALID:now-begin>budget?ZARC_EXPIRED:ZARC_OK;
    if (c) {
        c->report->startup_window_sampled=true;
        c->report->startup_window_result=result;
        if (now>=begin) c->report->startup_elapsed_ms=now-begin;
    }
    if (result!=ZARC_OK) return false;
    *previous=now; return true;
}
static enum zarc_result start_internal(struct zarc_native_app *r,struct lifecycle *c,uint32_t window)
{
    if (r && r->lifecycle_policy_bound && !c) return ZARC_CONFLICT;
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy || r->running || r->faulted || r->started || r->epoch==UINT32_MAX) return ZARC_CONFLICT;
    r->busy=true;
    if (c) c->report->startup_window_ms=window;
    const uint32_t begin=window?r->clock_ms(r->platform):0;
    uint32_t previous=begin;
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n]; uint16_t bit=(uint16_t)(1u<<i);
        struct zarc_service *s=&r->logical.services[i]; s->hardware_ready=false;
        if (s->dependencies&~r->started) continue;
        if (!startup_in_time(r,begin,&previous,window,c)) return fail(r,c);
        r->started|=bit;
        bool completed=false;
        enum zarc_result started=transition(r,i,ZARC_NATIVE_START,c,&completed);
        if (!startup_in_time(r,begin,&previous,window,c)) return fail(r,c);
        if (started!=ZARC_OK) {
            /* Mandatory or invalid-clock startup failure is rolled back once,
             * in dependency order. A failed cleanup stays owned for retry. */
            if (started==ZARC_INVALID || s->mandatory) return fail(r,c);
            enum zarc_result cleanup=transition(r,i,ZARC_NATIVE_STOP,c,&completed);
            if (completed) r->started&=(uint16_t)~bit;
            if (cleanup!=ZARC_OK) return fail_remaining(r,c,bit);
            if (!startup_in_time(r,begin,&previous,window,c)) return fail(r,c);
        } else s->hardware_ready=true;
    }
    if (zarc_start(&r->logical)!=ZARC_OK || !startup_in_time(r,begin,&previous,window,c)) return fail(r,c);
    r->running=true; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_start(struct zarc_native_app *r) { return start_internal(r,NULL,0); }
enum zarc_result zarc_native_start_timed(struct zarc_native_app *r,uint32_t startup_window_ms)
{
    if (!startup_window_ms) return ZARC_INVALID;
    return start_internal(r,NULL,startup_window_ms);
}
static enum zarc_result stop_internal(struct zarc_native_app *r,struct lifecycle *c)
{
    if (r && r->lifecycle_policy_bound && !c) return ZARC_CONFLICT;
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    r->busy=true;
    if (!stop_all(r,c) || r->epoch==UINT32_MAX) { r->faulted=true; r->busy=false; return ZARC_UNAVAILABLE; }
    ++r->epoch; memset(r->generation,0,sizeof r->generation); r->faulted=false; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_stop(struct zarc_native_app *r) { return stop_internal(r,NULL); }
static enum zarc_result change(struct zarc_native_app *r,uint32_t id,bool pause,struct lifecycle *c)
{
    if (r && r->lifecycle_policy_bound && !c) return ZARC_CONFLICT;
    if (!active(r)) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    int i=zarc_native_app_find(r,id); if (i<0) return ZARC_INVALID;
    /* A single owner serializes transitions. Validate the logical change,
     * but retain the preceding state until the callback has completed. */
    const enum zarc_state previous=r->logical.services[i].state;
    enum zarc_result result=pause?zarc_quiesce(&r->logical,(uint8_t)i):zarc_resume(&r->logical,(uint8_t)i);
    if (result!=ZARC_OK) return result;
    const enum zarc_state next=r->logical.services[i].state;
    r->logical.services[i].state=previous;
    diagnostic_invalidate(r->diagnostic[i]);
    r->busy=true;
    bool completed=false;
    result=transition(r,(uint8_t)i,pause?ZARC_NATIVE_PAUSE:ZARC_NATIVE_RESUME,c,&completed);
    if (result==ZARC_INVALID) return fail(r,c); /* shared clock invalid */
    if (result!=ZARC_OK) return contain(r,(uint8_t)i,c);
    r->logical.services[i].state=next;
    r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_pause(struct zarc_native_app *r,uint32_t id) { return change(r,id,true,NULL); }
enum zarc_result zarc_native_resume(struct zarc_native_app *r,uint32_t id) { return change(r,id,false,NULL); }
static enum zarc_result prepare(struct zarc_native_app *r,struct lifecycle *c)
{
    if (!c->report || !valid_policy(r,c->policy)) return ZARC_INVALID;
    if (r->busy || (r->lifecycle_policy_bound && !matches_bound_policy(r,c->policy)))
        return ZARC_CONFLICT;
    const size_t count=c->policy->count;
    const enum zarc_native_fault_policy fault_policy=c->policy->fault_policy;
    struct zarc_native_transition_limits limits[ZARC_MAX_SERVICES];
    for (size_t i=0;i<count;++i) {
        const struct zarc_native_transition_limits limit=c->policy->limits[i];
        size_t position=i;
        while (position && limits[position-1].id>limit.id) {
            limits[position]=limits[position-1];
            --position;
        }
        limits[position]=limit;
    }
    memset(c->report,0,sizeof *c->report);
    c->report->epoch=r->epoch;
    c->report->fault_policy=fault_policy;
    c->report->policy_count=count;
    memcpy(c->report->limits,limits,count*sizeof limits[0]);
    return ZARC_OK;
}
enum zarc_result zarc_native_start_checked(struct zarc_native_app *r,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report)
{
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?start_internal(r,&c,0):result;
}
enum zarc_result zarc_native_start_checked_timed(struct zarc_native_app *r,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report,uint32_t startup_window_ms)
{
    if (!startup_window_ms) return ZARC_INVALID;
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?start_internal(r,&c,startup_window_ms):result;
}
enum zarc_result zarc_native_stop_checked(struct zarc_native_app *r,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report)
{
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?stop_internal(r,&c):result;
}
enum zarc_result zarc_native_pause_checked(struct zarc_native_app *r,uint32_t id,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report)
{
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?change(r,id,true,&c):result;
}
enum zarc_result zarc_native_resume_checked(struct zarc_native_app *r,uint32_t id,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report)
{
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?change(r,id,false,&c):result;
}
enum zarc_result zarc_native_recover_checked(struct zarc_native_app *r,uint32_t id,const struct zarc_native_lifecycle_policy *p,struct zarc_native_transition_report *report)
{
    struct lifecycle c={p,report}; enum zarc_result result=prepare(r,&c);
    if (result!=ZARC_OK) return result;
    if (!active(r)) return ZARC_UNAVAILABLE;
    int i=zarc_native_app_find(r,id); if (i<0) return ZARC_INVALID;
    uint16_t bit=(uint16_t)(1u<<i);
    struct zarc_service *s=&r->logical.services[i];
    if (s->state!=ZARC_FAULT || (r->started&bit)) return ZARC_CONFLICT;
    for (uint8_t j=0;j<r->route_count;++j)
        if (r->routes[j].source==id || r->routes[j].destination==id) return ZARC_UNAVAILABLE;
    for (uint8_t j=0;j<r->count;++j)
        if ((s->dependencies&(1u<<j)) && r->logical.services[j].state!=ZARC_READY) return ZARC_UNAVAILABLE;
    diagnostic_invalidate(r->diagnostic[i]);
    r->busy=true; r->started|=bit;
    bool completed=false;
    result=transition(r,(uint8_t)i,ZARC_NATIVE_START,&c,&completed);
    if (result==ZARC_INVALID) return fail(r,&c);
    if (result!=ZARC_OK) return contain(r,(uint8_t)i,&c);
    s->hardware_ready=true; s->state=ZARC_READY; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_diagnostic_bind(
    struct zarc_native_app *r,uint32_t service,struct zarc_native_diagnostic_gate *gate,
    const struct zarc_diag_policy *policies,size_t count,bool composition_admitted)
{
    if (!r || !gate || !policies || !count || count>ZARC_NATIVE_DIAG_EVENTS)
        return ZARC_INVALID;
    if (!composition_admitted) return ZARC_DENIED;
    int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_INVALID;
    if (!r->logical.admitted || r->busy || r->running || r->started ||
        r->epoch!=1 || r->faulted || r->diagnostic[i] || gate->bound)
        return ZARC_CONFLICT;
    for (size_t j=0;j<count;++j) {
        if (!zarc_diag_policy_valid(&policies[j])) return ZARC_INVALID;
        for (size_t k=0;k<j;++k)
            if (policies[j].code==policies[k].code) return ZARC_CONFLICT;
    }
    memset(gate,0,sizeof *gate);
    for (size_t j=0;j<count;++j) gate->policies[j]=policies[j];
    gate->count=(uint8_t)count; gate->bound=true; r->diagnostic[i]=gate;
    return ZARC_OK;
}
struct diagnostic_storage_call {
    struct zarc_native_app *runtime;
    struct zarc_native_diagnostic_gate *gate;
    size_t index;
    uint32_t service;
    uint16_t code;
};
static void diagnostic_io_begin(const struct diagnostic_storage_call *call,
    struct zarc_native_diagnostic_io_sample *sample,uint32_t budget)
{
    *sample=(struct zarc_native_diagnostic_io_sample){.budget_ms=budget,.attempted=true};
    if (budget) sample->begin_ms=call->runtime->clock_ms(call->runtime->platform);
}
static bool diagnostic_io_end(const struct diagnostic_storage_call *call,
    struct zarc_native_diagnostic_io_sample *sample,bool success)
{
    sample->callback_succeeded=success;
    if (!sample->budget_ms) return success;
    sample->end_ms=call->runtime->clock_ms(call->runtime->platform);
    sample->timing_valid=sample->end_ms>=sample->begin_ms;
    sample->deadline_met=sample->timing_valid &&
        sample->end_ms-sample->begin_ms<=sample->budget_ms;
    return success && sample->deadline_met;
}
static bool diagnostic_read(void *ctx,struct zarc_diag_history *history)
{
    const struct diagnostic_storage_call *call=ctx;
    struct zarc_native_diagnostic_gate *g=call->gate;
    struct zarc_native_diagnostic_io_sample *sample=&g->last_read[call->index];
    diagnostic_io_begin(call,sample,g->budget.read_ms);
    const bool success=g->storage.read(g->storage.context,call->service,call->code,history);
    return diagnostic_io_end(call,sample,success);
}
static bool diagnostic_write(void *ctx,const struct zarc_diag_history *history)
{
    const struct diagnostic_storage_call *call=ctx;
    struct zarc_native_diagnostic_gate *g=call->gate;
    struct zarc_native_diagnostic_io_sample *sample=&g->last_write[call->index];
    diagnostic_io_begin(call,sample,g->budget.write_ms);
    const bool success=g->storage.write(g->storage.context,call->service,call->code,history);
    return diagnostic_io_end(call,sample,success);
}
static enum zarc_result diagnostic_attach_storage(
    struct zarc_native_app *r,uint32_t service,const struct zarc_native_diagnostic_storage *provider,
    struct zarc_native_diagnostic_storage_budget budget)
{
    if (!r || !provider || !provider->read || !provider->write) return ZARC_INVALID;
    int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_INVALID;
    struct zarc_native_diagnostic_gate *g=r->diagnostic[i];
    if (!g || !g->bound || !g->count || g->count>ZARC_NATIVE_DIAG_EVENTS) return ZARC_DENIED;
    if (r->busy || r->running || r->started || r->faulted || r->epoch!=1 ||
        g->storage_bound || g->epoch) return ZARC_CONFLICT;
    g->storage=*provider; g->budget=budget; g->storage_bound=true;
    r->busy=true; r->active=0;
    enum zarc_result result=ZARC_OK;
    for (size_t j=0;j<g->count;++j) {
        struct diagnostic_storage_call call={r,g,j,service,g->policies[j].code};
        enum zarc_result status=zarc_diag_restore_history(&g->events[j],&g->policies[j],
            diagnostic_read,&call,&g->frame_epoch[j]);
        g->restore_status[j]=status;
        g->history_admitted[j]=status==ZARC_OK;
        if (status!=ZARC_OK) {
            g->events[j].evidence_failed=true;
            result=ZARC_UNAVAILABLE;
        } else if (g->events[j].evidence_failed) {
            /* Structurally retained history is not proof of completeness. */
            result=ZARC_UNAVAILABLE;
        }
    }
    r->busy=false;
    return result;
}
enum zarc_result zarc_native_diagnostic_attach_storage(
    struct zarc_native_app *r,uint32_t service,const struct zarc_native_diagnostic_storage *provider)
{
    const struct zarc_native_diagnostic_storage_budget budget={0,0};
    return diagnostic_attach_storage(r,service,provider,budget);
}
enum zarc_result zarc_native_diagnostic_attach_storage_timed(
    struct zarc_native_app *r,uint32_t service,const struct zarc_native_diagnostic_storage *provider,
    struct zarc_native_diagnostic_storage_budget budget)
{
    if (!budget.read_ms || !budget.write_ms) return ZARC_INVALID;
    return diagnostic_attach_storage(r,service,provider,budget);
}
enum zarc_result zarc_native_diagnostic_io_status(
    const struct zarc_native_app *r,uint32_t service,uint16_t code,
    struct zarc_native_diagnostic_storage_budget *budget,
    struct zarc_native_diagnostic_io_sample *read,
    struct zarc_native_diagnostic_io_sample *write)
{
    if (!r || !budget || !read || !write) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    const int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_INVALID;
    const struct zarc_native_diagnostic_gate *g=r->diagnostic[i];
    if (!g || !g->bound || !g->storage_bound || !g->count ||
        g->count>ZARC_NATIVE_DIAG_EVENTS) return ZARC_UNAVAILABLE;
    for (size_t j=0;j<g->count;++j) if (g->policies[j].code==code) {
        *budget=g->budget; *read=g->last_read[j]; *write=g->last_write[j];
        return ZARC_OK;
    }
    return ZARC_INVALID;
}
enum zarc_result zarc_native_diagnostic_storage_status(
    const struct zarc_native_app *r,uint32_t service,uint16_t code,
    struct zarc_native_diagnostic_history_status *out)
{
    if (!r || !out) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    const int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_INVALID;
    const struct zarc_native_diagnostic_gate *g=r->diagnostic[i];
    if (!g || !g->bound || !g->storage_bound || !g->count ||
        g->count>ZARC_NATIVE_DIAG_EVENTS) return ZARC_UNAVAILABLE;
    for (size_t j=0;j<g->count;++j) if (g->policies[j].code==code) {
        *out=(struct zarc_native_diagnostic_history_status){
            g->restore_status[j],g->frame_epoch[j],g->history_admitted[j],
            g->events[j].evidence_failed};
        return ZARC_OK;
    }
    return ZARC_INVALID;
}
enum zarc_result zarc_native_function_available(const struct zarc_native_app *r,
                                                 uint32_t service,uint32_t now)
{
    if (!active(r)) return ZARC_UNAVAILABLE;
    int i=zarc_native_app_find(r,service);
    if (i<0) return ZARC_INVALID;
    if (r->logical.services[i].state!=ZARC_READY) return ZARC_UNAVAILABLE;
    const struct zarc_native_diagnostic_gate *g=r->diagnostic[i];
    if (!g) return ZARC_OK; /* unselected profile */
    if (!g->bound || g->epoch!=r->epoch || !g->count ||
        g->count>ZARC_NATIVE_DIAG_EVENTS) return ZARC_DENIED;
    for (size_t j=0;j<g->count;++j)
        if (!zarc_diag_available(&g->events[j],&g->policies[j],now)) return ZARC_DENIED;
    return ZARC_OK;
}
enum zarc_result zarc_native_diagnostic_sample(
    struct zarc_native_app *r,uint32_t service,uint16_t code,
    enum zarc_diag_quality quality,bool enabled,bool storage,int32_t measurement,
    zarc_diag_evidence sink,void *ctx)
{
    if (!active(r)) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    int i=zarc_native_app_find(r,service);
    if (i<0 || !sink || (quality!=ZARC_DIAG_UNKNOWN && quality!=ZARC_DIAG_PASS &&
        quality!=ZARC_DIAG_FAIL)) return ZARC_INVALID;
    if (r->logical.services[i].state!=ZARC_READY) return ZARC_UNAVAILABLE;
    struct zarc_native_diagnostic_gate *g=r->diagnostic[i];
    if (!g || !g->bound || !g->count || g->count>ZARC_NATIVE_DIAG_EVENTS)
        return ZARC_DENIED;
    size_t j=0;
    while (j<g->count && g->policies[j].code!=code) ++j;
    if (j==g->count) return ZARC_INVALID;
    /* Epoch transition invalidates live qualification, never retained history
     * or sticky evidence failures. A new measured sample is required per event. */
    if (g->epoch!=r->epoch) {
        diagnostic_invalidate(g);
        g->epoch=r->epoch;
    }
    r->busy=true; r->active=0;
    uint32_t now=r->clock_ms(r->platform);
    struct zarc_diag_event *e=&g->events[j];
    const bool old_evidence_failed=e->evidence_failed;
    if (e->seen && now<e->last_ms) {
        e->evidence_failed=true;
        if (!old_evidence_failed && g->storage_bound && g->history_admitted[j]) {
            struct diagnostic_storage_call call={r,g,j,service,code};
            if (zarc_diag_save_history(e,g->frame_epoch[j],diagnostic_write,&call)!=ZARC_OK)
                g->history_admitted[j]=false;
        }
        r->busy=false; return ZARC_UNAVAILABLE;
    }
    const uint16_t old_occurrences=e->occurrences;
    const bool old_stored=e->stored, old_saturated=e->saturated;
    const uint32_t old_frame_epoch=g->frame_epoch[j], old_frame_ms=e->frame_ms;
    const int32_t old_frame=e->frame;
    enum zarc_result result=zarc_diag_sample_at_epoch(e,&g->policies[j],r->epoch,
        &g->frame_epoch[j],now,quality,enabled,storage,measurement,sink,ctx);
    if (result==ZARC_OK || result==ZARC_UNAVAILABLE) {
        if (g->storage_bound && g->history_admitted[j] &&
            (old_evidence_failed!=e->evidence_failed || old_occurrences!=e->occurrences || old_stored!=e->stored ||
            old_saturated!=e->saturated || old_frame_epoch!=g->frame_epoch[j] ||
            old_frame_ms!=e->frame_ms || old_frame!=e->frame)) {
            struct diagnostic_storage_call call={r,g,j,service,code};
            if (zarc_diag_save_history(e,g->frame_epoch[j],diagnostic_write,&call)!=ZARC_OK) {
                g->history_admitted[j]=false;
                e->evidence_failed=true;
                result=ZARC_UNAVAILABLE;
            }
        }
    }
    r->busy=false;
    return result;
}
enum zarc_result zarc_native_access(struct zarc_native_app *r,uint32_t id,uint8_t resource,uint32_t value)
{
    if (!active(r)) return reject(r,ZARC_UNAVAILABLE);
    const int i=zarc_native_app_find(r,id);
    if (i<0 || (r->busy && r->active!=id) || !zarc_owns(&r->logical,(uint8_t)i,resource)) return reject(r,ZARC_DENIED);
    if (r->diagnostic[i]) {
        const bool was_busy=r->busy; const uint32_t previous=r->active;
        r->busy=true; r->active=0;
        const uint32_t now=r->clock_ms(r->platform);
        r->active=previous; r->busy=was_busy;
        if (zarc_native_function_available(r,id,now)!=ZARC_OK) return reject(r,ZARC_DENIED);
    }
    /* A synchronous broker must not reenter lifecycle, dispatch or recursively
     * inherit the current service authority. Restore the outer owner context. */
    const bool busy=r->busy; const uint32_t owner=r->active;
    r->busy=true; r->active=0;
    const int status=r->resource(r->platform,resource,value);
    r->active=owner; r->busy=busy;
    return status?reject(r,ZARC_UNAVAILABLE):ZARC_OK;
}
static enum zarc_result dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,struct lifecycle *c,bool snapshot,uint32_t *cursor,uint32_t minimum,struct zarc_native_callback_sample *sample)
{
    if (r && r->lifecycle_policy_bound && !c) return ZARC_CONFLICT;
    if (!active(r)) return reject(r,ZARC_UNAVAILABLE);
    if (r->busy) return reject(r,ZARC_CONFLICT);
    const int s=zarc_native_app_find(r,source),d=zarc_native_app_find(r,destination);
    if (s<0 || d<0 || !zarc_owns(&r->logical,(uint8_t)s,resource)) return reject(r,ZARC_DENIED);
    if (r->logical.services[d].state!=ZARC_READY) return reject(r,ZARC_UNAVAILABLE);
    bool allowed=false;
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) allowed=true;
    if (!allowed) return reject(r,ZARC_DENIED);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(p,n,&o);
    if (result!=ZARC_OK) return reject(r,result);
    if (strcmp(o.producer,r->app[s].producer)) return reject(r,ZARC_DENIED);
    uint32_t *generation=cursor?cursor:&r->generation[s];
    if (o.epoch!=r->epoch || !o.generation ||
        (snapshot ? o.generation<*generation :
         (*generation==UINT32_MAX || o.generation!=*generation+1))) return reject(r,ZARC_UNKNOWN);
    /* Only a measurement the producer marks good may invoke an operational
     * callback or acquire its mediated resource authority; see the quality
     * codes in zarc/native_observation.h. */
    if (o.quality!=ZARC_OBSERVATION_GOOD) return reject(r,ZARC_UNAVAILABLE);
    /* Platform clock sampling is not a service callback. */
    r->busy=true; r->active=0;
    uint32_t now=r->clock_ms(r->platform);
    r->busy=false;
    if (now<minimum) {
        if (sample) sample->clock_regressed=true;
        return reject(r,ZARC_UNAVAILABLE);
    }
    if (o.tick>now) return reject(r,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) return reject(r,ZARC_EXPIRED);
    if (zarc_native_function_available(r,destination,now)!=ZARC_OK)
        return reject(r,ZARC_DENIED);
    r->busy=true; r->active=destination; *generation=o.generation;
    int callback=r->app[d].event(r->app[d].context,&o);
    r->active=0;
    uint32_t end=r->clock_ms(r->platform);
    if (sample) *sample=(struct zarc_native_callback_sample){now,end,true,end<now};
    if (end<now || r->service_timing[d].samples==UINT32_MAX ||
        zarc_measure(&r->timing,o.tick,end,r->app[d].deadline_ms)!=ZARC_OK ||
        zarc_measure(&r->service_timing[d],o.tick,end,r->app[d].deadline_ms)!=ZARC_OK) {
        record_runtime(r,ZARC_RECORD_FAULT,end,destination,4u,ZARC_INVALID);
        return fail(r,c);
    }
    if (callback || end-o.tick>r->app[d].deadline_ms) {
        record_runtime(r,ZARC_RECORD_FAULT,end,destination,4u,callback?ZARC_UNAVAILABLE:ZARC_EXPIRED);
        return contain(r,(uint8_t)d,c);
    }
    record_runtime(r,ZARC_RECORD_TELEMETRY,end,destination,4u,end-o.tick);
    r->active=0; r->busy=false;
    if (r->delivered!=UINT32_MAX) ++r->delivered;
    return ZARC_OK;
}
enum zarc_result zarc_native_dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,NULL,false,NULL,0,NULL);
}
enum zarc_result zarc_native_dispatch_checked(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report)
{
    struct lifecycle c={policy,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?dispatch(r,source,destination,resource,p,n,&c,false,NULL,0,NULL):result;
}
enum zarc_result zarc_native_dispatch_snapshot_checked(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report)
{
    struct lifecycle c={policy,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?dispatch(r,source,destination,resource,p,n,&c,true,NULL,0,NULL):result;
}

/* Internal owner-queue route cursor; same validation and callback path. */
enum zarc_result zarc_native_dispatch_route_checked(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report,uint32_t *cursor,bool snapshot,uint32_t minimum,struct zarc_native_callback_sample *sample)
{
    if (!cursor || !sample) return ZARC_INVALID;
    memset(sample,0,sizeof *sample);
    struct lifecycle c={policy,report}; enum zarc_result result=prepare(r,&c);
    return result==ZARC_OK?dispatch(r,source,destination,resource,p,n,&c,snapshot,cursor,minimum,sample):result;
}
