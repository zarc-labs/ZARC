/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include <zephyr/sys/printk.h>
#include "zarc/zephyr_bounded_ingress.h"

ZARC_CRITICAL_INGRESS_DEFINE(critical,4,2);
ZTEST(rt005,test_native_slab_and_queue_boundaries)
{
    void *blocks[4],*extra=NULL;
    for (size_t i=0;i<4;++i)
        zassert_equal(k_mem_slab_alloc(critical.slab,&blocks[i],K_NO_WAIT),0);
    zassert_not_equal(k_mem_slab_alloc(critical.slab,&extra,K_NO_WAIT),0);
    const uint8_t payload[]={1,2,3};
    zassert_equal(zarc_zephyr_ingress_submit(&critical,1,payload,sizeof payload),ZARC_FULL);
    for (size_t i=0;i<4;++i) k_mem_slab_free(critical.slab,blocks[i]);
    zassert_equal(k_mem_slab_num_used_get(critical.slab),0);
    zassert_equal(zarc_zephyr_ingress_submit(&critical,1,payload,sizeof payload),ZARC_OK);
    zassert_equal(zarc_zephyr_ingress_submit(&critical,2,payload,sizeof payload),ZARC_OK);
    zassert_equal(zarc_zephyr_ingress_submit(&critical,3,payload,sizeof payload),ZARC_FULL);
    zassert_equal(k_msgq_num_used_get(critical.queue),2);
    zassert_equal(k_mem_slab_num_used_get(critical.slab),2);
    struct zarc_ingress_message message;
    for (uint32_t n=1;n<=2;++n) {
        zassert_equal(zarc_zephyr_ingress_take(&critical,&message),ZARC_OK);
        zassert_equal(message.sequence,n);
        zassert_equal(message.length,sizeof payload);
        zassert_mem_equal(message.bytes,payload,sizeof payload);
    }
    zassert_equal(zarc_zephyr_ingress_take(&critical,&message),ZARC_UNAVAILABLE);
    zassert_equal(k_mem_slab_num_used_get(critical.slab),0);
    zassert_equal(zarc_zephyr_ingress_submit(&critical,4,payload,sizeof payload),ZARC_OK);
    zassert_equal(zarc_zephyr_ingress_take(&critical,&message),ZARC_OK);
    zassert_equal(message.sequence,4);
    printk("ZARC-RT005 slab_payload_bytes=%u queue_payload_bytes=%u main_stack_config_bytes=%u\n",
        (unsigned)(4*sizeof(struct zarc_ingress_message)),(unsigned)(2*sizeof(void *)),
        (unsigned)CONFIG_MAIN_STACK_SIZE);
}
ZTEST_SUITE(rt005,NULL,NULL,NULL,NULL,NULL);
