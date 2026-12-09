/* SPDX-License-Identifier: MIT */
#include "zarc/core.h"
#include <string.h>

#define ZARC_VALUE_MAX 100u

/* The resource claim field spans exactly ZARC_MAX_RESOURCES bits, so every
 * representable claim is in range; zarc_owns is the index boundary. A runtime
 * mask test here could only ever compare against zero and was removed. */
_Static_assert(ZARC_MAX_RESOURCES ==
    8u * sizeof (((struct zarc_service *)0)->resources),
    "resource claim width must match the declared resource ceiling");

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) |
           ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static void put32(uint8_t *p,uint32_t v)
{
    for (unsigned int i=0;i<4;i++) p[i]=(uint8_t)(v>>(8*i));
}
static enum zarc_result fields(const struct zarc_request *r)
{
    if (!r) return ZARC_INVALID;
    if (r->major!=1) return ZARC_INCOMPATIBLE;
    if (r->method!=1 || r->value>ZARC_VALUE_MAX || r->reserved ||
        !r->session || !r->id || !r->principal) return ZARC_INVALID;
    return ZARC_OK;
}
enum zarc_result zarc_decode(const uint8_t *p,size_t n,struct zarc_request *out)
{
    if (!p || !out || n!=ZARC_WIRE_SIZE) return ZARC_INVALID;
    struct zarc_request r={p[0],p[1],p[2],p[3],get32(p+4),get32(p+8),get32(p+12),get32(p+16)};
    enum zarc_result s=fields(&r);
    if (s==ZARC_OK) *out=r;
    return s;
}
enum zarc_result zarc_encode(const struct zarc_request *r,uint8_t *p,size_t n)
{
    if (!p || n!=ZARC_WIRE_SIZE) return ZARC_INVALID;
    enum zarc_result s=fields(r);
    if (s!=ZARC_OK) return s;
    p[0]=r->major;p[1]=r->method;p[2]=r->value;p[3]=0;
    put32(p+4,r->session);put32(p+8,r->id);put32(p+12,r->valid_until_ms);put32(p+16,r->principal);
    return ZARC_OK;
}
void zarc_link_open(struct zarc_link *l,uint32_t session)
{
    if (!l) return;
    memset(l,0,sizeof *l);l->session=session;l->available=session!=0;
}
void zarc_link_close(struct zarc_link *l)
{
    if (l) memset(l,0,sizeof *l);
}
static bool same(const struct zarc_request *a,const struct zarc_request *b)
{
    return a->major==b->major && a->method==b->method && a->value==b->value &&
           a->reserved==b->reserved && a->session==b->session && a->id==b->id &&
           a->valid_until_ms==b->valid_until_ms && a->principal==b->principal;
}
enum zarc_result zarc_admit(struct zarc_link *l,const struct zarc_request *r,
    uint32_t principal,bool authorized,uint32_t now,bool *repeat)
{
    if (!l || !repeat) return ZARC_INVALID;
    *repeat=false;
    enum zarc_result s=fields(r);
    if (s!=ZARC_OK) return s;
    if (!l->available || r->session!=l->session) return ZARC_UNAVAILABLE;
    if (!authorized || principal!=r->principal) return ZARC_DENIED;
    /* This fixture requires a nonwrapping session clock. Re-open before rollover. */
    if (now>r->valid_until_ms) return ZARC_EXPIRED;
    if (l->retained_valid && r->id==l->last_id) {
        if (!same(&l->retained,r)) return ZARC_CONFLICT;
        *repeat=true;return ZARC_OK;
    }
    if (l->retained_valid && r->id<l->last_id) return ZARC_UNKNOWN;
    l->last_id=r->id;l->retained=*r;l->retained_valid=true;
    return ZARC_OK;
}
enum zarc_result zarc_invocation_close(struct zarc_invocation *v)
{
    if (!v) return ZARC_INVALID;
    if (v->busy) return ZARC_CONFLICT;
    zarc_link_close(&v->link);
    v->retained=(struct zarc_invocation_result){0};
    v->principal=0; v->context=NULL; v->clock_ms=NULL;
    v->authorize=NULL; v->handle=NULL;
    return ZARC_OK;
}
enum zarc_result zarc_invocation_open(struct zarc_invocation *v,uint32_t session,
    uint32_t principal,uint32_t limit,void *context,uint32_t (*clock_ms)(void *),
    bool (*authorize)(void *,uint32_t,const struct zarc_request *),
    enum zarc_result (*handle)(void *,const struct zarc_request *))
{
    if (!v || !session || !principal || !clock_ms || !authorize || !handle) return ZARC_INVALID;
    if (v->busy || v->link.available || session<=v->last_session) return ZARC_CONFLICT;
    v->busy=true;
    v->last_clock=clock_ms(context);
    v->last_session=session; v->principal=principal; v->handler_limit_ms=limit;
    v->context=context; v->clock_ms=clock_ms; v->authorize=authorize; v->handle=handle;
    v->retained=(struct zarc_invocation_result){0};
    zarc_link_open(&v->link,session); v->busy=false;
    return ZARC_OK;
}
enum zarc_result zarc_invoke(struct zarc_invocation *v,const struct zarc_request *r,
    struct zarc_invocation_result *out)
{
    if (!v || !out) return ZARC_INVALID;
    if (v->busy) return ZARC_CONFLICT;
    if (!r) return ZARC_INVALID;
    /* Keep one stable value across validation, policy and platform callbacks. */
    const struct zarc_request request=*r;
    enum zarc_result result=fields(&request);
    if (result!=ZARC_OK) return result;
    if (!v->link.available || request.session!=v->link.session) return ZARC_UNAVAILABLE;
    if (request.principal!=v->principal) return ZARC_DENIED;
    v->busy=true;
    bool allowed=v->authorize(v->context,v->principal,&request), repeat=false;
    uint32_t now=v->clock_ms(v->context);
    if (now<v->last_clock) {
        v->busy=false; zarc_invocation_close(v); return ZARC_UNAVAILABLE;
    }
    v->last_clock=now;
    result=zarc_admit(&v->link,&request,v->principal,allowed,now,&repeat);
    if (result!=ZARC_OK) { v->busy=false; return result; }
    if (repeat) { *out=v->retained; out->repeat=true; v->busy=false; return ZARC_OK; }
    /* Invoke the admitted copy, not mutable caller storage. */
    enum zarc_result effect=v->handle(v->context,&v->link.retained);
    uint32_t end=v->clock_ms(v->context);
    struct zarc_invocation_result record={.outcome=ZARC_UNKNOWN,.begin_ms=now,.end_ms=end};
    if (effect>=ZARC_OK && effect<=ZARC_UNKNOWN) {
        record.outcome=effect; record.outcome_valid=effect!=ZARC_UNKNOWN;
    }
    record.timing_valid=end>=now;
    record.deadline_missed=record.timing_valid && v->handler_limit_ms && end-now>v->handler_limit_ms;
    *out=record; v->busy=false;
    if (!record.timing_valid) { zarc_invocation_close(v); return ZARC_OK; }
    v->last_clock=end; v->retained=record;
    return ZARC_OK;
}
enum zarc_result zarc_reconcile(const struct zarc_observation *o,uint32_t epoch,uint32_t prev)
{
    if (!o || !o->valid || o->measured_value>ZARC_VALUE_MAX || !epoch || o->epoch!=epoch)
        return ZARC_UNAVAILABLE;
    if (prev==UINT32_MAX || o->generation!=prev+1) return ZARC_UNKNOWN;
    return ZARC_OK;
}
static bool deps_ready(const struct zarc_runtime *rt,uint8_t i)
{
    uint16_t d=rt->services[i].dependencies;
    for (uint8_t j=0;j<rt->count;j++)
        if ((d&(1u<<j)) && rt->services[j].state!=ZARC_READY) return false;
    return true;
}
enum zarc_result zarc_compose(struct zarc_runtime *rt,const struct zarc_service *s,size_t n)
{
    if (!rt) return ZARC_INVALID;
    /* Composition is only legal on an inactive runtime (zero-initialized first). */
    if (rt->admitted) return ZARC_CONFLICT;
    if (!s || !n || n>ZARC_MAX_SERVICES) return ZARC_INVALID;
    uint16_t claims=0,done=0,mask=(uint16_t)((1u<<n)-1u);
    for (size_t i=0;i<n;i++) {
        if ((s[i].dependencies&~mask) || (s[i].dependencies&(1u<<i))) return ZARC_INVALID;
        if (claims&s[i].resources) return ZARC_CONFLICT;
        claims|=s[i].resources;
    }
    for (size_t pass=0;pass<n;pass++)
        for (size_t i=0;i<n;i++)
            if (!(s[i].dependencies&~done)) done|=(uint16_t)(1u<<i);
    if (done!=mask) return ZARC_CONFLICT;
    struct zarc_runtime candidate={0};
    candidate.count=(uint8_t)n;candidate.admitted=true;
    for (size_t i=0;i<n;i++) {candidate.services[i]=s[i];candidate.services[i].state=ZARC_STOPPED;}
    *rt=candidate;return ZARC_OK;
}
bool zarc_ready(const struct zarc_runtime *rt)
{
    if (!rt || !rt->admitted) return false;
    for (uint8_t i=0;i<rt->count;i++)
        if (rt->services[i].mandatory && rt->services[i].state!=ZARC_READY) return false;
    return true;
}
enum zarc_result zarc_start(struct zarc_runtime *rt)
{
    if (!rt || !rt->admitted) return ZARC_INVALID;
    for (uint8_t pass=0;pass<rt->count;pass++)
        for (uint8_t i=0;i<rt->count;i++) {
            struct zarc_service *s=&rt->services[i];
            if (s->state==ZARC_STOPPED && s->hardware_ready && deps_ready(rt,i)) s->state=ZARC_READY;
        }
    if (!zarc_ready(rt)) {
        zarc_stop(rt);
        return ZARC_UNAVAILABLE;
    }
    return ZARC_OK;
}
void zarc_stop(struct zarc_runtime *rt)
{
    if (!rt || !rt->admitted) return;
    /* Stop dependents before providers; this updates logical states only and
     * deliberately retains admission. Use zarc_decompose to release it. */
    for (uint8_t pass=0;pass<rt->count;pass++)
        for (uint8_t i=0;i<rt->count;i++) {
            bool dependents=false;
            for (uint8_t j=0;j<rt->count;j++)
                if ((rt->services[j].dependencies&(1u<<i)) && rt->services[j].state!=ZARC_STOPPED)
                    dependents=true;
            if (!dependents) rt->services[i].state=ZARC_STOPPED;
        }
}
enum zarc_result zarc_decompose(struct zarc_runtime *rt)
{
    if (!rt || !rt->admitted) return ZARC_INVALID;
    for (uint8_t i=0;i<rt->count;i++)
        if (rt->services[i].state!=ZARC_STOPPED) return ZARC_CONFLICT;
    *rt=(struct zarc_runtime){0};
    return ZARC_OK;
}
void zarc_fault(struct zarc_runtime *rt,uint8_t service)
{
    if (!rt || !rt->admitted || service>=rt->count) return;
    /* Compute the bounded transitive dependent set before changing state.
     * Only the failed service and services depending on it are affected. */
    uint16_t affected=(uint16_t)(1u<<service);
    for (uint8_t pass=0;pass<rt->count;pass++)
        for (uint8_t i=0;i<rt->count;i++)
            if (rt->services[i].dependencies&affected)
                affected|=(uint16_t)(1u<<i);
    for (uint8_t i=0;i<rt->count;i++) {
        if (!(affected&(1u<<i))) continue;
        struct zarc_service *s=&rt->services[i];
        /* A later restart must obtain fresh readiness, not reuse cached
         * pre-fault initialization. Inactive dependents stay stopped. */
        s->hardware_ready=false;
        if (i==service || s->state!=ZARC_STOPPED) s->state=ZARC_FAULT;
    }
}
enum zarc_result zarc_quiesce(struct zarc_runtime *rt,uint8_t i)
{
    if (!rt || !rt->admitted || i>=rt->count || rt->services[i].state!=ZARC_READY)
        return ZARC_INVALID;
    /* Explicitly reject while a ready dependent still requires the service. */
    for (uint8_t j=0;j<rt->count;j++)
        if ((rt->services[j].dependencies&(1u<<i)) && rt->services[j].state==ZARC_READY)
            return ZARC_CONFLICT;
    rt->services[i].state=ZARC_QUIESCENT;return ZARC_OK;
}
enum zarc_result zarc_resume(struct zarc_runtime *rt,uint8_t i)
{
    if (!rt || !rt->admitted || i>=rt->count || rt->services[i].state!=ZARC_QUIESCENT)
        return ZARC_INVALID;
    if (!rt->services[i].hardware_ready || !deps_ready(rt,i)) return ZARC_UNAVAILABLE;
    rt->services[i].state=ZARC_READY;return ZARC_OK;
}
bool zarc_owns(const struct zarc_runtime *rt,uint8_t i,uint8_t r)
{
    return rt && rt->admitted && i<rt->count && r<ZARC_MAX_RESOURCES &&
        rt->services[i].state==ZARC_READY && (rt->services[i].resources&(1u<<r));
}
enum zarc_result zarc_push(struct zarc_queue *q,const struct zarc_event *e)
{
    if (!q || !e || q->count>ZARC_EVENT_CAPACITY || q->head>=ZARC_EVENT_CAPACITY) return ZARC_INVALID;
    if (q->count==ZARC_EVENT_CAPACITY) {
        if (q->dropped!=UINT32_MAX) q->dropped++;
        return ZARC_FULL;
    }
    q->events[(q->head+q->count)%ZARC_EVENT_CAPACITY]=*e;
    if (++q->count>q->high_water) q->high_water=q->count;
    return ZARC_OK;
}
enum zarc_result zarc_pop(struct zarc_queue *q,struct zarc_event *e)
{
    if (!q || !e || q->count>ZARC_EVENT_CAPACITY || q->head>=ZARC_EVENT_CAPACITY) return ZARC_INVALID;
    if (!q->count) return ZARC_UNAVAILABLE;
    *e=q->events[q->head];q->head=(q->head+1)%ZARC_EVENT_CAPACITY;q->count--;return ZARC_OK;
}
enum zarc_result zarc_measure(struct zarc_timing *t,uint32_t release,uint32_t complete,uint32_t deadline)
{
    if (!t || complete<release || !deadline || t->samples==UINT32_MAX) return ZARC_INVALID;
    uint32_t elapsed=complete-release;t->samples++;
    if (elapsed>t->max_elapsed_ms) t->max_elapsed_ms=elapsed;
    if (elapsed>deadline) t->misses++;
    return ZARC_OK;
}
