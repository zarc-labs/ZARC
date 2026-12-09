/* SPDX-License-Identifier: MIT */
#ifndef ZARC_NATIVE_ARBITRATION_H
#define ZARC_NATIVE_ARBITRATION_H
#include "zarc/native_request.h"

/* Static arbitration policy: one local broker owns the physical resource;
 * participants own their request routes, not the physical resource.
 * The trusted configuration loader verifies the exact policy externally.
 * Synchronous owner-thread arbitration denies overlap instead of queuing it.
 * No driver access, identity authentication or approval signature is implied.
 *
 * Zero-initialize the arbitration state before zarc_native_arbitration_init:
 * `configured` distinguishes "never admitted" from an admitted policy, so a
 * non-zero-initialized object can admit a policy that was never approved. */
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
    uint32_t digest, revision;
    bool configured;
};
/* Reproducible digest of the normalized policy fields (approval identifier,
 * broker, resource and the ordered participant list). The same policy produces
 * the same digest on any host and in any build, so an external approval record
 * can reference approval_id together with this digest instead of a mutable
 * in-memory pointer. Verifying that approval is an external integration duty;
 * this digest does not authenticate it. */
static inline uint32_t zarc_arbitration_digest(const struct zarc_arbitration_policy *policy)
{
    uint32_t h=2166136261u;
    const uint32_t head[]={policy->approval_id,policy->broker,policy->resource,policy->count};
    for (size_t i=0;i<sizeof head/sizeof head[0];++i) { h^=head[i]; h*=16777619u; }
    for (uint8_t i=0;i<policy->count && i<ZARC_MAX_SERVICES;++i) {
        const uint32_t row[]={policy->participants[i].principal,policy->participants[i].source,
            policy->participants[i].route_resource};
        for (size_t k=0;k<sizeof row/sizeof row[0];++k) { h^=row[k]; h*=16777619u; }
    }
    return h?h:1u;
}
static inline const struct zarc_arbitration_participant *zarc_arbitration_participant(
    const struct zarc_native_arbitration *a,uint32_t principal)
{
    if (!a || !a->configured || !principal || a->policy.count>ZARC_MAX_SERVICES) return NULL;
    for (uint8_t i=0;i<a->policy.count;++i)
        if (a->policy.participants[i].principal==principal) return &a->policy.participants[i];
    return NULL;
}
/* Shared admission of one policy: structure, broker authority, participant
 * routes and the external approval callback. Used by both initial admission
 * and controlled replacement. */
static inline enum zarc_result zarc_arbitration_admit(
    struct zarc_native_arbitration *a,struct zarc_native_app *r,
    const struct zarc_arbitration_policy *policy,
    bool (*approve)(void *,const struct zarc_arbitration_policy *),void *context)
{
    if (!a || !r || !policy || !approve || !policy->approval_id ||
        !policy->broker || !policy->count || policy->count>ZARC_MAX_SERVICES ||
        policy->resource>=ZARC_MAX_RESOURCES || !r->logical.admitted) return ZARC_INVALID;
    if (r->running || r->busy || r->started || r->faulted) return ZARC_CONFLICT;
    const int broker=zarc_native_app_find(r,policy->broker);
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
    a->runtime=r; a->policy=selected; a->digest=zarc_arbitration_digest(&selected);
    if (a->revision!=UINT32_MAX) ++a->revision;
    a->configured=true;
    return ZARC_OK;
}
/* Initial admission. The granted policy, its digest and its revision are
 * retained; a second call on the same object is a conflict. */
static inline enum zarc_result zarc_native_arbitration_init(
    struct zarc_native_arbitration *a,struct zarc_native_app *r,
    const struct zarc_arbitration_policy *policy,
    bool (*approve)(void *,const struct zarc_arbitration_policy *),void *context)
{
    if (!a) return ZARC_INVALID;
    if (a->configured) return ZARC_CONFLICT;
    return zarc_arbitration_admit(a,r,policy,approve,context);
}
/* Controlled replacement of an admitted policy: a changed product policy or
 * broker mapping is admitted only while the runtime is idle and stopped and
 * only through the same approval callback. The revision advances so a prior
 * report can be distinguished from the replacement; the digest identifies the
 * newly approved configuration. */
static inline enum zarc_result zarc_native_arbitration_replace(
    struct zarc_native_arbitration *a,const struct zarc_arbitration_policy *policy,
    bool (*approve)(void *,const struct zarc_arbitration_policy *),void *context)
{
    if (!a || !a->configured || !a->runtime) return ZARC_DENIED;
    return zarc_arbitration_admit(a,a->runtime,policy,approve,context);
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
