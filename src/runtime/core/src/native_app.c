/* SPDX-License-Identifier: MIT */
#include "zarc/native_queue.h"
#include <string.h>
static int find(const struct zarc_native_app *r,uint32_t id)
{
    if (r) for (uint8_t i=0;i<r->count;++i) if (r->app[i].id==id) return i;
    return -1;
}
static enum zarc_result reject(struct zarc_native_app *r,enum zarc_result result)
{
    if (r && r->refused!=UINT32_MAX) ++r->refused;
    return result;
}
static bool active(const struct zarc_native_app *r) { return r && r->running && !r->faulted; }
enum zarc_result zarc_native_init(struct zarc_native_app *r,uint8_t capacity,uint16_t resources,void *platform,
                                  uint32_t (*clock_ms)(void *),int (*resource)(void *,uint8_t,uint32_t))
{
    if (!r || !capacity || capacity>ZARC_MAX_SERVICES || !clock_ms || !resource) return ZARC_INVALID;
    memset(r,0,sizeof *r); r->capacity=capacity; r->allowed=resources; r->epoch=1;
    r->platform=platform; r->clock_ms=clock_ms; r->resource=resource; return ZARC_OK;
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
    const int s=find(r,source);
    if (s<0 || find(r,destination)<0 || !(r->app[s].resources&(1u<<resource))) return ZARC_DENIED;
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
            int dep=find(r,r->app[i].dependencies[j]); if (dep<0) return ZARC_INVALID;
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
    int i=find(r,id); if (i<0 || !state) return ZARC_UNAVAILABLE;
    if (r->app[i].abi!=abi) return ZARC_INCOMPATIBLE;
    *state=r->faulted?ZARC_FAULT:r->logical.admitted?r->logical.services[i].state:ZARC_STOPPED; return ZARC_OK;
}
/* A failed dependent stop may still use its providers. Retain every such
 * attempted claim until a later explicit cleanup succeeds. */
static bool stop_mask(struct zarc_native_app *r,uint16_t mask)
{
    bool ok=true;
    for (uint8_t n=r->count;n>0;--n) {
        uint8_t i=r->order[n-1]; uint16_t bit=(uint16_t)(1u<<i);
        if (!(mask&bit) || !(r->started&bit)) continue;
        bool dependent=false;
        for (uint8_t j=0;j<r->count;++j)
            if ((r->started&(1u<<j)) && (r->logical.services[j].dependencies&bit)) dependent=true;
        if (dependent || r->app[i].stop(r->app[i].context)) ok=false;
        else r->started&=(uint16_t)~bit;
    }
    return ok;
}
static bool stop_all(struct zarc_native_app *r)
{
    bool ok=stop_mask(r,UINT16_MAX);
    zarc_stop(&r->logical);
    for (uint8_t i=0;i<r->count;++i) {
        r->logical.services[i].hardware_ready=false;
        if (r->started&(1u<<i)) r->logical.services[i].state=ZARC_FAULT;
    }
    r->running=false; r->active=0; return ok;
}
static enum zarc_result fail(struct zarc_native_app *r)
{
    r->faulted=true; stop_all(r); r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result contain(struct zarc_native_app *r,uint8_t failed)
{
    uint16_t affected=(uint16_t)(1u<<failed);
    for (uint8_t pass=0;pass<r->count;++pass)
        for (uint8_t i=0;i<r->count;++i)
            if (r->logical.services[i].dependencies&affected) affected|=(uint16_t)(1u<<i);
    for (uint8_t i=0;i<r->count;++i) if (affected&(1u<<i)) {
        r->logical.services[i].state=ZARC_FAULT;
        r->logical.services[i].hardware_ready=false;
    }
    r->active=0;
    if (!stop_mask(r,affected)) {
        /* Unconfirmed teardown: refuse all further work until explicit stop.
         * Do not retry callbacks within the failed dispatch. */
        r->faulted=true; r->running=false;
    }
    r->busy=false;
    return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result start_runtime(struct zarc_native_app *r,const uint32_t *budgets,
                                     struct zarc_native_start_report *report)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy || r->running || r->faulted || r->started || r->epoch==UINT32_MAX) return ZARC_CONFLICT;
    if (report) memset(report,0,sizeof *report);
    r->busy=true;
    uint32_t previous_end=0;
    bool measured=false;
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n]; uint16_t bit=(uint16_t)(1u<<i);
        struct zarc_service *s=&r->logical.services[i]; s->hardware_ready=false;
        if (s->dependencies&~r->started) continue;
        uint32_t begin=0,end=0;
        if (budgets) {
            begin=r->clock_ms(r->platform);
            if (measured && begin<previous_end) return fail(r);
        }
        r->started|=bit;
        int status=r->app[i].start(r->app[i].context);
        enum zarc_result result=status?ZARC_UNAVAILABLE:ZARC_OK;
        if (budgets) {
            end=r->clock_ms(r->platform);
            previous_end=end; measured=true;
            if (end<begin) result=ZARC_INVALID;
            else if (end-begin>budgets[i]) result=ZARC_EXPIRED;
            report->samples[report->count++]=(struct zarc_native_start_sample){r->app[i].id,begin,end,budgets[i],result};
        }
        if (result!=ZARC_OK) {
            if (r->app[i].stop(r->app[i].context)) {
                /* Keep the uncertain service and its providers claimed. */
                r->faulted=true; r->busy=false;
                return reject(r,ZARC_UNAVAILABLE);
            }
            r->started&=(uint16_t)~bit;
            if (s->mandatory || result==ZARC_INVALID) return fail(r);
        } else s->hardware_ready=true;
    }
    if (zarc_start(&r->logical)!=ZARC_OK) return fail(r);
    r->running=true; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_start(struct zarc_native_app *r)
{
    return start_runtime(r,NULL,NULL);
}
enum zarc_result zarc_native_start_bounded(struct zarc_native_app *r,const struct zarc_native_start_limit *limits,
                                          size_t n,struct zarc_native_start_report *report)
{
    if (!r || !r->logical.admitted || !limits || !report || n!=r->count) return ZARC_INVALID;
    uint32_t budgets[ZARC_MAX_SERVICES]={0};
    for (size_t j=0;j<n;++j) {
        int i=find(r,limits[j].id);
        if (i<0 || !limits[j].deadline_ms || budgets[i]) return ZARC_INVALID;
        budgets[i]=limits[j].deadline_ms;
    }
    return start_runtime(r,budgets,report);
}
enum zarc_result zarc_native_stop(struct zarc_native_app *r)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    r->busy=true;
    if (!stop_all(r) || r->epoch==UINT32_MAX) { r->faulted=true; r->busy=false; return ZARC_UNAVAILABLE; }
    ++r->epoch; memset(r->generation,0,sizeof r->generation); r->faulted=false; r->busy=false; return ZARC_OK;
}
static enum zarc_result change(struct zarc_native_app *r,uint32_t id,bool pause)
{
    if (!active(r)) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    int i=find(r,id); if (i<0) return ZARC_INVALID;
    enum zarc_result result=pause?zarc_quiesce(&r->logical,(uint8_t)i):zarc_resume(&r->logical,(uint8_t)i);
    if (result!=ZARC_OK) return result;
    r->busy=true;
    int status=pause?r->app[i].pause(r->app[i].context):r->app[i].resume(r->app[i].context);
    if (status) return fail(r);
    r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_pause(struct zarc_native_app *r,uint32_t id) { return change(r,id,true); }
enum zarc_result zarc_native_resume(struct zarc_native_app *r,uint32_t id) { return change(r,id,false); }
enum zarc_result zarc_native_access(struct zarc_native_app *r,uint32_t id,uint8_t resource,uint32_t value)
{
    if (!active(r)) return reject(r,ZARC_UNAVAILABLE);
    const int i=find(r,id);
    if (i<0 || (r->busy && r->active!=id) || !zarc_owns(&r->logical,(uint8_t)i,resource)) return reject(r,ZARC_DENIED);
    return r->resource(r->platform,resource,value)?reject(r,ZARC_UNAVAILABLE):ZARC_OK;
}
static int route_index(const struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource)
{
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) return i;
    return -1;
}
static enum zarc_result route_ready(struct zarc_native_app *r,int route,int *source,int *destination)
{
    if (!active(r)) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    if (route<0 || route>=r->route_count) return ZARC_DENIED;
    const struct zarc_native_route *binding=&r->routes[route];
    *source=find(r,binding->source); *destination=find(r,binding->destination);
    if (*source<0 || *destination<0 || !zarc_owns(&r->logical,(uint8_t)*source,binding->resource)) return ZARC_DENIED;
    if (r->logical.services[*destination].state!=ZARC_READY) return ZARC_UNAVAILABLE;
    return ZARC_OK;
}
static enum zarc_result decode_bound(struct zarc_native_app *r,int source,const uint8_t *p,size_t n,struct zarc_native_observation *o)
{
    enum zarc_result result=zarc_native_observation_decode(p,n,o);
    if (result!=ZARC_OK) return result;
    if (strcmp(o->producer,r->app[source].producer)) return ZARC_DENIED;
    if (o->epoch!=r->epoch || !o->generation) return ZARC_UNKNOWN;
    return ZARC_OK;
}
static enum zarc_result fresh(const struct zarc_native_app *r,int destination,const struct zarc_native_observation *o,uint32_t now)
{
    if (o->tick>now) return ZARC_INVALID;
    if (now-o->tick>r->app[destination].deadline_ms) return ZARC_EXPIRED;
    return ZARC_OK;
}
static enum zarc_result invoke_observation(struct zarc_native_app *r,int d,const struct zarc_native_observation *o,uint32_t now,bool isolated,uint32_t *completion)
{
    /* The selected typed profile defines 0=unknown, 1=available, 2=invalid.
     * This operational callback must never receive an unavailable value. */
    if (o->quality!=1) return reject(r,ZARC_UNAVAILABLE);
    r->busy=true; r->active=r->app[d].id;
    int callback=r->app[d].event(r->app[d].context,o);
    uint32_t end=r->clock_ms(r->platform); uint32_t misses=r->timing.misses;
    if (completion) *completion=end;
    if (end<now || zarc_measure(&r->timing,o->tick,end,r->app[d].deadline_ms)!=ZARC_OK) return fail(r);
    if (callback || r->timing.misses!=misses)
        return isolated?contain(r,(uint8_t)d):fail(r);
    r->active=0; r->busy=false;
    if (r->delivered!=UINT32_MAX) ++r->delivered;
    return ZARC_OK;
}
static enum zarc_result dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,bool isolated)
{
    if (!r) return ZARC_INVALID;
    int s,d;
    enum zarc_result result=route_ready(r,route_index(r,source,destination,resource),&s,&d);
    if (result!=ZARC_OK) return reject(r,result);
    struct zarc_native_observation o={0};
    result=decode_bound(r,s,p,n,&o);
    if (result!=ZARC_OK) return reject(r,result);
    if (r->generation[s]==UINT32_MAX || o.generation!=r->generation[s]+1) return reject(r,ZARC_UNKNOWN);
    if (o.quality!=1) return reject(r,ZARC_UNAVAILABLE);
    uint32_t now=r->clock_ms(r->platform);
    result=fresh(r,d,&o,now);
    if (result!=ZARC_OK) return reject(r,result);
    r->generation[s]=o.generation;
    return invoke_observation(r,d,&o,now,isolated,NULL);
}
enum zarc_result zarc_native_dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,false);
}
enum zarc_result zarc_native_dispatch_isolated(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,true);
}
static void count_one(uint32_t *value) { if (*value!=UINT32_MAX) ++*value; }
static void remove_pending(struct zarc_native_queue *q,uint8_t index)
{
    --q->streams[q->items[index].route].pending;
    for (uint8_t i=index+1;i<q->count;++i) q->items[i-1]=q->items[i];
    --q->count;
}
/* The watermark includes every observed lost or canceled generation. Recovery
 * requires a strictly newer, fresh, authorized snapshot, not an old value. */
static void invalidate_stream(struct zarc_native_queue *q,uint8_t route,uint32_t generation)
{
    struct zarc_native_stream_state *state=&q->streams[route];
    if (generation>state->floor) state->floor=generation;
    if (state->latest.generation>state->floor) state->floor=state->latest.generation;
    state->synchronized=false;
    for (uint8_t i=0;i<q->count;) {
        if (q->items[i].route!=route) { ++i; continue; }
        if (q->items[i].observation.generation>state->floor) state->floor=q->items[i].observation.generation;
        remove_pending(q,i); count_one(&q->canceled);
    }
}
static void invalidate_all(struct zarc_native_queue *q)
{
    for (uint8_t i=0;i<q->owner->route_count;++i) invalidate_stream(q,i,0);
}
static enum zarc_result queue_live(struct zarc_native_queue *q)
{
    if (!q || !q->owner || !q->capacity) return ZARC_INVALID;
    if (q->owner->busy) return ZARC_CONFLICT;
    if (!active(q->owner) || q->epoch!=q->owner->epoch || q->clock_fault) return ZARC_UNAVAILABLE;
    return ZARC_OK;
}
static bool queue_clock(struct zarc_native_queue *q,uint32_t *now)
{
    *now=q->owner->clock_ms(q->owner->platform);
    if (q->clock_seen && *now<q->last_clock) {
        q->clock_fault=true; invalidate_all(q); return false;
    }
    q->clock_seen=true; q->last_clock=*now; return true;
}
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *q,struct zarc_native_app *r,uint8_t capacity,const struct zarc_native_queue_limit *limits,size_t n)
{
    if (!q || !r || !r->logical.admitted || r->running || r->busy || r->started || r->faulted ||
        !capacity || capacity>ZARC_EVENT_CAPACITY || !limits || !n || n!=r->route_count) return ZARC_INVALID;
    uint8_t reserved[ZARC_NATIVE_ROUTES]={0}; unsigned sum=0;
    for (size_t i=0;i<n;++i) {
        int route=route_index(r,limits[i].source,limits[i].destination,limits[i].resource);
        if (route<0 || reserved[route] || !limits[i].capacity) return ZARC_INVALID;
        reserved[route]=limits[i].capacity; sum+=limits[i].capacity;
        if (sum>capacity) return ZARC_FULL;
    }
    memset(q,0,sizeof *q); q->owner=r; q->epoch=r->epoch; q->capacity=capacity;
    for (uint8_t i=0;i<r->route_count;++i) q->streams[i].limit=reserved[i];
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_cancel(struct zarc_native_queue *q)
{
    if (!q || !q->owner || !q->capacity) return ZARC_INVALID;
    if (q->owner->busy) return ZARC_CONFLICT;
    invalidate_all(q); return ZARC_OK;
}
enum zarc_result zarc_native_queue_reset(struct zarc_native_queue *q)
{
    if (!q || !q->owner || !q->capacity) return ZARC_INVALID;
    struct zarc_native_app *r=q->owner;
    if (r->running || r->started || r->faulted || r->busy || r->epoch<=q->epoch) return ZARC_CONFLICT;
    invalidate_all(q);
    for (uint8_t i=0;i<r->route_count;++i) {
        uint8_t limit=q->streams[i].limit;
        memset(&q->streams[i],0,sizeof q->streams[i]); q->streams[i].limit=limit;
    }
    q->epoch=r->epoch; q->clock_seen=q->clock_fault=false; q->last_clock=0;
    return ZARC_OK;
}
static enum zarc_result queue_input(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,
                                   int *route,int *dest,struct zarc_native_observation *o,uint32_t *now)
{
    enum zarc_result result=queue_live(q);
    if (result!=ZARC_OK) return result;
    struct zarc_native_app *r=q->owner; int s;
    *route=route_index(r,source,destination,resource);
    result=route_ready(r,*route,&s,dest);
    if (result!=ZARC_OK) return result;
    result=decode_bound(r,s,p,n,o);
    if (result!=ZARC_OK) return result;
    if (!queue_clock(q,now)) return ZARC_UNAVAILABLE;
    result=fresh(r,*dest,o,*now);
    if (result!=ZARC_OK || o->quality!=1) {
        invalidate_stream(q,(uint8_t)*route,o->generation);
        if (result==ZARC_EXPIRED) count_one(&q->expired);
        return result==ZARC_OK?ZARC_UNAVAILABLE:result;
    }
    return ZARC_OK;
}
/* Keep the last actual callback sample, including failures; no clock estimate.
 * On regressed callback completion the runtime has already failed closed. */
static enum zarc_result queue_invoke(struct zarc_native_queue *q,int route,int dest,const struct zarc_native_observation *o,uint32_t now)
{
    uint32_t end=now;
    enum zarc_result result=invoke_observation(q->owner,dest,o,now,true,&end);
    const struct zarc_native_route *binding=&q->owner->routes[route];
    q->last_sample=(struct zarc_native_dispatch_sample){binding->source,binding->destination,o->epoch,o->generation,
        o->tick,now,end,q->owner->app[dest].deadline_ms,binding->resource,q->count,result};
    q->sample_valid=true;
    if (end<now) {q->clock_fault=true;invalidate_all(q);}
    else q->last_clock=end;
    return result;
}
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    int route,d; struct zarc_native_observation o={0}; uint32_t now;
    enum zarc_result result=queue_input(q,source,destination,resource,p,n,&route,&d,&o,&now);
    if (result!=ZARC_OK) return result;
    struct zarc_native_stream_state *state=&q->streams[route];
    if (state->synchronized) return ZARC_CONFLICT;
    if (o.generation<=state->floor) return ZARC_UNKNOWN;
    result=queue_invoke(q,route,d,&o,now);
    if (result!=ZARC_OK) { invalidate_stream(q,(uint8_t)route,o.generation); return result; }
    state->latest=o; state->floor=o.generation; state->synchronized=true;
    return ZARC_OK;
}
static bool precedes(const struct zarc_native_queue *q,const struct zarc_native_pending *a,const struct zarc_native_pending *b)
{
    if (a->observation.tick!=b->observation.tick) return a->observation.tick<b->observation.tick;
    const struct zarc_native_route *x=&q->owner->routes[a->route],*y=&q->owner->routes[b->route];
    if (x->source!=y->source) return x->source<y->source;
    if (a->observation.generation!=b->observation.generation) return a->observation.generation<b->observation.generation;
    if (x->destination!=y->destination) return x->destination<y->destination;
    return x->resource<y->resource;
}
enum zarc_result zarc_native_queue_submit(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    int route,d; struct zarc_native_observation o={0}; uint32_t now;
    enum zarc_result result=queue_input(q,source,destination,resource,p,n,&route,&d,&o,&now);
    if (result!=ZARC_OK) return result;
    struct zarc_native_stream_state *state=&q->streams[route];
    if (!state->synchronized) { invalidate_stream(q,(uint8_t)route,o.generation); return ZARC_UNKNOWN; }
    uint32_t previous=state->latest.generation,tick=state->latest.tick;
    for (uint8_t i=0;i<q->count;++i) if (q->items[i].route==route) {
        previous=q->items[i].observation.generation; tick=q->items[i].observation.tick;
    }
    if (previous==UINT32_MAX || o.generation!=previous+1 || o.tick<tick) {
        invalidate_stream(q,(uint8_t)route,o.generation); return ZARC_UNKNOWN;
    }
    if (q->count==q->capacity || state->pending==state->limit) {
        count_one(&q->dropped); invalidate_stream(q,(uint8_t)route,o.generation); return ZARC_FULL;
    }
    const struct zarc_native_pending item={o,(uint8_t)route}; uint8_t i=q->count++;
    while (i && precedes(q,&item,&q->items[i-1])) { q->items[i]=q->items[i-1]; --i; }
    q->items[i]=item; ++state->pending;
    if (q->count>q->high_water) q->high_water=q->count;
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_dispatch(struct zarc_native_queue *q)
{
    enum zarc_result result=queue_live(q);
    if (result!=ZARC_OK) return result;
    if (!q->count) return ZARC_UNAVAILABLE;
    uint32_t now;
    if (!queue_clock(q,&now)) return ZARC_UNAVAILABLE;
    struct zarc_native_pending item=q->items[0]; remove_pending(q,0);
    struct zarc_native_stream_state *state=&q->streams[item.route]; int s,d;
    result=route_ready(q->owner,item.route,&s,&d);
    if (result==ZARC_OK && (!state->synchronized || state->latest.generation==UINT32_MAX ||
        item.observation.generation!=state->latest.generation+1)) result=ZARC_UNKNOWN;
    if (result==ZARC_OK) result=fresh(q->owner,d,&item.observation,now);
    if (result==ZARC_OK) result=queue_invoke(q,item.route,d,&item.observation,now);
    if (result!=ZARC_OK) {
        if (result==ZARC_EXPIRED) count_one(&q->expired);
        invalidate_stream(q,item.route,item.observation.generation); return result;
    }
    state->latest=item.observation; state->floor=item.observation.generation;
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_observe(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,struct zarc_native_observation *out)
{
    if (!out) return ZARC_INVALID;
    enum zarc_result result=queue_live(q);
    if (result!=ZARC_OK) return result;
    int route=route_index(q->owner,source,destination,resource),s,d;
    result=route_ready(q->owner,route,&s,&d);
    if (result!=ZARC_OK) return result;
    struct zarc_native_stream_state *state=&q->streams[route]; uint32_t now;
    if (!queue_clock(q,&now) || !state->synchronized) return ZARC_UNAVAILABLE;
    result=fresh(q->owner,d,&state->latest,now);
    if (result!=ZARC_OK) { invalidate_stream(q,(uint8_t)route,state->latest.generation); return result; }
    *out=state->latest; return ZARC_OK;
}
