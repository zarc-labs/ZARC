/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_ARBITRATION_H
#define ZARC_NATIVE_ARBITRATION_H
#include "zarc/native_request.h"

/* Static arbitration policy: one local broker owns the physical resource;
 * participants own their request routes, not the physical resource.
 * The trusted configuration loader verifies the exact policy externally.
 * Synchronous owner-thread arbitration denies overlap instead of queuing it.
 * No driver access, identity authentication or approval signature is implied.
 * Zero-initialize storage before binding; a new approved policy requires a
 * fresh object after all existing request links and runtime work are closed. */
struct zarc_arbitration_participant {
    uint32_t principal,source;
    uint8_t route_resource;
};
struct zarc_arbitration_policy {
    uint32_t approval_id,broker;
    uint8_t resource,count;
    struct zarc_arbitration_participant participants[ZARC_MAX_SERVICES];
};
struct zarc_native_arbitration {
    struct zarc_native_app *runtime;
    struct zarc_arbitration_policy policy;
    bool configured;
};
static inline int zarc_arbitration_service(const struct zarc_native_app *r,uint32_t id)
{
    return zarc_native_app_find(r,id);
}
static inline const struct zarc_arbitration_participant *zarc_arbitration_participant(
    const struct zarc_native_arbitration *a,uint32_t principal)
{
    if (!a || !a->configured || !principal || a->policy.count>ZARC_MAX_SERVICES) return NULL;
    for (uint8_t i=0;i<a->policy.count;++i)
        if (a->policy.participants[i].principal==principal) return &a->policy.participants[i];
    return NULL;
}
static inline enum zarc_result zarc_native_arbitration_init(
    struct zarc_native_arbitration *a,struct zarc_native_app *r,
    const struct zarc_arbitration_policy *policy,
    bool (*approve)(void *,const struct zarc_arbitration_policy *),void *context)
{
    if (!a || !r || !policy || !approve || !policy->approval_id ||
        !policy->broker || !policy->count || policy->count>ZARC_MAX_SERVICES ||
        policy->resource>=ZARC_MAX_RESOURCES || !r->logical.admitted) return ZARC_INVALID;
    if (a->configured || r->running || r->busy || r->started || r->faulted) return ZARC_CONFLICT;
    const int broker=zarc_arbitration_service(r,policy->broker);
    if (broker<0 || !(r->app[broker].resources&(1u<<policy->resource))) return ZARC_DENIED;
    struct zarc_arbitration_policy selected=*policy;
    for (uint8_t i=0;i<selected.count;++i) {
        const struct zarc_arbitration_participant *p=&selected.participants[i];
        if (!p->principal || !p->source || p->source==selected.broker ||
            p->route_resource>=ZARC_MAX_RESOURCES ||
            p->route_resource==selected.resource) return ZARC_INVALID;
        for (uint8_t j=0;j<i;++j)
            if (selected.participants[j].principal==p->principal) return ZARC_CONFLICT;
        bool route=false;
        for (uint8_t j=0;j<r->route_count;++j)
            if (r->routes[j].source==p->source && r->routes[j].destination==selected.broker &&
                r->routes[j].resource==p->route_resource) route=true;
        if (!route) return ZARC_DENIED;
    }
    r->busy=true; r->active=0;
    const bool approved=approve(context,&selected);
    r->busy=false;
    if (!approved) return ZARC_DENIED;
    a->runtime=r; a->policy=selected; a->configured=true;
    return ZARC_OK;
}
/* Only a routed native invocation may exercise the broker's local authority.
 * This handler intentionally cannot write on behalf of an idle caller. */
static inline enum zarc_result zarc_native_arbitration_handle(void *context,
    const struct zarc_request *request)
{
    struct zarc_native_arbitration *a=(struct zarc_native_arbitration *)context;
    if (!a || !a->configured || !request || request->major!=1 ||
        request->method!=1 || request->reserved || request->value>100) return ZARC_INVALID;
    struct zarc_native_app *r=a->runtime;
    if (!r || !r->busy || r->active!=a->policy.broker ||
        !zarc_arbitration_participant(a,request->principal)) return ZARC_DENIED;
    return zarc_native_access(r,a->policy.broker,a->policy.resource,request->value);
}
/* Resolve source and route from the approved policy, not from remote input.
 * The standard native request path performs the session and principal checks. */
static inline enum zarc_result zarc_native_arbitration_open(
    struct zarc_native_arbitration *a,struct zarc_native_request_link *link,
    uint32_t session,uint32_t authenticated_principal)
{
    const struct zarc_arbitration_participant *p=zarc_arbitration_participant(a,authenticated_principal);
    if (!p) return ZARC_DENIED;
    return zarc_native_request_open(link,a->runtime,session,authenticated_principal,
        p->source,a->policy.broker,p->route_resource,a,zarc_native_arbitration_handle);
}
#endif
