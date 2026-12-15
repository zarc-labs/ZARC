/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_reserved_dispatch.h"

K_MSGQ_DEFINE(core_in,sizeof(struct zarc_reserved_packet),1,_Alignof(struct zarc_reserved_packet));
K_MSGQ_DEFINE(core_out,sizeof(struct zarc_reserved_packet),1,_Alignof(struct zarc_reserved_packet));
K_MSGQ_DEFINE(bulk_in,sizeof(struct zarc_reserved_packet),2,_Alignof(struct zarc_reserved_packet));
K_MSGQ_DEFINE(bulk_out,sizeof(struct zarc_reserved_packet),1,_Alignof(struct zarc_reserved_packet));
K_SEM_DEFINE(bulk_ready,0,1);
K_SEM_DEFINE(bulk_continue,0,1);
K_SEM_DEFINE(bulk_active,0,1);
K_SEM_DEFINE(bulk_finish,0,1);
static struct k_thread core_worker,bulk_worker,bulk_producer;
K_THREAD_STACK_DEFINE(core_stack,2048);
K_THREAD_STACK_DEFINE(bulk_stack,2048);
K_THREAD_STACK_DEFINE(producer_stack,2048);
static struct zarc_reserved_dispatch dispatch;
static enum zarc_result bulk_denied,bulk_full,bulk_send,bulk_backpressure,core_send;
static int producer_release_status,worker_release_status;
static void produce_bulk(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    struct zarc_reserved_packet packet={.sequence=1,.length=1,.bytes={11}};
    bulk_denied=zarc_reserved_submit(&dispatch,ZARC_RESERVED_CORE,&packet);
    bulk_send=zarc_reserved_submit(&dispatch,ZARC_RESERVED_BULK,&packet);
    ++packet.sequence;
    if (zarc_reserved_submit(&dispatch,ZARC_RESERVED_BULK,&packet)!=ZARC_OK)
        bulk_send=ZARC_UNKNOWN;
    ++packet.sequence;
    bulk_full=zarc_reserved_submit(&dispatch,ZARC_RESERVED_BULK,&packet);
    k_sem_give(&bulk_ready);
    producer_release_status=k_sem_take(&bulk_finish,K_SECONDS(10));
}
static void run_bulk(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    struct zarc_reserved_packet packet;
    if (zarc_reserved_take(&dispatch,ZARC_RESERVED_BULK,&packet,K_SECONDS(1))==ZARC_OK &&
        zarc_reserved_publish(&dispatch,ZARC_RESERVED_BULK,&packet)==ZARC_OK &&
        zarc_reserved_take(&dispatch,ZARC_RESERVED_BULK,&packet,K_SECONDS(1))==ZARC_OK)
        bulk_backpressure=zarc_reserved_publish(&dispatch,ZARC_RESERVED_BULK,&packet);
    else bulk_backpressure=ZARC_UNKNOWN;
    k_sem_give(&bulk_active);
    /* Leave the saturated bulk transport pending while core executes. */
    worker_release_status=k_sem_take(&bulk_continue,K_SECONDS(5));
}
static void run_core(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    struct zarc_reserved_packet packet;
    if (zarc_reserved_take(&dispatch,ZARC_RESERVED_CORE,&packet,K_SECONDS(1))==ZARC_OK)
        core_send=zarc_reserved_publish(&dispatch,ZARC_RESERVED_CORE,&packet);
    else core_send=ZARC_UNKNOWN;
}
ZTEST(rt014,test_core_service_with_bulk_backpressure)
{
    k_thread_create(&core_worker,core_stack,K_THREAD_STACK_SIZEOF(core_stack),run_core,
        NULL,NULL,NULL,K_PRIO_PREEMPT(1),0,K_FOREVER);
    k_thread_create(&bulk_worker,bulk_stack,K_THREAD_STACK_SIZEOF(bulk_stack),run_bulk,
        NULL,NULL,NULL,K_PRIO_PREEMPT(3),0,K_FOREVER);
    k_thread_create(&bulk_producer,producer_stack,K_THREAD_STACK_SIZEOF(producer_stack),produce_bulk,
        NULL,NULL,NULL,K_PRIO_PREEMPT(2),0,K_FOREVER);
    const struct zarc_reserved_channel core={
        &core_in,&core_out,k_current_get(),&core_worker,k_current_get(),8};
    struct zarc_reserved_channel bulk={
        &bulk_in,&bulk_out,&bulk_producer,&bulk_worker,&bulk_producer,32};
    bulk.egress=&core_out;
    zassert_equal(zarc_reserved_admit(&dispatch,&core,&bulk),ZARC_CONFLICT);
    bulk.egress=&bulk_out;
    const struct zarc_reserved_packet preexisting={.sequence=1,.length=1};
    zassert_equal(k_msgq_put(&core_in,&preexisting,K_NO_WAIT),0);
    zassert_equal(zarc_reserved_admit(&dispatch,&core,&bulk),ZARC_CONFLICT);
    zassert_false(dispatch.admitted);
    k_msgq_purge(&core_in);
    zassert_equal(zarc_reserved_admit(&dispatch,&core,&bulk),ZARC_OK);
    k_thread_start(&bulk_producer);
    zassert_equal(k_sem_take(&bulk_ready,K_SECONDS(1)),0);
    zassert_equal(bulk_denied,ZARC_DENIED);
    zassert_equal(bulk_send,ZARC_OK);
    zassert_equal(bulk_full,ZARC_FULL);
    zassert_equal(k_msgq_num_used_get(&bulk_in),2);
    k_thread_start(&bulk_worker);
    zassert_equal(k_sem_take(&bulk_active,K_SECONDS(1)),0);
    zassert_equal(bulk_backpressure,ZARC_FULL);
    zassert_equal(k_msgq_num_used_get(&bulk_out),1);
    struct zarc_reserved_packet packet={.sequence=77,.length=9};
    zassert_equal(zarc_reserved_submit(&dispatch,ZARC_RESERVED_CORE,&packet),ZARC_INVALID);
    packet.length=1;
    packet.bytes[0]=42;
    zassert_equal(zarc_reserved_submit(&dispatch,ZARC_RESERVED_CORE,&packet),ZARC_OK);
    k_thread_start(&core_worker);
    zassert_equal(zarc_reserved_receive(&dispatch,ZARC_RESERVED_CORE,&packet,K_SECONDS(1)),ZARC_OK);
    zassert_equal(packet.sequence,77);
    zassert_equal(packet.bytes[0],42);
    /* A higher-priority receiver may wake before publish returns. Join
     * the worker before reading its completion result. */
    zassert_equal(k_thread_join(&core_worker,K_SECONDS(1)),0);
    zassert_equal(core_send,ZARC_OK);
    zassert_equal(k_msgq_num_used_get(&bulk_out),1);
    k_sem_give(&bulk_continue);
    k_sem_give(&bulk_finish);
    zassert_equal(k_thread_join(&bulk_worker,K_SECONDS(1)),0);
    zassert_equal(k_thread_join(&bulk_producer,K_SECONDS(1)),0);
    zassert_equal(producer_release_status,0);
    zassert_equal(worker_release_status,0);
}
ZTEST_SUITE(rt014,NULL,NULL,NULL,NULL,NULL);
