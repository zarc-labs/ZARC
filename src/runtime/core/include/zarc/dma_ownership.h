/* SPDX-License-Identifier: MIT */
#ifndef ZARC_DMA_OWNERSHIP_H
#define ZARC_DMA_OWNERSHIP_H
#include "zarc/core.h"

/* Candidate serialized owner. The selected native provider is responsible
 * for actual target cache maintenance, barriers and synchronization.
 * Neither callbacks nor tokens authorize access to arbitrary memory. */
enum zarc_dma_direction { ZARC_DMA_TO_DEVICE, ZARC_DMA_FROM_DEVICE };
enum zarc_dma_state { ZARC_DMA_IDLE, ZARC_DMA_PREPARING, ZARC_DMA_ACTIVE, ZARC_DMA_CANCEL_PENDING, ZARC_DMA_FAULT };
typedef enum zarc_result (*zarc_dma_boundary)(void *,void *,size_t,enum zarc_dma_direction);
struct zarc_dma_owner {
    void *buffer, *context;
    size_t size, alignment;
    uint32_t generation;
    enum zarc_dma_state state;
    enum zarc_dma_direction direction;
    bool configured;
    zarc_dma_boundary prepare, finish;
};
/* Buffer and policy must remain live for the owner lifetime. Length and
 * address must both be multiples of the selected cache/transfer alignment.
 * The provider's prepare and finish functions must include the approved
 * ordering barriers even for coherent memory. */
static inline enum zarc_result zarc_dma_init(struct zarc_dma_owner *o,
    void *buffer,size_t size,size_t alignment,void *context,
    zarc_dma_boundary prepare,zarc_dma_boundary finish)
{
    if (!o || !buffer || !size || !alignment ||
        (alignment & (alignment-1u)) || size % alignment ||
        (uintptr_t)buffer % alignment || !prepare || !finish) return ZARC_INVALID;
    if (o->configured) return ZARC_CONFLICT;
    struct zarc_dma_owner next = {0};
    next.buffer=buffer; next.size=size; next.alignment=alignment; next.context=context;
    next.prepare=prepare; next.finish=finish; next.configured=true;
    *o=next; return ZARC_OK;
}
static inline enum zarc_result zarc_dma_begin(struct zarc_dma_owner *o,
    enum zarc_dma_direction direction,uint32_t *token)
{
    if (!o || !o->configured || !token ||
        (direction!=ZARC_DMA_TO_DEVICE && direction!=ZARC_DMA_FROM_DEVICE))
        return ZARC_INVALID;
    if (o->state!=ZARC_DMA_IDLE) return ZARC_CONFLICT;
    if (o->generation==UINT32_MAX) return ZARC_FULL;
    o->direction=direction;
    /* Block re-entry before calling the native boundary. A failed
     * boundary leaves ownership unknown and cannot permit CPU reuse. */
    o->state=ZARC_DMA_PREPARING;
    if (o->prepare(o->context,o->buffer,o->size,direction)!=ZARC_OK) {
        o->state=ZARC_DMA_FAULT; return ZARC_UNAVAILABLE;
    }
    *token=++o->generation;
    o->state=ZARC_DMA_ACTIVE;
    return ZARC_OK;
}
static inline enum zarc_result zarc_dma_cancel(struct zarc_dma_owner *o,uint32_t token)
{
    if (!o || !o->configured || !token) return ZARC_INVALID;
    if (token!=o->generation) return ZARC_UNKNOWN;
    if (o->state==ZARC_DMA_CANCEL_PENDING) return ZARC_OK;
    if (o->state!=ZARC_DMA_ACTIVE) return ZARC_CONFLICT;
    o->state=ZARC_DMA_CANCEL_PENDING;
    return ZARC_OK;
}
/* Only a trusted native completion or synchronized cancel path may call
 * this after the device has ceased all accesses. It is not a stop command.
 * Failed finish latches fault; no in-place recovery or silent reuse. */
static inline enum zarc_result zarc_dma_complete(struct zarc_dma_owner *o,uint32_t token)
{
    if (!o || !o->configured || !token) return ZARC_INVALID;
    if (token!=o->generation) return ZARC_UNKNOWN;
    if (o->state!=ZARC_DMA_ACTIVE && o->state!=ZARC_DMA_CANCEL_PENDING) return ZARC_CONFLICT;
    o->state=ZARC_DMA_FAULT;
    if (o->finish(o->context,o->buffer,o->size,o->direction)!=ZARC_OK)
        return ZARC_UNAVAILABLE;
    o->state=ZARC_DMA_IDLE;
    return ZARC_OK;
}
static inline bool zarc_dma_cpu_owned(const struct zarc_dma_owner *o)
{
    return o && o->configured && o->state==ZARC_DMA_IDLE;
}
#endif
