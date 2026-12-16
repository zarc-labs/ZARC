/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_PORTFOLIO_LIFECYCLE_H
#define ZARC_PORTFOLIO_LIFECYCLE_H
#include "zarc/core.h"
#include <string.h>

/* OUT-010 and OUT-013. Bounded owner-side evidence ledger for benign lab
 * workflows. No flashing, physical access, credential issuance, signature
 * verification or deployment authority. Trusted independent reviewers
 * establish exact artifact identity, authorized scope and test evidence
 * before recording events. No state transition proves a physical effect.
 * Zero-initialize once; archive the complete ledger before retiring it. */
#define ZARC_PORT_UNIT_LIMIT 8u
#define ZARC_PORT_AUDIT_LIMIT 32u
struct zarc_port_identity {
    uint32_t target,part;
    uint64_t serial;
    uint8_t software[32],configuration[32],model[32];
    bool model_present;
};
static inline bool zarc_port_digest_present(const uint8_t digest[32])
{
    for (unsigned i=0;i<32u;++i) if (digest[i]) return true;
    return false;
}
static inline bool zarc_port_identity_valid(const struct zarc_port_identity *id)
{
    return id && id->target && id->part && id->serial &&
        zarc_port_digest_present(id->software) &&
        zarc_port_digest_present(id->configuration) &&
        id->model_present==zarc_port_digest_present(id->model);
}
static inline bool zarc_port_identity_equal(const struct zarc_port_identity *a,
    const struct zarc_port_identity *b)
{
    return a->target==b->target && a->part==b->part && a->serial==b->serial &&
        a->model_present==b->model_present &&
        !memcmp(a->software,b->software,32) &&
        !memcmp(a->configuration,b->configuration,32) &&
        !memcmp(a->model,b->model,32);
}
enum zarc_port_phase { ZARC_PORT_UNIT_EMPTY, ZARC_PORT_UNIT_READY, ZARC_PORT_UNIT_STAGED,
    ZARC_PORT_UNIT_HEALTH_PENDING, ZARC_PORT_UNIT_RECOVERY_REQUIRED,
    ZARC_PORT_UNIT_END_SUPPORT, ZARC_PORT_UNIT_REPLACED };
enum zarc_port_action { ZARC_PORT_PROVISION, ZARC_PORT_STAGE, ZARC_PORT_ACTIVATION,
    ZARC_PORT_HEALTH, ZARC_PORT_INTERRUPT, ZARC_PORT_RECOVER,
    ZARC_PORT_END_SUPPORT, ZARC_PORT_SERVICE, ZARC_PORT_REPLACE, ZARC_PORT_ACTION_COUNT };
struct zarc_port_unit {
    uint32_t owner,access_scope,required_tests;
    uint64_t support_until_ms,revision,staged_revision;
    struct zarc_port_identity installed,pending;
    enum zarc_port_phase phase;
};
struct zarc_port_event {
    enum zarc_port_action action;
    uint32_t actor,access_scope,passed_tests;
    uint64_t time_ms,evidence,decision,revision;
    struct zarc_port_identity before,after;
    bool authorized,compatible,coordinator_online,offline_approved,healthy;
};
struct zarc_port_ledger {
    struct zarc_port_unit units[ZARC_PORT_UNIT_LIMIT];
    struct zarc_port_event events[ZARC_PORT_AUDIT_LIMIT];
    enum zarc_result results[ZARC_PORT_AUDIT_LIMIT];
    unsigned count,used;
    uint64_t last_ms;
    bool exhausted;
};
static inline int zarc_port_find_unit(const struct zarc_port_ledger *l,uint64_t serial)
{
    if (!l || l->count>ZARC_PORT_UNIT_LIMIT) return -1;
    for (unsigned i=0;i<l->count;++i)
        if (l->units[i].installed.serial==serial) return (int)i;
    return -1;
}
static inline bool zarc_port_tests_complete(const struct zarc_port_unit *u,
    const struct zarc_port_event *e)
{
    return (e->passed_tests&u->required_tests)==u->required_tests;
}
/* Preallocated inventory admission records a unit's actual initial identity.
 * Required tests and support horizon are allocated by the product owner,
 * not inferred here. Never reuse a serial, including replaced units. */
static inline enum zarc_result zarc_port_provision(struct zarc_port_ledger *l,
    const struct zarc_port_event *e,uint32_t owner,uint32_t required_tests,
    uint64_t support_until_ms)
{
    if (!l || !e || e->action!=ZARC_PORT_PROVISION || !owner || !required_tests ||
        !e->actor || !e->access_scope || !e->evidence || !e->decision ||
        !e->revision || !zarc_port_identity_valid(&e->after) || e->before.serial ||
        e->time_ms<l->last_ms || support_until_ms<=e->time_ms) return ZARC_INVALID;
    if (l->used>=ZARC_PORT_AUDIT_LIMIT || l->count>ZARC_PORT_UNIT_LIMIT) {
        l->exhausted=true; return ZARC_FULL;
    }
    enum zarc_result r=ZARC_OK;
    if (!e->authorized || !e->compatible || (!e->coordinator_online && !e->offline_approved))
        r=ZARC_DENIED;
    else if (zarc_port_find_unit(l,e->after.serial)>=0) r=ZARC_CONFLICT;
    else if ((e->passed_tests&required_tests)!=required_tests) r=ZARC_UNAVAILABLE;
    else if (l->count==ZARC_PORT_UNIT_LIMIT) r=ZARC_FULL;
    if (r==ZARC_OK) {
        struct zarc_port_unit *u=&l->units[l->count++];
        u->owner=owner; u->access_scope=e->access_scope; u->required_tests=required_tests;
        u->support_until_ms=support_until_ms; u->revision=e->revision;
        u->installed=e->after; u->phase=ZARC_PORT_UNIT_READY;
    }
    l->events[l->used]=*e; l->results[l->used++]=r; l->last_ms=e->time_ms;
    return r;
}
/* Apply only to a private candidate copy; refusals retain audit evidence,
 * but not a partially applied unit transition. The event describes an
 * already observed, externally authorized workflow action. */
static inline enum zarc_result zarc_port_transition(struct zarc_port_unit *u,
    const struct zarc_port_event *e)
{
    if (u->phase==ZARC_PORT_UNIT_REPLACED || u->phase==ZARC_PORT_UNIT_END_SUPPORT)
        return ZARC_UNAVAILABLE;
    if (e->access_scope!=u->access_scope || !e->authorized ||
        (!e->coordinator_online && !e->offline_approved)) return ZARC_DENIED;
    if (!zarc_port_identity_equal(&u->installed,&e->before)) return ZARC_CONFLICT;
    if (e->time_ms>=u->support_until_ms && e->action!=ZARC_PORT_END_SUPPORT &&
        e->action!=ZARC_PORT_INTERRUPT && e->action!=ZARC_PORT_RECOVER) return ZARC_EXPIRED;
    switch (e->action) {
    case ZARC_PORT_STAGE:
        if (u->phase!=ZARC_PORT_UNIT_READY || e->revision<=u->revision) return ZARC_CONFLICT;
        if (!e->compatible || !zarc_port_identity_valid(&e->after) ||
            e->after.serial!=u->installed.serial || e->after.target!=u->installed.target ||
            e->after.part!=u->installed.part) return ZARC_DENIED;
        u->pending=e->after; u->staged_revision=e->revision; u->phase=ZARC_PORT_UNIT_STAGED;
        return ZARC_OK;
    case ZARC_PORT_ACTIVATION:
        if (u->phase!=ZARC_PORT_UNIT_STAGED || e->revision!=u->staged_revision ||
            !zarc_port_identity_equal(&u->pending,&e->after)) return ZARC_CONFLICT;
        if (!e->compatible) return ZARC_DENIED;
        u->phase=ZARC_PORT_UNIT_HEALTH_PENDING; return ZARC_OK;
    case ZARC_PORT_HEALTH:
        if (u->phase!=ZARC_PORT_UNIT_HEALTH_PENDING || e->revision!=u->staged_revision ||
            !zarc_port_identity_equal(&u->pending,&e->after)) return ZARC_CONFLICT;
        if (!e->healthy || !e->compatible || !zarc_port_tests_complete(u,e)) {
            u->phase=ZARC_PORT_UNIT_RECOVERY_REQUIRED; return ZARC_UNAVAILABLE;
        }
        u->installed=u->pending; u->revision=u->staged_revision;
        memset(&u->pending,0,sizeof u->pending); u->staged_revision=0;
        u->phase=ZARC_PORT_UNIT_READY; return ZARC_OK;
    case ZARC_PORT_INTERRUPT:
        if ((u->phase!=ZARC_PORT_UNIT_STAGED && u->phase!=ZARC_PORT_UNIT_HEALTH_PENDING) ||
            e->revision!=u->staged_revision || !zarc_port_identity_equal(&u->pending,&e->after))
            return ZARC_CONFLICT;
        u->phase=ZARC_PORT_UNIT_RECOVERY_REQUIRED; return ZARC_OK;
    case ZARC_PORT_RECOVER:
        if (u->phase!=ZARC_PORT_UNIT_RECOVERY_REQUIRED || e->revision!=u->revision ||
            !zarc_port_identity_equal(&u->installed,&e->after)) return ZARC_CONFLICT;
        if (!e->healthy || !e->compatible || !zarc_port_tests_complete(u,e)) return ZARC_UNAVAILABLE;
        memset(&u->pending,0,sizeof u->pending); u->staged_revision=0;
        u->phase=e->time_ms>=u->support_until_ms?ZARC_PORT_UNIT_END_SUPPORT:ZARC_PORT_UNIT_READY;
        return ZARC_OK;
    case ZARC_PORT_END_SUPPORT:
        if (u->phase!=ZARC_PORT_UNIT_READY || e->time_ms<u->support_until_ms ||
            e->revision!=u->revision || !zarc_port_identity_equal(&u->installed,&e->after))
            return ZARC_CONFLICT;
        u->phase=ZARC_PORT_UNIT_END_SUPPORT; return ZARC_OK;
    case ZARC_PORT_SERVICE:
        if (u->phase!=ZARC_PORT_UNIT_READY || e->revision!=u->revision ||
            !zarc_port_identity_equal(&u->installed,&e->after)) return ZARC_CONFLICT;
        return e->healthy && e->compatible && zarc_port_tests_complete(u,e)?ZARC_OK:ZARC_UNAVAILABLE;
    default: return ZARC_INVALID;
    }
}
/* Replacement inherits the same allocated owner/scope/tests/support horizon
 * and requires both observed identities. No silent substitution. */
static inline enum zarc_result zarc_port_record(struct zarc_port_ledger *l,
    const struct zarc_port_event *e)
{
    if (!l || !e || (unsigned)e->action>=ZARC_PORT_ACTION_COUNT ||
        e->action==ZARC_PORT_PROVISION || !e->actor || !e->access_scope ||
        !e->evidence || !e->decision || !e->revision ||
        !zarc_port_identity_valid(&e->before) || !zarc_port_identity_valid(&e->after) ||
        e->time_ms<l->last_ms) return ZARC_INVALID;
    if (l->used>=ZARC_PORT_AUDIT_LIMIT || l->count>ZARC_PORT_UNIT_LIMIT) {
        l->exhausted=true; return ZARC_FULL;
    }
    const int i=zarc_port_find_unit(l,e->before.serial);
    enum zarc_result r=ZARC_UNAVAILABLE;
    if (i>=0) {
        struct zarc_port_unit next=l->units[i];
        if (e->action==ZARC_PORT_REPLACE) {
            if (next.phase!=ZARC_PORT_UNIT_READY && next.phase!=ZARC_PORT_UNIT_END_SUPPORT)
                r=ZARC_CONFLICT;
            else if (!zarc_port_identity_equal(&next.installed,&e->before) ||
                e->after.serial==e->before.serial || e->after.target!=e->before.target ||
                e->after.part!=e->before.part || zarc_port_find_unit(l,e->after.serial)>=0)
                r=ZARC_CONFLICT;
            else if (!e->authorized || !e->compatible || !e->healthy ||
                e->access_scope!=next.access_scope || (!e->coordinator_online&&!e->offline_approved))
                r=ZARC_DENIED;
            else if (!zarc_port_tests_complete(&next,e)) r=ZARC_UNAVAILABLE;
            else if (e->time_ms>=next.support_until_ms) r=ZARC_EXPIRED;
            else if (l->count==ZARC_PORT_UNIT_LIMIT) r=ZARC_FULL;
            else {
                next.installed=e->after; next.revision=e->revision; next.phase=ZARC_PORT_UNIT_READY;
                l->units[l->count++]=next; l->units[i].phase=ZARC_PORT_UNIT_REPLACED;
                r=ZARC_OK;
            }
        } else {
            r=zarc_port_transition(&next,e);
            /* A recorded failed health observation is a real state change:
             * the pending candidate must remain unavailable until recovery. */
            if (r==ZARC_OK || (e->action==ZARC_PORT_HEALTH &&
                next.phase==ZARC_PORT_UNIT_RECOVERY_REQUIRED &&
                l->units[i].phase==ZARC_PORT_UNIT_HEALTH_PENDING)) l->units[i]=next;
        }
    }
    l->events[l->used]=*e; l->results[l->used++]=r; l->last_ms=e->time_ms;
    return r;
}
#endif
