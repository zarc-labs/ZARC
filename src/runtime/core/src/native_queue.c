/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_queue.h"
#include <string.h>
static void count(struct zarc_native_queue *q,uint32_t *p) {
    if (*p!=UINT32_MAX) ++*p;
    else q->counter_saturated=true;
}
static int route_index(const struct zarc_native_app *r,uint32_t s,uint32_t d,uint8_t resource)
{
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==s && r->routes[i].destination==d && r->routes[i].resource==resource) return i;
    return -1;
}
static bool matches(const struct zarc_native_pending *p,const struct zarc_native_route *r)
{
    return p->source==r->source && p->destination==r->destination && p->resource==r->resource;
}
static uint32_t producer_generation(const struct zarc_native_app *r,uint32_t id)
{
    /* A source that is not a registered service has no recorded generation.
     * Indexing the lookup's -1 result would read outside the generation array. */
    const int s=zarc_native_app_find(r,id);
    return s<0?0u:r->generation[s];
}
static uint32_t previous(const struct zarc_native_queue *q,int route)
{
    return q->reserved_routes?q->generation[route]:
        producer_generation(q->app,q->app->routes[route].source);
}
static uint16_t all_routes(const struct zarc_native_app *r)
{
    return (uint16_t)((1u<<r->route_count)-1u);
}
static void remove_at(struct zarc_native_queue *q,uint8_t i)
{
    for (;i+1<q->count;++i) q->items[i]=q->items[i+1];
    --q->count;
}
static void invalidate(struct zarc_native_queue *q,int route,uint32_t floor)
{
    if (previous(q,route)>floor) floor=previous(q,route);
    if (floor>q->floor[route]) q->floor[route]=floor;
    q->invalid_routes|=(uint16_t)(1u<<route);
    for (uint8_t i=0;i<q->count;) {
        if (matches(&q->items[i],&q->app->routes[route])) {
            if (q->items[i].generation>q->floor[route]) q->floor[route]=q->items[i].generation;
            remove_at(q,i); count(q,&q->cancelled);
        }
        else ++i;
    }
}
static void invalidate_all(struct zarc_native_queue *q)
{
    for (uint8_t i=0;i<q->app->route_count;++i) invalidate(q,i,0);
}
static bool clock_read(struct zarc_native_queue *q,uint32_t *now)
{
    /* Match the runtime's platform-callback ownership boundary. */
    q->app->busy=true; q->app->active=0;
    *now=q->app->clock_ms(q->app->platform);
    q->app->busy=false;
    if (q->reserved_routes && q->clock_seen && *now<q->last_clock) {
        q->clock_fault=true; invalidate_all(q); return false;
    }
    q->clock_seen=true; q->last_clock=*now; return true;
}
static bool usable(const struct zarc_native_queue *q)
{
    return q && q->app && q->limit && q->app->running && !q->app->faulted && !q->app->busy &&
        (!q->reserved_routes || (q->epoch==q->app->epoch && !q->clock_fault));
}
static void reset_epoch_peaks(struct zarc_native_queue *q)
{
    q->epoch_high_water=0;
    memset(q->route_epoch_high_water,0,sizeof q->route_epoch_high_water);
}
static void sync_epoch(struct zarc_native_queue *q)
{
    if (!q->reserved_routes && q->epoch!=q->app->epoch) {
        while (q->count) { --q->count; count(q,&q->cancelled); }
        q->epoch=q->app->epoch; q->invalid_routes=0;
        memset(q->floor,0,sizeof q->floor); memset(q->generation,0,sizeof q->generation);
        reset_epoch_peaks(q);
    }
}
static enum zarc_result reject(struct zarc_native_queue *q,enum zarc_result r)
{
    if (q) count(q,&q->refused);
    return r;
}
static enum zarc_result init(struct zarc_native_queue *q,struct zarc_native_app *app,uint8_t limit,uint8_t per_source,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report,bool reserved)
{
    if (!q || !app || !app->logical.admitted || app->running || app->busy || app->started || app->faulted || !limit || limit>ZARC_EVENT_CAPACITY || !per_source || per_source>limit)
        return ZARC_INVALID;
    if (!policy || !report || !policy->limits || policy->count!=app->count ||
        (policy->fault_policy!=ZARC_NATIVE_FAIL_STOP && policy->fault_policy!=ZARC_NATIVE_CONTAIN_DEPENDENTS))
        return ZARC_INVALID;
    for (uint8_t i=0;i<app->count;++i) {
        unsigned matched_limits=0;
        for (size_t j=0;j<policy->count;++j) {
            const struct zarc_native_transition_limits *l=&policy->limits[j];
            if (l->id==app->app[i].id) {
                if (!l->start_ms || !l->stop_ms || !l->pause_ms || !l->resume_ms) return ZARC_INVALID;
                ++matched_limits;
            }
        }
        if (matched_limits!=1) return ZARC_INVALID;
    }
    /* ABI-1 generations are per producer, not per subscriber. Refuse fan-out
     * rather than let two subscribers silently share one cursor. */
    if (!reserved) for (uint8_t i=0;i<app->route_count;++i)
        for (uint8_t j=0;j<i;++j)
            if (app->routes[i].source==app->routes[j].source) return ZARC_CONFLICT;
    memset(q,0,sizeof *q); q->app=app; q->policy=policy; q->report=report;
    q->limit=limit; q->per_source=per_source; q->epoch=app->epoch;
    q->reserved_routes=reserved; q->invalid_routes=reserved?all_routes(app):0;
    for (uint8_t i=0;i<app->route_count;++i) q->route_capacity[i]=per_source;
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *q,struct zarc_native_app *app,uint8_t limit,uint8_t per_source,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report)
{
    return init(q,app,limit,per_source,policy,report,false);
}
enum zarc_result zarc_native_queue_init_routes(struct zarc_native_queue *q,struct zarc_native_app *app,uint8_t limit,const struct zarc_native_route_limit *limits,size_t n,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report)
{
    if (!app || !limits || !n || n!=app->route_count || n>ZARC_NATIVE_ROUTES || app->started || app->faulted) return ZARC_INVALID;
    uint8_t capacities[ZARC_NATIVE_ROUTES]={0}; unsigned total=0;
    for (size_t i=0;i<n;++i) {
        int route=route_index(app,limits[i].source,limits[i].destination,limits[i].resource);
        if (route<0 || capacities[route] || !limits[i].capacity) return ZARC_INVALID;
        capacities[route]=limits[i].capacity; total+=limits[i].capacity;
        if (total>limit) return ZARC_FULL;
    }
    enum zarc_result result=init(q,app,limit,limit,policy,report,true);
    if (result==ZARC_OK) memcpy(q->route_capacity,capacities,sizeof capacities);
    return result;
}
enum zarc_result zarc_native_queue_set_core_routes(struct zarc_native_queue *q,uint16_t mask,uint8_t burst)
{
    if (!q || !q->app || !q->reserved_routes || !mask || !burst ||
        burst>ZARC_EVENT_CAPACITY || (mask&~all_routes(q->app)) ||
        mask==all_routes(q->app)) return ZARC_INVALID;
    if (q->app->running || q->app->started || q->app->busy || q->app->faulted ||
        q->count || q->core_routes || q->epoch!=q->app->epoch) return ZARC_CONFLICT;
    q->core_routes=mask; q->core_burst_limit=burst; q->core_burst_used=0;
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_reset(struct zarc_native_queue *q)
{
    if (!q || !q->app || !q->reserved_routes) return ZARC_INVALID;
    if (q->app->running || q->app->started || q->app->faulted || q->app->busy || q->app->epoch<=q->epoch) return ZARC_CONFLICT;
    invalidate_all(q);
    q->epoch=q->app->epoch; q->invalid_routes=all_routes(q->app);
    memset(q->floor,0,sizeof q->floor); memset(q->generation,0,sizeof q->generation);
    memset(q->latest,0,sizeof q->latest);
    reset_epoch_peaks(q);
    q->clock_seen=q->clock_fault=q->sample_valid=false; q->last_clock=0;
    q->core_burst_used=0;
    return ZARC_OK;
}
enum zarc_result zarc_native_enqueue(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *wire,size_t size)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    struct zarc_native_app *r=q->app;
    const int s=zarc_native_app_find(r,source),d=zarc_native_app_find(r,destination);
    if (s<0 || d<0 || !zarc_owns(&r->logical,(uint8_t)s,resource)) return reject(q,ZARC_DENIED);
    if (r->logical.services[d].state!=ZARC_READY) return reject(q,ZARC_UNAVAILABLE);
    const int route=route_index(r,source,destination,resource);
    if (route<0) return reject(q,ZARC_DENIED);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(wire,size,&o);
    if (result!=ZARC_OK) return reject(q,result);
    if (strcmp(o.producer,r->app[s].producer)) return reject(q,ZARC_DENIED);
    if (o.epoch!=q->epoch) return reject(q,ZARC_UNKNOWN);
    uint32_t now;
    if (!clock_read(q,&now)) return reject(q,ZARC_UNAVAILABLE);
    if (q->invalid_routes&(1u<<route)) {
        if (o.generation>q->floor[route]) q->floor[route]=o.generation;
        return reject(q,ZARC_UNKNOWN);
    }
    uint32_t prev=previous(q,route), last_tick=q->reserved_routes?q->latest[route].tick:0; unsigned pending=0;
    for (uint8_t i=0;i<q->count;++i) if (matches(&q->items[i],&r->routes[route])) {
        if (q->items[i].generation>prev) { prev=q->items[i].generation; last_tick=q->items[i].tick; }
        ++pending;
    }
    if (o.generation<=prev) {
        if (q->reserved_routes) { invalidate(q,route,o.generation); return reject(q,ZARC_UNKNOWN); }
        return reject(q,ZARC_CONFLICT);
    }
    if (prev==UINT32_MAX || o.generation!=prev+1 || ((pending || q->reserved_routes) && o.tick<last_tick)) {
        invalidate(q,route,o.generation); return reject(q,ZARC_UNKNOWN);
    }
    if (o.quality!=ZARC_OBSERVATION_GOOD) {
        invalidate(q,route,o.generation); return reject(q,ZARC_UNAVAILABLE);
    }
    if (o.tick>now) return reject(q,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) { count(q,&q->expired); invalidate(q,route,o.generation); return reject(q,ZARC_EXPIRED); }
    if (q->count==q->limit || pending==q->route_capacity[route]) {
        if (q->reserved_routes) { count(q,&q->dropped); invalidate(q,route,o.generation); }
        return reject(q,ZARC_FULL);
    }
    uint8_t i=q->count++;
    while (i) {
        const struct zarc_native_pending *p=&q->items[i-1];
        if (p->tick<o.tick || (p->tick==o.tick && (p->source<source ||
            (p->source==source && (p->generation<o.generation ||
             (p->generation==o.generation && (p->destination<destination ||
              (p->destination==destination && p->resource<=resource)))))))) break;
        q->items[i]=*p; --i;
    }
    struct zarc_native_pending *p=&q->items[i];
    p->source=source; p->destination=destination; p->epoch=o.epoch; p->generation=o.generation;
    p->tick=o.tick; p->resource=resource; p->size=size; memcpy(p->wire,wire,size);
    if (q->count>q->high_water) q->high_water=q->count;
    if (q->count>q->epoch_high_water) q->epoch_high_water=q->count;
    ++pending;
    if (pending>q->route_high_water[route]) q->route_high_water[route]=(uint8_t)pending;
    if (pending>q->route_epoch_high_water[route]) q->route_epoch_high_water[route]=(uint8_t)pending;
    count(q,&q->admitted);
    return ZARC_OK;
}
static enum zarc_result dispatch_reserved(struct zarc_native_queue *q,int route,const uint8_t *wire,size_t size,bool snapshot)
{
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(wire,size,&o);
    if (result!=ZARC_OK) return result;
    const struct zarc_native_route *binding=&q->app->routes[route];
    struct zarc_native_callback_sample sample={0};
    uint32_t now;
    if (!clock_read(q,&now)) return ZARC_UNAVAILABLE;
    result=zarc_native_dispatch_route_checked(q->app,binding->source,binding->destination,binding->resource,wire,size,q->policy,q->report,&q->generation[route],snapshot,now,&sample);
    if (sample.attempted) {
        int d=zarc_native_app_find(q->app,binding->destination);
        /* An unregistered destination has no declared deadline to report. */
        uint32_t deadline=d<0?0u:q->app->app[d].deadline_ms;
        q->last_sample=(struct zarc_native_dispatch_sample){binding->source,binding->destination,o.epoch,o.generation,o.tick,sample.begin_ms,sample.end_ms,deadline,binding->resource,q->count,result};
        q->sample_valid=true; q->last_clock=sample.end_ms;
    }
    if (sample.clock_regressed) { q->clock_fault=true; invalidate_all(q); }
    if (result==ZARC_OK) q->latest[route]=o;
    else invalidate(q,route,o.generation);
    return result;
}
enum zarc_result zarc_native_run_next(struct zarc_native_queue *q)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    if (!q->count) return reject(q,ZARC_UNAVAILABLE);
    uint8_t selected=0;
    if (q->core_routes) {
        int core=-1,bulk=-1;
        for (uint8_t i=0;i<q->count;++i) {
            const struct zarc_native_pending *item=&q->items[i];
            int route=route_index(q->app,item->source,item->destination,item->resource);
            if (route<0) return reject(q,ZARC_DENIED);
            if (q->core_routes&(1u<<route)) {
                if (core<0) core=i;
            } else if (bulk<0) bulk=i;
        }
        if (core>=0 && (bulk<0 || q->core_burst_used<q->core_burst_limit)) {
            selected=(uint8_t)core;
            if (q->core_burst_used<q->core_burst_limit) ++q->core_burst_used;
        } else if (bulk>=0) {
            selected=(uint8_t)bulk; q->core_burst_used=0;
        }
    }
    struct zarc_native_pending p=q->items[selected]; remove_at(q,selected);
    const int route=route_index(q->app,p.source,p.destination,p.resource);
    if (route<0) { count(q,&q->failed_dispatch); return reject(q,ZARC_DENIED); }
    const enum zarc_result result=q->reserved_routes?
        dispatch_reserved(q,route,p.wire,p.size,false):
        zarc_native_dispatch_checked(q->app,p.source,p.destination,p.resource,p.wire,p.size,q->policy,q->report);
    if (result!=ZARC_OK) {
        count(q,&q->failed_dispatch);
        if (result==ZARC_EXPIRED) count(q,&q->expired);
        invalidate(q,route,p.generation);
        return reject(q,result);
    }
    count(q,&q->completed);
    return result;
}
enum zarc_result zarc_native_queue_cancel(struct zarc_native_queue *q)
{
    if (!q || !q->app || !q->limit) return ZARC_INVALID;
    if (q->app->busy) return ZARC_CONFLICT;
    sync_epoch(q);
    if (q->reserved_routes) {
        for (uint8_t i=0;i<q->app->route_count;++i) invalidate(q,i,0);
    } else while (q->count) {
        const struct zarc_native_pending *p=&q->items[0];
        const int route=route_index(q->app,p->source,p->destination,p->resource);
        if (route<0) { remove_at(q,0); count(q,&q->cancelled); }
        else invalidate(q,route,p->generation);
    }
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *wire,size_t size)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    const int s=zarc_native_app_find(q->app,source), d=zarc_native_app_find(q->app,destination), route=route_index(q->app,source,destination,resource);
    /* Quiescence denies new snapshot work before reading the clock or
     * changing recovery floors. A snapshot is not a maintenance exception. */
    if (s<0 || d<0 || route<0 || !zarc_owns(&q->app->logical,(uint8_t)s,resource)) return reject(q,ZARC_DENIED);
    if (q->app->logical.services[d].state!=ZARC_READY) return reject(q,ZARC_UNAVAILABLE);
    if (!(q->invalid_routes&(1u<<route))) return reject(q,ZARC_CONFLICT);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(wire,size,&o);
    if (result!=ZARC_OK) return reject(q,result);
    if (strcmp(o.producer,q->app->app[s].producer)) return reject(q,ZARC_DENIED);
    if (o.epoch!=q->epoch || o.generation<q->floor[route] || (q->reserved_routes && o.generation==q->floor[route])) return reject(q,ZARC_UNKNOWN);
    result=q->reserved_routes?
        dispatch_reserved(q,route,wire,size,true):
        zarc_native_dispatch_snapshot_checked(q->app,source,destination,resource,wire,size,q->policy,q->report);
    if (result!=ZARC_OK) { if (result==ZARC_EXPIRED) count(q,&q->expired); return reject(q,result); }
    q->invalid_routes&=(uint16_t)~(1u<<route); q->floor[route]=0;
    return ZARC_OK;
}
enum zarc_result zarc_native_queue_advance_and_observe(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,struct zarc_native_observation *out)
{
    if (!out || !q || !q->reserved_routes) return reject(q,ZARC_INVALID);
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    int route=route_index(q->app,source,destination,resource),s=zarc_native_app_find(q->app,source),d=zarc_native_app_find(q->app,destination);
    if (route<0 || s<0 || d<0) return reject(q,ZARC_DENIED);
    uint32_t now;
    if (!clock_read(q,&now) || (q->invalid_routes&(1u<<route))) return reject(q,ZARC_UNAVAILABLE);
    if (!zarc_owns(&q->app->logical,(uint8_t)s,resource) || q->app->logical.services[d].state!=ZARC_READY) {
        invalidate(q,route,0); return reject(q,ZARC_UNAVAILABLE);
    }
    if (q->latest[route].tick>now || now-q->latest[route].tick>q->app->app[d].deadline_ms) {
        count(q,&q->expired); invalidate(q,route,0); return reject(q,ZARC_EXPIRED);
    }
    *out=q->latest[route]; return ZARC_OK;
}

enum zarc_result zarc_native_queue_metrics_read(const struct zarc_native_queue *q,struct zarc_native_queue_metrics *out)
{
    if (!q || !out || !q->app || !q->limit) return ZARC_INVALID;
    if (!usable(q) || q->epoch!=q->app->epoch) return ZARC_UNAVAILABLE;
    struct zarc_native_queue_metrics sample={0};
    sample.epoch=q->epoch;
    sample.refused=q->refused; sample.expired=q->expired;
    sample.cancelled=q->cancelled; sample.dropped=q->dropped;
    sample.admitted=q->admitted; sample.completed=q->completed;
    sample.failed_dispatch=q->failed_dispatch;
    sample.counter_saturated=q->counter_saturated;
    sample.capacity=q->limit; sample.pending=q->count;
    sample.lifetime_peak=(uint8_t)q->high_water; sample.epoch_peak=q->epoch_high_water;
    sample.route_count=q->app->route_count;
    for (uint8_t i=0;i<sample.route_count;++i) {
        const struct zarc_native_route *route=&q->app->routes[i];
        struct zarc_native_route_occupancy *row=&sample.routes[i];
        row->source=route->source; row->destination=route->destination; row->resource=route->resource;
        /* Legacy mode has a per-source limit, reserved mode a per-route
         * reservation. Legacy fan-out is refused by initialization. */
        row->capacity=q->route_capacity[i];
        row->lifetime_peak=q->route_high_water[i];
        row->epoch_peak=q->route_epoch_high_water[i];
        for (uint8_t j=0;j<q->count;++j)
            if (matches(&q->items[j],route)) ++row->pending;
    }
    *out=sample;
    return ZARC_OK;
}
