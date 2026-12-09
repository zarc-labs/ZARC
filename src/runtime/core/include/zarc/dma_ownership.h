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
/* Zero-initialize owner storage before first initialization.
 * Buffer and policy must remain live for the owner lifetime. Length and
 * address must both be multiples of the selected cache/transfer alignment.
 * The provider's prepare and finish functions must include the approved
 * ordering barriers even for coherent memory. Zero initialize the owner
 * before the first call: initialization reads the existing configured state,
 * so uninitialized storage is not a supported starting point. */
static inline enum zarc_result zarc_dma_init(struct zarc_dma_owner *o,
    void *buffer,size_t size,size_t alignment,void *context,
    zarc_dma_boundary prepare,zarc_dma_boundary finish)
{
    if (!o || !buffer || !size || !alignment ||
        (alignment & (alignment-1u)) || size % alignment || size-1u>UINTPTR_MAX-(uintptr_t)buffer ||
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

/* Zero-initialize registry before first registration.
 * Controller-owned registry: channel and buffer regions are exclusive.
 * Trusted target composition supplies physical channel identifiers and
 * the caller identity; native driver/MPU enforcement remains a platform
 * obligation. Register once, seal before use, serialize in the owner.
 * Zero initialize the registry before the first registration: the stored
 * count and seal flag are read, so uninitialized storage is unsupported. */
struct zarc_dma_binding {
    uint32_t channel,service;
    struct zarc_dma_owner *owner;
};
struct zarc_dma_registry {
    struct zarc_dma_binding entries[ZARC_MAX_RESOURCES];
    uint8_t count;
    bool sealed;
};
static inline enum zarc_result zarc_dma_register(
    struct zarc_dma_registry *r,uint32_t channel,uint32_t service,struct zarc_dma_owner *o)
{
    if (!r || !o || !o->configured || !channel || !service ||
        !o->buffer || !o->size ||
        o->size-1u>UINTPTR_MAX-(uintptr_t)o->buffer) return ZARC_INVALID;
    if (r->sealed || o->state!=ZARC_DMA_IDLE) return ZARC_CONFLICT;
    if (r->count>=ZARC_MAX_RESOURCES) return ZARC_FULL;
    uintptr_t begin=(uintptr_t)o->buffer,end=begin+(o->size-1u);
    for (uint8_t i=0;i<r->count;++i) {
        const struct zarc_dma_binding *b=&r->entries[i];
        uintptr_t first=(uintptr_t)b->owner->buffer,last=first+(b->owner->size-1u);
        if (b->channel==channel || b->owner==o ||
            (begin<=last && first<=end)) return ZARC_CONFLICT;
    }
    r->entries[r->count].channel=channel;
    r->entries[r->count].service=service;
    r->entries[r->count].owner=o;
    ++r->count;
    return ZARC_OK;
}
static inline enum zarc_result zarc_dma_seal(struct zarc_dma_registry *r)
{
    if (!r || !r->count || r->count>ZARC_MAX_RESOURCES) return ZARC_INVALID;
    if (r->sealed) return ZARC_CONFLICT;
    for (uint8_t i=0;i<r->count;++i)
        if (!zarc_dma_cpu_owned(r->entries[i].owner)) return ZARC_CONFLICT;
    r->sealed=true; return ZARC_OK;
}
static inline struct zarc_dma_owner *zarc_dma_registry_owner(
    struct zarc_dma_registry *r,uint32_t service,uint32_t channel)
{
    if (!r || !r->sealed || !service || !channel || r->count>ZARC_MAX_RESOURCES) return NULL;
    for (uint8_t i=0;i<r->count;++i)
        if (r->entries[i].service==service && r->entries[i].channel==channel)
            return r->entries[i].owner;
    return NULL;
}
static inline enum zarc_result zarc_dma_registry_begin(
    struct zarc_dma_registry *r,uint32_t service,uint32_t channel,
    enum zarc_dma_direction direction,uint32_t *token)
{
    struct zarc_dma_owner *o=zarc_dma_registry_owner(r,service,channel);
    return o?zarc_dma_begin(o,direction,token):ZARC_DENIED;
}
static inline enum zarc_result zarc_dma_registry_cancel(
    struct zarc_dma_registry *r,uint32_t service,uint32_t channel,uint32_t token)
{
    struct zarc_dma_owner *o=zarc_dma_registry_owner(r,service,channel);
    return o?zarc_dma_cancel(o,token):ZARC_DENIED;
}
/* Trusted completion path must establish that physical DMA has stopped. */
static inline enum zarc_result zarc_dma_registry_complete(
    struct zarc_dma_registry *r,uint32_t service,uint32_t channel,uint32_t token)
{
    struct zarc_dma_owner *o=zarc_dma_registry_owner(r,service,channel);
    return o?zarc_dma_complete(o,token):ZARC_DENIED;
}
#endif
