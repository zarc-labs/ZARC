/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-023)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Held cache/barrier adapter awaiting the selected DMA
 * device and coherency evidence; obligations are recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_DMA_BOUNDARY_H
#define ZARC_ZEPHYR_DMA_BOUNDARY_H
#include <zephyr/kernel.h>
#include <zephyr/cache.h>
#include <zephyr/sys/barrier.h>
#include "zarc/dma_ownership.h"

/* Stable target-admitted exclusive buffer storage. For cached memory,
 * the entire region must own complete cache lines; for coherent memory
 * the approved hardware memory map must establish actual coherency.
 * The native driver still owns DMA start, stop and completion. */
struct zarc_zephyr_dma_policy { bool cached,admitted; };
static inline enum zarc_result zarc_zephyr_dma_prepare(void *context,void *buffer,
    size_t size,enum zarc_dma_direction direction)
{
    const struct zarc_zephyr_dma_policy *p=context;
    if (!p || !p->admitted || !buffer || !size || k_is_in_isr() ||
        (direction!=ZARC_DMA_TO_DEVICE && direction!=ZARC_DMA_FROM_DEVICE))
        return ZARC_INVALID;
    if (p->cached) {
        size_t line=sys_cache_data_line_size_get();
        if (!line || (uintptr_t)buffer%line || size%line) return ZARC_DENIED;
        const int result=direction==ZARC_DMA_TO_DEVICE?
            sys_cache_data_flush_range(buffer,size):
            sys_cache_data_flush_and_invd_range(buffer,size);
        if (result) return ZARC_UNAVAILABLE;
    }
    barrier_dmem_fence_full();
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_dma_finish(void *context,void *buffer,
    size_t size,enum zarc_dma_direction direction)
{
    const struct zarc_zephyr_dma_policy *p=context;
    if (!p || !p->admitted || !buffer || !size || k_is_in_isr() ||
        (direction!=ZARC_DMA_TO_DEVICE && direction!=ZARC_DMA_FROM_DEVICE))
        return ZARC_INVALID;
    /* Only after independently synchronized completion/cancellation. */
    barrier_dmem_fence_full();
    if (p->cached) {
        size_t line=sys_cache_data_line_size_get();
        if (!line || (uintptr_t)buffer%line || size%line) return ZARC_DENIED;
        if (direction==ZARC_DMA_FROM_DEVICE && sys_cache_data_invd_range(buffer,size))
            return ZARC_UNAVAILABLE;
    }
    barrier_dmem_fence_full();
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_dma_bind(struct zarc_dma_owner *owner,
    void *buffer,size_t size,size_t alignment,struct zarc_zephyr_dma_policy *policy)
{
    if (!policy || !policy->admitted || k_is_in_isr()) return ZARC_DENIED;
    if (policy->cached) {
        const size_t line=sys_cache_data_line_size_get();
        if (!line || alignment<line || alignment%line) return ZARC_UNAVAILABLE;
    }
    return zarc_dma_init(owner,buffer,size,alignment,policy,
        zarc_zephyr_dma_prepare,zarc_zephyr_dma_finish);
}
#endif
