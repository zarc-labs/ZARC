/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_request.h"
#include <string.h>
static void count_outcome(struct zarc_native_request_link *l,uint64_t *value)
{
    if (*value==UINT64_MAX) l->counter_saturated=true;
    else ++*value;
}
static bool ready(const struct zarc_native_app *r,uint32_t source,uint32_t destination,uint8_t resource)
{
    if (!r || !r->running || r->faulted || r->busy) return false;
    const int s=zarc_native_app_find(r,source), d=zarc_native_app_find(r,destination);
    if (s<0 || d<0 || !zarc_owns(&r->logical,(uint8_t)s,resource) || r->logical.services[d].state!=ZARC_READY) return false;
    for (uint8_t i=0;i<r->route_count;++i)
        if (r->routes[i].source==source && r->routes[i].destination==destination && r->routes[i].resource==resource) return true;
    return false;
}
/* A clock callback is a platform operation, not a resource owner. */
static uint32_t sample_clock(struct zarc_native_app *r)
{
    r->busy=true; r->active=0;
    const uint32_t now=r->clock_ms(r->platform);
    r->busy=false; return now;
}
enum zarc_result zarc_native_request_close(struct zarc_native_request_link *l)
{
    if (!l) return ZARC_INVALID;
    if (l->runtime && l->runtime->busy) return ZARC_CONFLICT;
    const uint32_t last=l->last_session;
    memset(l,0,sizeof *l); l->last_session=last;
    return ZARC_OK;
}
enum zarc_result zarc_native_request_open(struct zarc_native_request_link *l,struct zarc_native_app *r,uint32_t session,uint32_t principal,uint32_t source,uint32_t destination,uint8_t resource,void *context,enum zarc_result (*handler)(void *,const struct zarc_request *))
{
    if (!l || !r || !session || !principal || !handler) return ZARC_INVALID;
    if (l->admission.available || session<=l->last_session) return ZARC_CONFLICT;
    if (!ready(r,source,destination,resource)) return ZARC_DENIED;
    l->runtime=r; l->last_session=session; l->epoch=r->epoch; l->principal=principal;
    l->source=source; l->destination=destination; l->resource=resource; l->context=context; l->handler=handler;
    l->last_clock=sample_clock(r);
    l->attempted=l->ambiguous=l->late=l->clock_regressions=0;
    l->counter_saturated=false;
    memset(&l->result,0,sizeof l->result); zarc_link_open(&l->admission,session); return ZARC_OK;
}
enum zarc_result zarc_native_request_invoke(struct zarc_native_request_link *l,uint32_t principal,bool authorized,const uint8_t *wire,size_t n,struct zarc_native_request_outcome *out)
{
    if (!l || !out) return ZARC_INVALID;
    struct zarc_native_app *r=l->runtime;
    if (!r || !l->admission.available || r->epoch!=l->epoch) return ZARC_UNAVAILABLE;
    if (r->busy) return ZARC_CONFLICT;
    if (!authorized || principal!=l->principal) return ZARC_DENIED;
    if (!ready(r,l->source,l->destination,l->resource)) return ZARC_UNAVAILABLE;
    struct zarc_request request={0}; enum zarc_result status=zarc_decode(wire,n,&request);
    if (status!=ZARC_OK) return status;
    const uint32_t begin=sample_clock(r);
    if (begin<l->last_clock) {
        count_outcome(l,&l->clock_regressions);
        zarc_link_close(&l->admission); return ZARC_UNAVAILABLE;
    }
    l->last_clock=begin;
    if (zarc_native_function_available(r,l->destination,begin)!=ZARC_OK)
        return ZARC_DENIED;
    bool repeat=false;
    status=zarc_admit(&l->admission,&request,principal,authorized,begin,&repeat);
    if (status!=ZARC_OK) return status;
    if (repeat) {
        if (!l->result.retained || l->result.id!=request.id) return ZARC_UNKNOWN;
        *out=l->result; return l->result.verdict;
    }
    r->busy=true; r->active=l->destination;
    count_outcome(l,&l->attempted);
    const enum zarc_result actual=l->handler(l->context,&request);
    r->active=0;
    const uint32_t end=r->clock_ms(r->platform);
    r->busy=false;
    /* A late or non-monotonic completion is ambiguous, not a reversed effect.
     * Retain the handler's report separately; never execute the same intent twice. */
    const bool known=actual>=ZARC_OK && actual<=ZARC_UNKNOWN;
    const enum zarc_result verdict=known && end>=begin && end<=request.valid_until_ms?actual:ZARC_UNKNOWN;
    l->result=(struct zarc_native_request_outcome){known?actual:ZARC_UNKNOWN,verdict,l->epoch,request.id,begin,end,true};
    if (verdict==ZARC_UNKNOWN) count_outcome(l,&l->ambiguous);
    if (end>=begin && end>request.valid_until_ms) count_outcome(l,&l->late);
    if (end<begin) count_outcome(l,&l->clock_regressions);
    *out=l->result;
    if (end<begin) { zarc_link_close(&l->admission); }
    else l->last_clock=end;
    return verdict;
}

enum zarc_result zarc_native_request_outcome_read(const struct zarc_native_request_link *l,uint32_t principal,bool authorized,uint32_t session,uint32_t id,struct zarc_native_request_outcome *out)
{
    if (!l || !out || !session || !id) return ZARC_INVALID;
    if (!l->runtime || !l->admission.available || l->runtime->epoch!=l->epoch || l->admission.session!=session) return ZARC_UNAVAILABLE;
    if (!authorized || principal!=l->principal) return ZARC_DENIED;
    if (!ready(l->runtime,l->source,l->destination,l->resource)) return ZARC_UNAVAILABLE;
    if (!l->result.retained || l->result.id!=id) return ZARC_UNKNOWN;
    *out=l->result; return l->result.verdict;
}
