/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ACCELERATOR_CONTRACT_H
#define ZARC_ACCELERATOR_CONTRACT_H
#include "zarc/accelerator_admission.h"

/* Versioned, fixed-storage noncritical accelerator admission. The native
 * provider still owns actual buffer size/base alignment, mapping, execution,
 * result tolerance, and synchronization. This is not hardware enforcement. */
#define ZARC_ACCEL_CONTRACT_V1 1u
#define ZARC_ACCEL_OPERATION_LIMIT 8u
enum zarc_accel_precision { ZARC_ACCEL_INT8,ZARC_ACCEL_INT16,ZARC_ACCEL_INT32,
    ZARC_ACCEL_FP16,ZARC_ACCEL_FP32,ZARC_ACCEL_FP64,ZARC_ACCEL_PRECISION_COUNT };
#define ZARC_ACCEL_PRECISION_MASK ((UINT32_C(1)<<ZARC_ACCEL_PRECISION_COUNT)-1u)
struct zarc_accel_operation {
    uint32_t operation,precision_mask,alignment,max_bytes;
    uint64_t max_ticks;
};
struct zarc_accel_contract {
    uint32_t version,provider;
    unsigned count;
    struct zarc_accel_operation operations[ZARC_ACCEL_OPERATION_LIMIT];
};
struct zarc_accel_request_v1 {
    uint32_t version,operation,buffer_id,bytes;
    enum zarc_accel_precision precision;
    uint64_t offset,duration;
};
struct zarc_accel_work_v1 {
    struct zarc_accel_job job;
    struct zarc_accel_request_v1 request;
    uint32_t provider;
};
/* Owner must serialize access and use this versioned interface, rather than
 * modifying the embedded queue or admitted metadata directly. */
struct zarc_accel_v1 {
    struct zarc_accel queue;
    struct zarc_accel_contract contract;
    struct zarc_accel_request_v1 requests[ZARC_ACCEL_JOB_LIMIT];
};
static inline enum zarc_result zarc_accel_v1_bind(struct zarc_accel_v1 *a,
    const struct zarc_accel_contract *contract,unsigned capacity,unsigned concurrency,
    bool native_provider_admitted)
{
    if (!a || !contract) return ZARC_INVALID;
    if (contract->version!=ZARC_ACCEL_CONTRACT_V1) return ZARC_INCOMPATIBLE;
    if (!contract->provider || !contract->count || contract->count>ZARC_ACCEL_OPERATION_LIMIT)
        return ZARC_INVALID;
    struct zarc_accel_contract copy={0};
    copy.version=contract->version; copy.provider=contract->provider; copy.count=contract->count;
    uint32_t max_bytes=0; uint64_t max_ticks=0;
    for (unsigned i=0;i<contract->count;++i) {
        const struct zarc_accel_operation *op=&contract->operations[i];
        if (!op->operation || !op->precision_mask || (op->precision_mask&~ZARC_ACCEL_PRECISION_MASK) ||
            !op->alignment || (op->alignment&(op->alignment-1u)) || !op->max_bytes || !op->max_ticks)
            return ZARC_INVALID;
        for (unsigned j=0;j<i;++j) if (copy.operations[j].operation==op->operation) return ZARC_CONFLICT;
        copy.operations[i]=*op;
        if (op->max_bytes>max_bytes) max_bytes=op->max_bytes;
        if (op->max_ticks>max_ticks) max_ticks=op->max_ticks;
    }
    const enum zarc_result result=zarc_accel_bind(&a->queue,capacity,concurrency,max_bytes,max_ticks,native_provider_admitted);
    if (result==ZARC_OK) a->contract=copy;
    return result;
}
static inline enum zarc_result zarc_accel_v1_submit(struct zarc_accel_v1 *a,
    const struct zarc_accel_request_v1 *r,uint64_t now,uint64_t *id)
{
    if (!a || !r || !id || !a->queue.bound || a->contract.version!=ZARC_ACCEL_CONTRACT_V1)
        return ZARC_INVALID;
    if (r->version!=a->contract.version) return ZARC_INCOMPATIBLE;
    if (!r->operation || !r->buffer_id || !r->bytes || !r->duration ||
        (unsigned)r->precision>=ZARC_ACCEL_PRECISION_COUNT ||
        r->bytes>UINT64_MAX-r->offset || r->duration>UINT64_MAX-now) return ZARC_INVALID;
    const struct zarc_accel_operation *op=NULL;
    for (unsigned i=0;i<a->contract.count;++i)
        if (a->contract.operations[i].operation==r->operation) { op=&a->contract.operations[i]; break; }
    if (!op || !(op->precision_mask&(UINT32_C(1)<<r->precision))) return ZARC_UNAVAILABLE;
    if (r->offset%op->alignment || r->bytes>op->max_bytes || r->duration>op->max_ticks)
        return ZARC_INVALID;
    /* The legacy queue chooses its first free slot; retain exact request
     * metadata only after successful admission. Whole-buffer exclusivity is
     * retained even when requested offsets do not overlap. */
    unsigned slot=0;
    while (slot<a->queue.capacity && a->queue.jobs[slot].state!=ZARC_ACCEL_FREE) ++slot;
    struct zarc_accel_request_v1 copy=*r;
    uint64_t next=0;
    const enum zarc_result result=zarc_accel_submit(&a->queue,r->buffer_id,r->bytes,now,r->duration,&next);
    if (result==ZARC_OK) { a->requests[slot]=copy; *id=next; }
    return result;
}
static inline enum zarc_result zarc_accel_v1_take(struct zarc_accel_v1 *a,uint64_t now,
    struct zarc_accel_work_v1 *out)
{
    if (!a || !out || !a->queue.bound) return ZARC_INVALID;
    struct zarc_accel_job job;
    const enum zarc_result result=zarc_accel_take(&a->queue,now,&job);
    if (result!=ZARC_OK) return result;
    for (unsigned i=0;i<a->queue.capacity;++i) if (a->queue.jobs[i].id==job.id) {
        *out=(struct zarc_accel_work_v1){job,a->requests[i],a->contract.provider}; return ZARC_OK;
    }
    return ZARC_UNKNOWN;
}
static inline enum zarc_result zarc_accel_v1_poll(struct zarc_accel_v1 *a,uint64_t now)
{ return a?zarc_accel_poll(&a->queue,now):ZARC_INVALID; }
static inline enum zarc_result zarc_accel_v1_complete(struct zarc_accel_v1 *a,uint64_t id,
    uint64_t now,bool provider_quiesced,bool successful)
{ return a?zarc_accel_complete(&a->queue,id,now,provider_quiesced,successful):ZARC_INVALID; }
static inline enum zarc_result zarc_accel_v1_reset(struct zarc_accel_v1 *a,uint64_t now,
    bool provider_quiesced,bool authorized)
{ return a?zarc_accel_reset(&a->queue,now,provider_quiesced,authorized):ZARC_INVALID; }
static inline enum zarc_result zarc_accel_v1_collect(struct zarc_accel_v1 *a,uint64_t id,
    struct zarc_accel_work_v1 *out)
{
    if (!a || !out || !a->queue.bound || !id) return ZARC_INVALID;
    for (unsigned i=0;i<a->queue.capacity;++i)
        if (a->queue.jobs[i].id==id && a->queue.jobs[i].state!=ZARC_ACCEL_FREE) {
            struct zarc_accel_job job;
            const enum zarc_result result=zarc_accel_collect(&a->queue,id,&job);
            if (result==ZARC_OK) {
                *out=(struct zarc_accel_work_v1){job,a->requests[i],a->contract.provider};
                a->requests[i]=(struct zarc_accel_request_v1){0};
            }
            return result;
        }
    return ZARC_UNKNOWN;
}
#endif
