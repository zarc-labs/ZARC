/* SPDX-License-Identifier: MIT */
#include "zarc/native_queue.h"
#include <string.h>
static void count(uint32_t *p) { if (*p!=UINT32_MAX) ++*p; }
static int find(const struct zarc_native_app *r,uint32_t id)
{
    for (uint8_t i=0;i<r->count;++i) if (r->app[i].id==id) return i;
    return -1;
}
static void remove_at(struct zarc_native_queue *q,uint8_t i)
{
    for (;i+1<q->count;++i) q->items[i]=q->items[i+1];
    --q->count;
}
static void invalidate(struct zarc_native_queue *q,int source,uint32_t floor)
{
    if (floor>q->floor[source]) q->floor[source]=floor;
    q->invalid_sources|=(uint16_t)(1u<<source);
    for (uint8_t i=0;i<q->count;) {
        if (q->items[i].source==q->app->app[source].id) {
            if (q->items[i].generation>q->floor[source]) q->floor[source]=q->items[i].generation;
            remove_at(q,i); count(&q->cancelled);
        }
        else ++i;
    }
}
static bool usable(const struct zarc_native_queue *q)
{
    return q && q->app && q->limit && q->app->running && !q->app->faulted && !q->app->busy;
}
static void sync_epoch(struct zarc_native_queue *q)
{
    if (q->epoch!=q->app->epoch) {
        while (q->count) { --q->count; count(&q->cancelled); }
        q->epoch=q->app->epoch; q->invalid_sources=0; memset(q->floor,0,sizeof q->floor);
    }
}
static enum zarc_result reject(struct zarc_native_queue *q,enum zarc_result r)
{
    if (q) count(&q->refused);
    return r;
}
enum zarc_result zarc_native_queue_init(struct zarc_native_queue *q,struct zarc_native_app *app,uint8_t limit,uint8_t per_source,const struct zarc_native_lifecycle_policy *policy,struct zarc_native_transition_report *report)
{
    if (!q || !app || !app->logical.admitted || app->running || app->busy || !limit || limit>ZARC_EVENT_CAPACITY || !per_source || per_source>limit)
        return ZARC_INVALID;
    if (!policy || !report || !policy->limits || policy->count!=app->count ||
        (policy->fault_policy!=ZARC_NATIVE_FAIL_STOP && policy->fault_policy!=ZARC_NATIVE_CONTAIN_DEPENDENTS))
        return ZARC_INVALID;
    for (uint8_t i=0;i<app->count;++i) {
        unsigned matches=0;
        for (size_t j=0;j<policy->count;++j) {
            const struct zarc_native_transition_limits *l=&policy->limits[j];
            if (l->id==app->app[i].id) {
                if (!l->start_ms || !l->stop_ms || !l->pause_ms || !l->resume_ms) return ZARC_INVALID;
                ++matches;
            }
        }
        if (matches!=1) return ZARC_INVALID;
    }
    /* ABI-1 generations are per producer, not per subscriber. Refuse fan-out
     * rather than let two subscribers silently share one cursor. */
    for (uint8_t i=0;i<app->route_count;++i)
        for (uint8_t j=0;j<i;++j)
            if (app->routes[i].source==app->routes[j].source) return ZARC_CONFLICT;
    memset(q,0,sizeof *q); q->app=app; q->policy=policy; q->report=report;
    q->limit=limit; q->per_source=per_source; q->epoch=app->epoch;
    return ZARC_OK;
}
enum zarc_result zarc_native_enqueue(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *wire,size_t size)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    struct zarc_native_app *r=q->app;
    const int s=find(r,source),d=find(r,destination);
    if (s<0 || d<0 || !zarc_owns(&r->logical,(uint8_t)s,resource)) return reject(q,ZARC_DENIED);
    if (r->logical.services[d].state!=ZARC_READY) return reject(q,ZARC_UNAVAILABLE);
    bool route=false;
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) route=true;
    if (!route) return reject(q,ZARC_DENIED);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(wire,size,&o);
    if (result!=ZARC_OK) return reject(q,result);
    if (strcmp(o.producer,r->app[s].producer)) return reject(q,ZARC_DENIED);
    if (o.epoch!=q->epoch) return reject(q,ZARC_UNKNOWN);
    if (q->invalid_sources&(1u<<s)) {
        if (o.generation>q->floor[s]) q->floor[s]=o.generation;
        return reject(q,ZARC_UNKNOWN);
    }
    uint32_t prev=r->generation[s], last_tick=0; unsigned pending=0;
    for (uint8_t i=0;i<q->count;++i) if (q->items[i].source==source) {
        if (q->items[i].generation>prev) { prev=q->items[i].generation; last_tick=q->items[i].tick; }
        ++pending;
    }
    if (o.generation<=prev) return reject(q,ZARC_CONFLICT);
    if (prev==UINT32_MAX || o.generation!=prev+1 || (pending && o.tick<last_tick)) {
        invalidate(q,s,o.generation); return reject(q,ZARC_UNKNOWN);
    }
    if (o.quality!=1) {
        invalidate(q,s,o.generation); return reject(q,ZARC_UNAVAILABLE);
    }
    const uint32_t now=r->clock_ms(r->platform);
    if (o.tick>now) return reject(q,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) { count(&q->expired); invalidate(q,s,o.generation); return reject(q,ZARC_EXPIRED); }
    if (q->count==q->limit || pending==q->per_source) return reject(q,ZARC_FULL);
    uint8_t i=q->count++;
    while (i) {
        const struct zarc_native_pending *p=&q->items[i-1];
        if (p->tick<o.tick || (p->tick==o.tick && p->source<=source)) break;
        q->items[i]=*p; --i;
    }
    struct zarc_native_pending *p=&q->items[i];
    p->source=source; p->destination=destination; p->epoch=o.epoch; p->generation=o.generation;
    p->tick=o.tick; p->resource=resource; p->size=size; memcpy(p->wire,wire,size);
    if (q->count>q->high_water) q->high_water=q->count;
    return ZARC_OK;
}
enum zarc_result zarc_native_run_next(struct zarc_native_queue *q)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    if (!q->count) return ZARC_UNAVAILABLE;
    struct zarc_native_pending p=q->items[0]; remove_at(q,0);
    const enum zarc_result result=zarc_native_dispatch_checked(q->app,p.source,p.destination,p.resource,p.wire,p.size,q->policy,q->report);
    if (result!=ZARC_OK) {
        if (result==ZARC_EXPIRED) count(&q->expired);
        const int source=find(q->app,p.source);
        if (source>=0) invalidate(q,source,p.generation);
        return reject(q,result);
    }
    return result;
}
void zarc_native_queue_cancel(struct zarc_native_queue *q)
{
    if (!q || !q->app || q->app->busy) return;
    sync_epoch(q);
    while (q->count) {
        const int source=find(q->app,q->items[0].source);
        if (source<0) { remove_at(q,0); count(&q->cancelled); }
        else invalidate(q,source,q->items[0].generation);
    }
}
enum zarc_result zarc_native_queue_snapshot(struct zarc_native_queue *q,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *wire,size_t size)
{
    if (!usable(q)) return reject(q,ZARC_UNAVAILABLE);
    sync_epoch(q);
    const int s=find(q->app,source);
    if (s<0) return reject(q,ZARC_DENIED);
    if (!(q->invalid_sources&(1u<<s))) return reject(q,ZARC_CONFLICT);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(wire,size,&o);
    if (result!=ZARC_OK) return reject(q,result);
    if (o.epoch!=q->epoch || o.generation<q->floor[s]) return reject(q,ZARC_UNKNOWN);
    result=zarc_native_dispatch_snapshot_checked(q->app,source,destination,resource,wire,size,q->policy,q->report);
    if (result!=ZARC_OK) return reject(q,result);
    q->invalid_sources&=(uint16_t)~(1u<<s); q->floor[s]=0;
    return ZARC_OK;
}
