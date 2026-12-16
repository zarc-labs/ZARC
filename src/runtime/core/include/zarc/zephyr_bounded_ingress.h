/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_BOUNDED_INGRESS_H
#define ZARC_ZEPHYR_BOUNDED_INGRESS_H
#include <zephyr/kernel.h>
#include <string.h>
#include "zarc/core.h"

#define ZARC_INGRESS_BYTES 56u
struct zarc_ingress_message {
    uint32_t sequence,length;
    uint8_t bytes[ZARC_INGRESS_BYTES];
};
struct zarc_zephyr_ingress {
    struct k_mem_slab *slab;
    struct k_msgq *queue;
};
/* Static slab and static pointer queue. No critical-path heap allocation,
 * and no wait for either allocation or queue capacity. */
#define ZARC_CRITICAL_INGRESS_DEFINE(name,blocks,depth) \
    BUILD_ASSERT((blocks)>0 && (depth)>0 && (depth)<=(blocks)); \
    K_MEM_SLAB_DEFINE(name##_slab,sizeof(struct zarc_ingress_message),blocks,sizeof(void *)); \
    K_MSGQ_DEFINE(name##_queue,sizeof(void *),depth,_Alignof(void *)); \
    static const struct zarc_zephyr_ingress name={&name##_slab,&name##_queue}

static inline enum zarc_result zarc_zephyr_ingress_submit(
    const struct zarc_zephyr_ingress *ingress,uint32_t sequence,
    const void *bytes,size_t length)
{
    if (!ingress || !sequence || !bytes || !length || length>ZARC_INGRESS_BYTES)
        return ZARC_INVALID;
    void *block=NULL;
    if (k_mem_slab_alloc(ingress->slab,&block,K_NO_WAIT)!=0) return ZARC_FULL;
    struct zarc_ingress_message *message=block;
    memset(message,0,sizeof *message);
    message->sequence=sequence; message->length=(uint32_t)length;
    memcpy(message->bytes,bytes,length);
    if (k_msgq_put(ingress->queue,&block,K_NO_WAIT)!=0) {
        k_mem_slab_free(ingress->slab,block);
        return ZARC_FULL;
    }
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_ingress_take(
    const struct zarc_zephyr_ingress *ingress,struct zarc_ingress_message *out)
{
    if (!ingress || !out) return ZARC_INVALID;
    void *block=NULL;
    if (k_msgq_get(ingress->queue,&block,K_NO_WAIT)!=0) return ZARC_UNAVAILABLE;
    *out=*(struct zarc_ingress_message *)block;
    k_mem_slab_free(ingress->slab,block);
    return ZARC_OK;
}
#endif
