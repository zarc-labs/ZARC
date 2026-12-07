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
/* A provider cannot be torn down while a dependent still needs cleanup. */
static bool stop_selected(struct zarc_native_app *r,uint16_t mask)
{
    bool ok=true;
    for (uint8_t n=r->count;n>0;--n) {
        uint8_t i=r->order[n-1]; uint16_t bit=(uint16_t)(1u<<i);
        if (!(mask&bit) || !(r->started&bit)) continue;
        bool held=false;
        for (uint8_t j=0;j<r->count;++j)
            if ((r->started&(1u<<j)) && (r->logical.services[j].dependencies&bit)) held=true;
        if (held || r->app[i].stop(r->app[i].context)) ok=false;
        else { r->started&=(uint16_t)~bit; r->logical.services[i].hardware_ready=false; }
    }
    return ok;
}
static bool stop_all(struct zarc_native_app *r)
{
    bool ok=stop_selected(r,(uint16_t)((1u<<r->count)-1u));
    zarc_stop(&r->logical); r->running=false; r->active=0; return ok;
}
static enum zarc_result fail(struct zarc_native_app *r)
{
    r->faulted=true; stop_all(r); r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
/* Scoped mode contains the failed service and every transitive dependent,
 * including quiescent ones. If cleanup is uncertain, fail closed globally.
 * Explicit stop/start is required for recovery; no implicit restart budget. */
static enum zarc_result fail_service(struct zarc_native_app *r,uint8_t service)
{
    uint16_t affected=(uint16_t)(1u<<service);
    for (uint8_t pass=0;pass<r->count;++pass)
        for (uint8_t i=0;i<r->count;++i)
            if (r->logical.services[i].dependencies&affected) affected|=(uint16_t)(1u<<i);
    for (uint8_t i=0;i<r->count;++i)
        if (affected&(1u<<i)) {
            r->logical.services[i].state=ZARC_FAULT;
            r->logical.services[i].hardware_ready=false;
        }
    r->active=0;
    if (!stop_selected(r,affected)) return fail(r);
    r->busy=false;
    return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result start(struct zarc_native_app *r,const uint32_t *budgets,struct zarc_timing *timing)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy || r->running || r->faulted || r->started || r->epoch==UINT32_MAX) return ZARC_CONFLICT;
    r->busy=true;
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n]; uint16_t bit=(uint16_t)(1u<<i);
        struct zarc_service *s=&r->logical.services[i]; s->hardware_ready=false;
        if (s->dependencies&~r->started) continue;
        r->started|=bit;
        const uint32_t begin=budgets?r->clock_ms(r->platform):0;
        int status=r->app[i].start(r->app[i].context);
        if (budgets) {
            const uint32_t end=r->clock_ms(r->platform), misses=timing->misses;
            if (zarc_measure(timing,begin,end,budgets[i])!=ZARC_OK || misses!=timing->misses) status=1;
        }
        if (status) {
            if (r->app[i].stop(r->app[i].context)) return fail(r);
            r->started&=(uint16_t)~bit;
            if (s->mandatory) return fail(r);
        } else s->hardware_ready=true;
    }
    if (zarc_start(&r->logical)!=ZARC_OK) return fail(r);
    r->running=true; r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_start(struct zarc_native_app *r) { return start(r,NULL,NULL); }
enum zarc_result zarc_native_start_timed(struct zarc_native_app *r,const struct zarc_native_start_budget *b,size_t n,struct zarc_timing *timing)
{
    if (!r || !r->logical.admitted || !b || !timing || n!=r->count) return ZARC_INVALID;
    uint32_t budgets[ZARC_MAX_SERVICES]={0};
    for (size_t i=0;i<n;++i) {
        const int index=find(r,b[i].id);
        if (index<0 || !b[i].deadline_ms || budgets[index]) return ZARC_INVALID;
        budgets[index]=b[i].deadline_ms;
    }
    if (timing->samples>UINT32_MAX-n || timing->misses>timing->samples) return ZARC_INVALID;
    return start(r,budgets,timing);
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
static enum zarc_result dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,bool scoped,bool snapshot)
{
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
    if (o.epoch!=r->epoch || !o.generation ||
        (snapshot ? o.generation<r->generation[s] :
         (r->generation[s]==UINT32_MAX || o.generation!=r->generation[s]+1))) return reject(r,ZARC_UNKNOWN);
    uint32_t now=r->clock_ms(r->platform);
    if (o.tick>now) return reject(r,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) return reject(r,ZARC_EXPIRED);
    r->busy=true; r->active=destination; r->generation[s]=o.generation;
    int callback=r->app[d].event(r->app[d].context,&o);
    uint32_t end=r->clock_ms(r->platform); uint32_t misses=r->timing.misses;
    if (zarc_measure(&r->timing,o.tick,end,r->app[d].deadline_ms)!=ZARC_OK || end<now || callback || r->timing.misses!=misses)
        return scoped?fail_service(r,(uint8_t)d):fail(r);
    r->active=0; r->busy=false;
    if (r->delivered!=UINT32_MAX) ++r->delivered;
    return ZARC_OK;
}
enum zarc_result zarc_native_dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,false,false);
}
enum zarc_result zarc_native_dispatch_scoped(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,true,false);
}
enum zarc_result zarc_native_dispatch_snapshot(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch(r,source,destination,resource,p,n,true,true);
}
