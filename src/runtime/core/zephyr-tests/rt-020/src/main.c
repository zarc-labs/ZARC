/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include <zephyr/sys/atomic.h>
#include "zarc/zephyr_work_buffer.h"

static struct zarc_zephyr_buffer_executor executor,forbidden_executor;
static struct k_work_q queue;
K_THREAD_STACK_DEFINE(queue_stack,2048);
K_SEM_DEFINE(running,0,1);
K_SEM_DEFINE(release_callback,0,1);
static atomic_t completed,owner_refused,executor_refused;
static void release_timer_callback(struct k_timer *timer)
{
    (void)timer;
    k_sem_give(&release_callback);
}
K_TIMER_DEFINE(release_timer,release_timer_callback,NULL);

static void execute(void *context,uint8_t *bytes,size_t size)
{
    (void)context;
    struct zarc_buffer_ticket ignored;
    uint8_t *pointer;
    atomic_set(&owner_refused,zarc_zephyr_buffer_acquire(&executor,&ignored,&pointer)==ZARC_DENIED);
    atomic_set(&executor_refused,zarc_zephyr_buffer_init(&forbidden_executor,&queue)==ZARC_DENIED);
    k_sem_give(&running);
    if (k_sem_take(&release_callback,K_SECONDS(1))==0 &&
        size==ZARC_WORK_BUFFER_SIZE && bytes[0]==42) {
        bytes[0]=43;
        atomic_set(&completed,1);
    }
}
ZTEST(rt020,test_running_cancel_retains_buffer_until_callback_exits)
{
    k_work_queue_init(&queue);
    k_work_queue_start(&queue,queue_stack,K_THREAD_STACK_SIZEOF(queue_stack),
        K_PRIO_PREEMPT(1),NULL);
    zassert_equal(zarc_zephyr_buffer_init(&executor,&queue),ZARC_OK);
    zassert_equal(zarc_zephyr_buffer_init(&executor,&queue),ZARC_CONFLICT);
    struct zarc_buffer_ticket tickets[ZARC_WORK_BUFFER_COUNT],extra,reuse;
    uint8_t *bytes;
    for (size_t n=0;n<ZARC_WORK_BUFFER_COUNT;++n)
        zassert_equal(zarc_zephyr_buffer_acquire(&executor,&tickets[n],&bytes),ZARC_OK);
    executor.pool.slots[tickets[0].slot].bytes[0]=42;
    zassert_equal(zarc_zephyr_buffer_submit(&executor,tickets[0],execute,NULL),ZARC_OK);
    zassert_equal(k_sem_take(&running,K_SECONDS(1)),0);
    zassert_equal(zarc_zephyr_buffer_acquire(&executor,&extra,&bytes),ZARC_FULL);
    /* Independent timer releases the already-running callback while the
     * owner synchronously waits for cancellation. */
    k_timer_start(&release_timer,K_MSEC(50),K_NO_WAIT);
    struct zarc_buffer_completion result;
    zassert_equal(zarc_zephyr_buffer_finish(&executor,tickets[0],true,&result),ZARC_OK);
    zassert_true(result.cancellation_requested);
    zassert_equal(result.outcome,ZARC_WORK_COMPLETED);
    zassert_equal(atomic_get(&completed),1);
    zassert_equal(atomic_get(&owner_refused),1);
    zassert_equal(atomic_get(&executor_refused),1);
    zassert_equal(zarc_zephyr_buffer_acquire(&executor,&reuse,&bytes),ZARC_OK);
    zassert_equal(reuse.slot,tickets[0].slot);
    zassert_not_equal(reuse.generation,tickets[0].generation);
    zassert_equal(bytes[0],0);
    zassert_equal(zarc_zephyr_buffer_finish(&executor,tickets[0],true,&result),ZARC_UNKNOWN);
    zassert_equal(zarc_zephyr_buffer_release_reserved(&executor,reuse),ZARC_OK);
    for (size_t n=1;n<ZARC_WORK_BUFFER_COUNT;++n)
        zassert_equal(zarc_zephyr_buffer_release_reserved(&executor,tickets[n]),ZARC_OK);
    /* Zephyr requires the queue to be plugged before stopping it. All
     * submitted work has already completed and all reservations are free. */
    zassert_true(k_work_queue_drain(&queue,true)>=0);
    zassert_equal(k_work_queue_stop(&queue,K_SECONDS(1)),0);
}
ZTEST_SUITE(rt020,NULL,NULL,NULL,NULL,NULL);
