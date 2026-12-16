/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ACCELERATOR_ADMISSION_H
#define ZARC_ACCELERATOR_ADMISSION_H
#include "zarc/core.h"

/* Single serialized noncritical provider owner. No dynamic allocation.
 * The provider owns actual native buffer mapping, execution, stop/reset
 * and synchronization. A submission refusal cannot be interpreted as
 * absence of provider effects unless the provider guarantees that contract.
 * Deterministic local tasks never wait on this interface. */
#define ZARC_ACCEL_JOB_LIMIT 8u
enum zarc_accel_state { ZARC_ACCEL_FREE,ZARC_ACCEL_QUEUED,ZARC_ACCEL_ACTIVE,
    ZARC_ACCEL_UNCERTAIN,ZARC_ACCEL_COMPLETED,ZARC_ACCEL_FAILED };
struct zarc_accel_job {
    uint64_t id,deadline_tick;
    uint32_t buffer_id,bytes;
    enum zarc_accel_state state;
};
struct zarc_accel {
    struct zarc_accel_job jobs[ZARC_ACCEL_JOB_LIMIT];
    uint64_t last_id,last_tick,max_job_ticks,accepted,refused,expired,completed,failed;
    uint32_t max_buffer_bytes;
    unsigned capacity,concurrency;
    bool bound,fault;
};
static inline enum zarc_result zarc_accel_bind(struct zarc_accel *a,
    unsigned capacity,unsigned concurrency,uint32_t max_bytes,uint64_t max_ticks,
    bool native_provider_admitted)
{
    if (!a || !capacity || capacity>ZARC_ACCEL_JOB_LIMIT || !concurrency ||
        concurrency>capacity || !max_bytes || !max_ticks) return ZARC_INVALID;
    if (!native_provider_admitted) return ZARC_DENIED;
    if (a->bound) return ZARC_CONFLICT;
    a->capacity=capacity; a->concurrency=concurrency; a->max_buffer_bytes=max_bytes;
    a->max_job_ticks=max_ticks; a->bound=true; return ZARC_OK;
}
static inline void zarc_accel_count(uint64_t *value,struct zarc_accel *a)
{
    if (*value==UINT64_MAX) a->fault=true; else ++*value;
}
static inline enum zarc_result zarc_accel_poll(struct zarc_accel *a,uint64_t now)
{
    if (!a || !a->bound) return ZARC_INVALID;
    if (now<a->last_tick) { a->fault=true; return ZARC_UNAVAILABLE; }
    a->last_tick=now;
    for (unsigned i=0;i<a->capacity;++i) {
        struct zarc_accel_job *j=&a->jobs[i];
        if ((j->state==ZARC_ACCEL_QUEUED || j->state==ZARC_ACCEL_ACTIVE) &&
            now>=j->deadline_tick) {
            /* Queued never reached provider; active may still own buffer. */
            if (j->state==ZARC_ACCEL_QUEUED) j->state=ZARC_ACCEL_FAILED;
            else { j->state=ZARC_ACCEL_UNCERTAIN; a->fault=true; }
            zarc_accel_count(&a->expired,a);
        }
    }
    return a->fault?ZARC_UNAVAILABLE:ZARC_OK;
}
static inline enum zarc_result zarc_accel_submit(struct zarc_accel *a,
    uint32_t buffer_id,uint32_t bytes,uint64_t now,uint64_t duration,uint64_t *id)
{
    if (!a || !a->bound || !buffer_id || !bytes || !duration || !id ||
        bytes>a->max_buffer_bytes || duration>a->max_job_ticks ||
        duration>UINT64_MAX-now) return ZARC_INVALID;
    if (zarc_accel_poll(a,now)!=ZARC_OK) return ZARC_UNAVAILABLE;
    int slot=-1;
    for (unsigned i=0;i<a->capacity;++i) {
        if (a->jobs[i].state==ZARC_ACCEL_FREE) { if (slot<0) slot=(int)i; }
        else if (a->jobs[i].buffer_id==buffer_id) return ZARC_CONFLICT;
    }
    if (slot<0 || a->last_id==UINT64_MAX || a->accepted==UINT64_MAX) {
        zarc_accel_count(&a->refused,a); return ZARC_FULL;
    }
    const uint64_t next=++a->last_id;
    a->jobs[slot]=(struct zarc_accel_job){next,now+duration,buffer_id,bytes,ZARC_ACCEL_QUEUED};
    ++a->accepted; *id=next; return ZARC_OK;
}
/* Returns an immutable work descriptor. Provider failure/uncertain start
 * must subsequently be reported through complete or synchronized reset. */
static inline enum zarc_result zarc_accel_take(struct zarc_accel *a,uint64_t now,
    struct zarc_accel_job *out)
{
    if (!a || !out) return ZARC_INVALID;
    if (zarc_accel_poll(a,now)!=ZARC_OK) return ZARC_UNAVAILABLE;
    unsigned active=0; int chosen=-1;
    for (unsigned i=0;i<a->capacity;++i) {
        const struct zarc_accel_job *j=&a->jobs[i];
        if (j->state==ZARC_ACCEL_ACTIVE) ++active;
        if (j->state==ZARC_ACCEL_QUEUED && (chosen<0 || j->id<a->jobs[chosen].id))
            chosen=(int)i;
    }
    if (active>=a->concurrency || chosen<0) return ZARC_UNAVAILABLE;
    a->jobs[chosen].state=ZARC_ACCEL_ACTIVE; *out=a->jobs[chosen]; return ZARC_OK;
}
static inline enum zarc_result zarc_accel_complete(struct zarc_accel *a,uint64_t id,
    uint64_t now,bool provider_quiesced,bool successful)
{
    if (!a || !a->bound || !id) return ZARC_INVALID;
    (void)zarc_accel_poll(a,now);
    for (unsigned i=0;i<a->capacity;++i) {
        struct zarc_accel_job *j=&a->jobs[i];
        if (j->id!=id || j->state==ZARC_ACCEL_FREE) continue;
        if (j->state!=ZARC_ACCEL_ACTIVE && j->state!=ZARC_ACCEL_UNCERTAIN) return ZARC_CONFLICT;
        if (!provider_quiesced) { j->state=ZARC_ACCEL_UNCERTAIN; a->fault=true; return ZARC_UNKNOWN; }
        bool valid=j->state==ZARC_ACCEL_ACTIVE && now>=a->last_tick &&
            now<j->deadline_tick && successful && !a->fault;
        j->state=valid?ZARC_ACCEL_COMPLETED:ZARC_ACCEL_FAILED;
        zarc_accel_count(valid?&a->completed:&a->failed,a);
        return valid?ZARC_OK:ZARC_UNAVAILABLE;
    }
    return ZARC_UNKNOWN;
}
/* Reset is acknowledgement of an independently synchronized native reset,
 * not a reset command. Retain all terminal outcomes until explicitly read. */
static inline enum zarc_result zarc_accel_reset(struct zarc_accel *a,
    uint64_t now,bool provider_quiesced,bool authorized)
{
    if (!a || !a->bound || now<a->last_tick) return ZARC_INVALID;
    if (!authorized || !provider_quiesced) return ZARC_DENIED;
    a->last_tick=now;
    for (unsigned i=0;i<a->capacity;++i) {
        struct zarc_accel_job *j=&a->jobs[i];
        if (j->state==ZARC_ACCEL_ACTIVE || j->state==ZARC_ACCEL_UNCERTAIN ||
            j->state==ZARC_ACCEL_QUEUED) {
            j->state=ZARC_ACCEL_FAILED; zarc_accel_count(&a->failed,a);
        }
    }
    /* Counter exhaustion is terminal; reset does not wrap identities. */
    a->fault=a->last_id==UINT64_MAX || a->accepted==UINT64_MAX || a->refused==UINT64_MAX ||
        a->expired==UINT64_MAX || a->completed==UINT64_MAX || a->failed==UINT64_MAX;
    return a->fault?ZARC_FULL:ZARC_OK;
}
static inline enum zarc_result zarc_accel_collect(struct zarc_accel *a,uint64_t id,
    struct zarc_accel_job *out)
{
    if (!a || !a->bound || !id || !out) return ZARC_INVALID;
    for (unsigned i=0;i<a->capacity;++i) {
        struct zarc_accel_job *j=&a->jobs[i];
        if (j->id!=id || j->state==ZARC_ACCEL_FREE) continue;
        if (j->state!=ZARC_ACCEL_COMPLETED && j->state!=ZARC_ACCEL_FAILED) return ZARC_UNAVAILABLE;
        *out=*j; j->state=ZARC_ACCEL_FREE; return ZARC_OK;
    }
    return ZARC_UNKNOWN;
}
#endif
