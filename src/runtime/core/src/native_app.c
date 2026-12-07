/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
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
/* A failed stop retains its claim and every still-started prerequisite.
 * Reverse topological traversal propagates the hold transitively. Never
 * tear down a provider while a dependent may still be executing. */
static bool stop_selected(struct zarc_native_app *r,uint16_t selected,uint16_t blocked)
{
    bool ok=true;
    for (uint8_t n=r->count;n>0;--n) {
        uint8_t i=r->order[n-1]; uint16_t bit=(uint16_t)(1u<<i);
        if (!(r->started&selected&bit)) continue;
        if ((blocked&bit) || r->app[i].stop(r->app[i].context)) {
            blocked|=r->logical.services[i].dependencies;
            ok=false;
        } else {
            r->started&=(uint16_t)~bit;
            r->logical.services[i].hardware_ready=false;
        }
    }
    return ok;
}
static bool stop_all(struct zarc_native_app *r,uint16_t blocked)
{
    bool ok=stop_selected(r,r->started,blocked);
    zarc_stop(&r->logical); r->running=false; r->active=0; return ok;
}
static enum zarc_result fail_blocked(struct zarc_native_app *r,uint16_t blocked)
{
    r->faulted=true; stop_all(r,blocked); r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result fail(struct zarc_native_app *r) { return fail_blocked(r,0); }
static bool startup_in_time(struct zarc_native_app *r,uint32_t begin,uint32_t *previous,uint32_t budget)
{
    if (!budget) return true; /* legacy caller: no transition window supplied */
    const uint32_t now=r->clock_ms(r->platform);
    if (now<*previous || now-begin>budget) return false;
    *previous=now; return true;
}
static enum zarc_result start_with_window(struct zarc_native_app *r,uint32_t budget)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy || r->running || r->faulted || r->started || r->epoch==UINT32_MAX) return ZARC_CONFLICT;
    r->busy=true;
    const uint32_t begin=budget?r->clock_ms(r->platform):0;
    uint32_t previous=begin;
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n]; uint16_t bit=(uint16_t)(1u<<i);
        struct zarc_service *s=&r->logical.services[i]; s->hardware_ready=false;
        if (s->dependencies&~r->started) continue;
        if (!startup_in_time(r,begin,&previous,budget)) return fail(r);
        r->started|=bit;
        int status=r->app[i].start(r->app[i].context);
        if (!startup_in_time(r,begin,&previous,budget)) return fail(r);
        if (status) {
            /* A failed cleanup is not retried implicitly in the same start. */
            if (r->app[i].stop(r->app[i].context)) return fail_blocked(r,bit);
            r->started&=(uint16_t)~bit;
            if (s->mandatory) return fail(r);
        } else s->hardware_ready=true;
    }
    if (zarc_start(&r->logical)!=ZARC_OK || !startup_in_time(r,begin,&previous,budget)) return fail(r);
    r->running=true; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_start(struct zarc_native_app *r) { return start_with_window(r,0); }
enum zarc_result zarc_native_start_timed(struct zarc_native_app *r,uint32_t startup_window_ms)
{
    if (!startup_window_ms) return ZARC_INVALID;
    return start_with_window(r,startup_window_ms);
}
enum zarc_result zarc_native_stop(struct zarc_native_app *r)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    r->busy=true;
    if (!stop_all(r,0) || r->epoch==UINT32_MAX) { r->faulted=true; r->busy=false; return ZARC_UNAVAILABLE; }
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
    /* Do not let a synchronous platform broker reenter lifecycle/dispatch or
     * recursively use the current service's authority. Restore owner context. */
    const bool busy=r->busy; const uint32_t owner=r->active;
    r->busy=true; r->active=0;
    const int status=r->resource(r->platform,resource,value);
    r->active=owner; r->busy=busy;
    return status?reject(r,ZARC_UNAVAILABLE):ZARC_OK;
}
static enum zarc_result contain(struct zarc_native_app *r,uint8_t failed)
{
    /* Compute the dependency closure, including quiescent dependents. */
    uint16_t affected=(uint16_t)(1u<<failed);
    for (uint8_t n=0;n<r->count;++n)
        for (uint8_t i=0;i<r->count;++i)
            if (r->logical.services[i].dependencies&affected) affected|=(uint16_t)(1u<<i);
    r->active=0;
    for (uint8_t i=0;i<r->count;++i)
        if (affected&(1u<<i)) r->logical.services[i].state=ZARC_FAULT;
    if (!stop_selected(r,affected,0)) {
        /* Uncertain cleanup: fail closed; explicit stop may retry later. */
        r->faulted=true; r->running=false; zarc_stop(&r->logical);
    }
    r->busy=false;
    return reject(r,ZARC_UNAVAILABLE);
}
enum zarc_result zarc_native_dispatch_policy(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,enum zarc_native_fault_policy policy)
{
    if (policy!=ZARC_NATIVE_STOP_ALL && policy!=ZARC_NATIVE_CONTAIN) return reject(r,ZARC_INVALID);
    if (!active(r)) return reject(r,ZARC_UNAVAILABLE);
    if (r->busy) return reject(r,ZARC_CONFLICT);
    const int s=find(r,source),d=find(r,destination);
    if (s<0 || d<0 || !zarc_owns(&r->logical,(uint8_t)s,resource)) return reject(r,ZARC_DENIED);
    if (r->logical.services[d].state!=ZARC_READY) return reject(r,ZARC_UNAVAILABLE);
    bool allowed=false;
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) allowed=true;
    if (!allowed) return reject(r,ZARC_DENIED);
    struct zarc_native_observation o={0}; enum zarc_result result=zarc_native_observation_decode(p,n,&o);
    if (result!=ZARC_OK) return reject(r,result);
    if (strcmp(o.producer,r->app[s].producer)) return reject(r,ZARC_DENIED);
    if (o.epoch!=r->epoch || r->generation[s]==UINT32_MAX || o.generation!=r->generation[s]+1) return reject(r,ZARC_UNKNOWN);
    uint32_t now=r->clock_ms(r->platform);
    if (o.tick>now) return reject(r,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) return reject(r,ZARC_EXPIRED);
    r->busy=true; r->active=destination; r->generation[s]=o.generation;
    int callback=r->app[d].event(r->app[d].context,&o);
    uint32_t end=r->clock_ms(r->platform); uint32_t misses=r->timing.misses;
    /* A nonmonotonic or unrecordable clock invalidates global timing trust;
     * it is not evidence that a single destination caused the failure. */
    if (end<now || zarc_measure(&r->timing,o.tick,end,r->app[d].deadline_ms)!=ZARC_OK) return fail(r);
    if (callback || r->timing.misses!=misses)
        return policy==ZARC_NATIVE_CONTAIN?contain(r,(uint8_t)d):fail(r);
    r->active=0; r->busy=false;
    if (r->delivered!=UINT32_MAX) ++r->delivered;
    return ZARC_OK;
}
enum zarc_result zarc_native_dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return zarc_native_dispatch_policy(r,source,destination,resource,p,n,ZARC_NATIVE_STOP_ALL);
}
