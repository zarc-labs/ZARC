/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_context_inventory.h"
#include "zarc_runnable_allocations.h"
BUILD_ASSERT(ZARC_ALLOC_COUNT==1);
BUILD_ASSERT(ZARC_ALLOC_PRIORITY_MIN==-CONFIG_NUM_COOP_PRIORITIES);
BUILD_ASSERT(ZARC_ALLOC_PRIORITY_MAX==CONFIG_NUM_PREEMPT_PRIORITIES-1);
BUILD_ASSERT(ZARC_ALLOC_0_HAS_PRIORITY && ZARC_ALLOC_0_HAS_STACK_BYTES);
BUILD_ASSERT(ZARC_ALLOC_0_PRIORITY>=ZARC_ALLOC_PRIORITY_MIN &&
             ZARC_ALLOC_0_PRIORITY<=ZARC_ALLOC_PRIORITY_MAX);
BUILD_ASSERT(ZARC_ALLOC_0_HAS_PERIOD_NS && ZARC_ALLOC_0_HAS_DEADLINE_NS);
BUILD_ASSERT(ZARC_ALLOC_0_CPU_NS<=ZARC_ALLOC_0_DEADLINE_NS);
static struct k_thread allocated_thread;
K_THREAD_STACK_DEFINE(allocated_stack,ZARC_ALLOC_0_STACK_BYTES);
K_SEM_DEFINE(released,0,ZARC_ALLOC_0_QUEUE_ITEMS);
K_SEM_DEFINE(finish,0,1);
static struct zarc_native_thread_inventory inventory;
static int finish_status;
static void run(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    k_sleep(K_NSEC(ZARC_ALLOC_0_PERIOD_NS));
    k_sem_give(&released);
    finish_status=k_sem_take(&finish,K_SECONDS(5));
}
ZTEST(rt002,test_generated_descriptor_drives_real_thread)
{
    BUILD_ASSERT(K_THREAD_STACK_SIZEOF(allocated_stack)>=ZARC_ALLOC_0_STACK_BYTES);
    k_thread_create(&allocated_thread,allocated_stack,K_THREAD_STACK_SIZEOF(allocated_stack),
        run,NULL,NULL,NULL,ZARC_ALLOC_0_PRIORITY,0,K_FOREVER);
    zassert_equal(k_thread_name_set(&allocated_thread,ZARC_ALLOC_0_ID),0);
    k_thread_start(&allocated_thread);
    zassert_equal(k_sem_take(&released,K_SECONDS(1)),0);
    const enum zarc_result result=zarc_native_collect_threads(&inventory);
    zassert_equal(result,(inventory.overflow || inventory.unnamed || inventory.duplicate) ? ZARC_UNAVAILABLE : ZARC_OK);
    zassert_false(inventory.overflow);
    const struct zarc_native_thread_record *selected=NULL;
    for (size_t i=0;i<inventory.count;++i)
        if (!strcmp(inventory.records[i].name,ZARC_ALLOC_0_ID)) {
            zassert_is_null(selected);
            selected=&inventory.records[i];
        }
    zassert_not_null(selected);
    zassert_equal(selected->priority,ZARC_ALLOC_0_PRIORITY);
    zassert_true(selected->usable_stack_bytes>0);
    zassert_true(selected->usable_stack_bytes<=K_THREAD_STACK_SIZEOF(allocated_stack));
    k_sem_give(&finish);
    zassert_equal(k_thread_join(&allocated_thread,K_SECONDS(1)),0);
    zassert_equal(finish_status,0);
}
ZTEST_SUITE(rt002,NULL,NULL,NULL,NULL,NULL);
