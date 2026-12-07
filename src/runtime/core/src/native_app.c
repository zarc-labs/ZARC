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
    *state=r->logical.admitted?r->logical.services[i].state:ZARC_STOPPED; return ZARC_OK;
}
struct transition_context {
    struct zarc_native_lifecycle_budget budget[ZARC_MAX_SERVICES];
    struct zarc_native_transition_report *report;
    uint32_t last;
    bool seen;
};
static enum zarc_result prepare(struct zarc_native_app *r,const struct zarc_native_lifecycle_budget *budget,
    size_t count,struct zarc_native_transition_report *report,struct transition_context *ctx)
{
    if (!r || !r->logical.admitted || !budget || !report || count!=r->count) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    uint16_t seen=0;
    for (size_t n=0;n<count;++n) {
        int i=find(r,budget[n].id);
        if (i<0 || (seen&(1u<<i)) || !budget[n].start_ms || !budget[n].stop_ms ||
            !budget[n].pause_ms || !budget[n].resume_ms) return ZARC_INVALID;
        ctx->budget[i]=budget[n]; seen|=(uint16_t)(1u<<i);
    }
    ctx->report=report; ctx->seen=false; report->count=0; return ZARC_OK;
}
static bool transition_callback(struct zarc_native_app *r,uint8_t i,enum zarc_native_transition_kind kind,
    struct transition_context *ctx)
{
    const struct zarc_native_descriptor *d=&r->app[i];
    int (*callback)(void *)=NULL;
    uint32_t deadline=0;
    switch (kind) {
    case ZARC_NATIVE_START: callback=d->start; if (ctx) deadline=ctx->budget[i].start_ms; break;
    case ZARC_NATIVE_STOP: callback=d->stop; if (ctx) deadline=ctx->budget[i].stop_ms; break;
    case ZARC_NATIVE_PAUSE: callback=d->pause; if (ctx) deadline=ctx->budget[i].pause_ms; break;
    case ZARC_NATIVE_RESUME: callback=d->resume; if (ctx) deadline=ctx->budget[i].resume_ms; break;
    default: return false;
    }
    if (!ctx) return callback(d->context)==0;
    if (ctx->report->count==ZARC_NATIVE_TRANSITION_SAMPLES) return false;
    uint32_t release=r->clock_ms(r->platform);
    int status=callback(d->context);
    uint32_t complete=r->clock_ms(r->platform);
    bool valid=complete>=release && (!ctx->seen || release>=ctx->last);
    bool met=valid && complete-release<=deadline;
    ctx->report->samples[ctx->report->count++]=(struct zarc_native_transition_sample){
        d->id,release,complete,deadline,kind,status,valid,met};
    if (!ctx->seen || complete>ctx->last) ctx->last=complete;
    ctx->seen=true;
    return status==0 && met;
}
/* Keep prerequisites of failed teardown callbacks reserved. A separate
 * branch can be stopped without pretending that the failed branch is clean. */
static bool stop_selected(struct zarc_native_app *r,uint16_t mask,uint16_t skip,struct transition_context *ctx)
{
    bool ok=true;
    for (uint8_t n=r->count;n>0;--n) {
        uint8_t i=r->order[n-1]; uint16_t bit=(uint16_t)(1u<<i);
        if (!(r->started&mask&bit)) continue;
        bool needed=false;
        for (uint8_t j=0;j<r->count;++j)
            if ((r->started&(1u<<j)) && (r->logical.services[j].dependencies&bit)) needed=true;
        if (needed || (skip&bit) || !transition_callback(r,i,ZARC_NATIVE_STOP,ctx)) ok=false;
        else r->started&=(uint16_t)~bit;
    }
    return ok;
}
static bool stop_all(struct zarc_native_app *r,uint16_t skip,struct transition_context *ctx)
{
    bool ok=stop_selected(r,UINT16_MAX,skip,ctx);
    zarc_stop(&r->logical);
    for (uint8_t i=0;i<r->count;++i) {
        r->logical.services[i].hardware_ready=false;
        if (r->started&(1u<<i)) r->logical.services[i].state=ZARC_FAULT;
    }
    r->running=false; r->active=0; return ok;
}
static enum zarc_result fail(struct zarc_native_app *r,uint16_t skip,struct transition_context *ctx)
{
    r->faulted=true; stop_all(r,skip,ctx); r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
/* The existing mandatory-service policy is fail-closed. Optional failure
 * may degrade only its transitive dependents; recover by explicit stop/start. */
static enum zarc_result isolate(struct zarc_native_app *r,uint8_t failed,struct transition_context *ctx)
{
    uint16_t affected=(uint16_t)(1u<<failed);
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n];
        if (r->logical.services[i].dependencies&affected) affected|=(uint16_t)(1u<<i);
    }
    for (uint8_t i=0;i<r->count;++i)
        if ((affected&(1u<<i)) && r->logical.services[i].mandatory) return fail(r,0,ctx);
    /* Invalidate the affected branch before invoking any cleanup callbacks. */
    for (uint8_t i=0;i<r->count;++i) if (affected&(1u<<i)) {
        r->logical.services[i].state=ZARC_FAULT;
        r->logical.services[i].hardware_ready=false;
    }
    r->active=0;
    (void)stop_selected(r,affected,0,ctx);
    r->busy=false; return reject(r,ZARC_UNAVAILABLE);
}
static enum zarc_result start_impl(struct zarc_native_app *r,struct transition_context *ctx)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy || r->running || r->faulted || r->started || r->epoch==UINT32_MAX) return ZARC_CONFLICT;
    r->busy=true;
    for (uint8_t n=0;n<r->count;++n) {
        uint8_t i=r->order[n]; uint16_t bit=(uint16_t)(1u<<i);
        struct zarc_service *s=&r->logical.services[i]; s->hardware_ready=false;
        if (s->dependencies&~r->started) continue;
        r->started|=bit;
        if (!transition_callback(r,i,ZARC_NATIVE_START,ctx)) {
            if (s->mandatory) return fail(r,0,ctx);
            if (!transition_callback(r,i,ZARC_NATIVE_STOP,ctx)) return fail(r,bit,ctx);
            r->started&=(uint16_t)~bit;
        } else s->hardware_ready=true;
    }
    if (zarc_start(&r->logical)!=ZARC_OK) return fail(r,0,ctx);
    r->running=true; r->busy=false; return ZARC_OK;
}
static enum zarc_result stop_impl(struct zarc_native_app *r,struct transition_context *ctx)
{
    if (!r || !r->logical.admitted) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    r->busy=true;
    if (!stop_all(r,0,ctx) || r->epoch==UINT32_MAX) { r->faulted=true; r->busy=false; return ZARC_UNAVAILABLE; }
    ++r->epoch; memset(r->generation,0,sizeof r->generation); r->faulted=false; r->busy=false; return ZARC_OK;
}
static enum zarc_result change(struct zarc_native_app *r,uint32_t id,bool pause,struct transition_context *ctx)
{
    if (!active(r)) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    int i=find(r,id); if (i<0) return ZARC_INVALID;
    enum zarc_result result=pause?zarc_quiesce(&r->logical,(uint8_t)i):zarc_resume(&r->logical,(uint8_t)i);
    if (result!=ZARC_OK) return result;
    r->busy=true;
    if (!transition_callback(r,(uint8_t)i,pause?ZARC_NATIVE_PAUSE:ZARC_NATIVE_RESUME,ctx))
        return isolate(r,(uint8_t)i,ctx);
    r->busy=false; return ZARC_OK;
}
enum zarc_result zarc_native_start(struct zarc_native_app *r) { return start_impl(r,NULL); }
enum zarc_result zarc_native_stop(struct zarc_native_app *r) { return stop_impl(r,NULL); }
enum zarc_result zarc_native_pause(struct zarc_native_app *r,uint32_t id) { return change(r,id,true,NULL); }
enum zarc_result zarc_native_resume(struct zarc_native_app *r,uint32_t id) { return change(r,id,false,NULL); }
enum zarc_result zarc_native_transition(struct zarc_native_app *r,enum zarc_native_transition_kind kind,uint32_t id,
    const struct zarc_native_lifecycle_budget *budget,size_t count,struct zarc_native_transition_report *report)
{
    if (kind<ZARC_NATIVE_START || kind>ZARC_NATIVE_RESUME ||
        ((kind==ZARC_NATIVE_START || kind==ZARC_NATIVE_STOP)?id!=0:find(r,id)<0)) return ZARC_INVALID;
    struct transition_context ctx={0};
    enum zarc_result result=prepare(r,budget,count,report,&ctx);
    if (result!=ZARC_OK) return result;
    switch (kind) {
    case ZARC_NATIVE_START: return start_impl(r,&ctx);
    case ZARC_NATIVE_STOP: return stop_impl(r,&ctx);
    case ZARC_NATIVE_PAUSE: return change(r,id,true,&ctx);
    case ZARC_NATIVE_RESUME: return change(r,id,false,&ctx);
    default: return ZARC_INVALID;
    }
}
enum zarc_result zarc_native_access(struct zarc_native_app *r,uint32_t id,uint8_t resource,uint32_t value)
{
    if (!active(r)) return reject(r,ZARC_UNAVAILABLE);
    const int i=find(r,id);
    if (i<0 || (r->busy && r->active!=id) || !zarc_owns(&r->logical,(uint8_t)i,resource)) return reject(r,ZARC_DENIED);
    return r->resource(r->platform,resource,value)?reject(r,ZARC_UNAVAILABLE):ZARC_OK;
}
static enum zarc_result dispatch_impl(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,struct transition_context *ctx)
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
    if (o.epoch!=r->epoch || r->generation[s]==UINT32_MAX || o.generation!=r->generation[s]+1) return reject(r,ZARC_UNKNOWN);
    uint32_t now=r->clock_ms(r->platform);
    if (o.tick>now) return reject(r,ZARC_INVALID);
    if (now-o.tick>r->app[d].deadline_ms) return reject(r,ZARC_EXPIRED);
    r->busy=true; r->active=destination; r->generation[s]=o.generation;
    int callback=r->app[d].event(r->app[d].context,&o);
    uint32_t end=r->clock_ms(r->platform); uint32_t misses=r->timing.misses;
    if (end<now || zarc_measure(&r->timing,o.tick,end,r->app[d].deadline_ms)!=ZARC_OK || callback || r->timing.misses!=misses) return isolate(r,(uint8_t)d,ctx);
    r->active=0; r->busy=false;
    if (r->delivered!=UINT32_MAX) ++r->delivered;
    return ZARC_OK;
}
enum zarc_result zarc_native_dispatch(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n)
{
    return dispatch_impl(r,source,destination,resource,p,n,NULL);
}
enum zarc_result zarc_native_dispatch_timed(struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource,const uint8_t *p,size_t n,
    const struct zarc_native_lifecycle_budget *budget,size_t count,struct zarc_native_transition_report *report)
{
    struct transition_context ctx={0};
    enum zarc_result result=prepare(r,budget,count,report,&ctx);
    if (result!=ZARC_OK) return result;
    return dispatch_impl(r,source,destination,resource,p,n,&ctx);
}
