/* SPDX-License-Identifier: MIT */
#include "zarc/core.h"
#include <string.h>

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
    if (r->method!=1 || r->value>100 || r->reserved ||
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
enum zarc_result zarc_request_executor_open(struct zarc_request_executor *e,uint32_t session,uint32_t principal)
{
    if (!e || !session || !principal) return ZARC_INVALID;
    if (e->busy || e->link.available || session<=e->last_session) return ZARC_CONFLICT;
    zarc_link_open(&e->link,session);
    e->last_session=session; e->principal=principal; e->last_tick=0;
    e->clock_seen=e->completed=false; e->retained_result=ZARC_UNKNOWN;
    return ZARC_OK;
}
enum zarc_result zarc_request_executor_close(struct zarc_request_executor *e)
{
    if (!e) return ZARC_INVALID;
    if (e->busy) return ZARC_CONFLICT;
    zarc_link_close(&e->link); e->principal=e->last_tick=0;
    e->clock_seen=e->completed=false; e->retained_result=ZARC_UNKNOWN;
    return ZARC_OK;
}
enum zarc_result zarc_request_execute(struct zarc_request_executor *e,const struct zarc_request *r,
    uint32_t principal,bool authorized,uint32_t now,zarc_request_handler handler,void *context,
    struct zarc_request_outcome *out)
{
    if (!e || !r || !handler || !out) return ZARC_INVALID;
    if (e->busy) return ZARC_CONFLICT;
    if (!e->link.available) return ZARC_UNAVAILABLE;
    if (!authorized || principal!=e->principal) return ZARC_DENIED;
    if (e->clock_seen && now<e->last_tick) {
        /* A wrapped or regressed local clock invalidates this session. */
        (void)zarc_request_executor_close(e); return ZARC_UNAVAILABLE;
    }
    e->last_tick=now; e->clock_seen=true;
    bool repeat=false;
    enum zarc_result admission=zarc_admit(&e->link,r,principal,authorized,now,&repeat);
    if (admission!=ZARC_OK) return admission;
    if (!repeat) {
        e->busy=true; e->completed=false;
        enum zarc_result result=handler(context,&e->link.retained);
        e->retained_result=(result>=ZARC_OK && result<=ZARC_UNKNOWN)?result:ZARC_UNKNOWN;
        e->completed=true; e->busy=false;
    }
    if (!e->completed) return ZARC_UNKNOWN;
    *out=(struct zarc_request_outcome){e->retained_result,repeat};
    return ZARC_OK;
}
enum zarc_result zarc_reconcile(const struct zarc_observation *o,uint32_t epoch,uint32_t prev)
{
    if (!o || !o->valid || o->measured_value>100 || !epoch || o->epoch!=epoch)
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
    /* Stop dependents before providers; this updates logical states only. */
    for (uint8_t pass=0;pass<rt->count;pass++)
        for (uint8_t i=0;i<rt->count;i++) {
            bool dependents=false;
            for (uint8_t j=0;j<rt->count;j++)
                if ((rt->services[j].dependencies&(1u<<i)) && rt->services[j].state!=ZARC_STOPPED)
                    dependents=true;
            if (!dependents) rt->services[i].state=ZARC_STOPPED;
        }
}
void zarc_fault(struct zarc_runtime *rt,uint8_t service)
{
    if (!rt || !rt->admitted || service>=rt->count) return;
    rt->services[service].state=ZARC_FAULT;
    for (uint8_t pass=0;pass<rt->count;pass++)
        for (uint8_t i=0;i<rt->count;i++) {
            struct zarc_service *s=&rt->services[i];
            if (s->state!=ZARC_READY && s->state!=ZARC_QUIESCENT) continue;
            for (uint8_t j=0;j<rt->count;j++)
                if ((s->dependencies&(1u<<j)) && rt->services[j].state==ZARC_FAULT) {
                    s->state=ZARC_FAULT; break;
                }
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
