/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/atomic.h>
#include "zarc/zephyr_context_inventory.h"

static struct zarc_native_thread_inventory startup,steady;
static struct zarc_native_callback_probe timer_probe,work_probe;
static struct k_work observed_work;
static struct k_thread selected_worker;
K_THREAD_STACK_DEFINE(selected_stack,2048);
K_SEM_DEFINE(worker_started,0,1);
K_SEM_DEFINE(worker_release,0,1);
K_SEM_DEFINE(work_done,0,1);
static struct k_work_sync work_sync;
static atomic_t submission_failed;
static int worker_release_status;
static void worker(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    k_sem_give(&worker_started);
    worker_release_status=k_sem_take(&worker_release,K_SECONDS(5));
}
static void work_handler(struct k_work *work)
{
    (void)work;
    zarc_native_callback_mark(&work_probe);
    k_sem_give(&work_done);
}
static void timer_handler(struct k_timer *timer)
{
    (void)timer;
    zarc_native_callback_mark(&timer_probe);
    if (k_work_submit(&observed_work)<0) {
        atomic_set(&submission_failed,1);
        k_sem_give(&work_done);
    }
}
K_TIMER_DEFINE(observed_timer,timer_handler,NULL);
static const struct zarc_native_thread_record *find(
    const struct zarc_native_thread_inventory *inventory,const char *name)
{
    for (size_t i=0;i<inventory->count;++i)
        if (!strcmp(inventory->records[i].name,name)) return &inventory->records[i];
    return NULL;
}
static void emit(const char *phase,const struct zarc_native_thread_inventory *inventory)
{
    printk("ZARC-RT019 %s count=%u unnamed=%u duplicate=%u overflow=%u\n",
        phase,(unsigned)inventory->count,inventory->unnamed,inventory->duplicate,inventory->overflow);
    for (size_t i=0;i<inventory->count;++i)
        printk("ZARC-RT019 %s thread=%s priority=%d usable_stack=%u\n",phase,
            inventory->records[i].name,inventory->records[i].priority,
            (unsigned)inventory->records[i].usable_stack_bytes);
}
ZTEST(rt019,test_startup_and_steady_native_inventory)
{
    k_work_init(&observed_work,work_handler);
    k_thread_create(&selected_worker,selected_stack,K_THREAD_STACK_SIZEOF(selected_stack),
        worker,NULL,NULL,NULL,K_PRIO_PREEMPT(1),0,K_FOREVER);
    zassert_equal(k_thread_name_set(&selected_worker,"zarc-selected"),0);
    enum zarc_result startup_result=zarc_native_collect_threads(&startup);
    emit("startup",&startup);
    zassert_true(startup_result==ZARC_OK || startup_result==ZARC_UNAVAILABLE);
    zassert_false(startup.overflow);
    const struct zarc_native_thread_record *s=find(&startup,"zarc-selected");
    zassert_not_null(s);
    zassert_equal(s->priority,K_PRIO_PREEMPT(1));
    zassert_true(s->usable_stack_bytes>0);
    k_thread_start(&selected_worker);
    zassert_equal(k_sem_take(&worker_started,K_SECONDS(1)),0);
    k_timer_start(&observed_timer,K_MSEC(10),K_NO_WAIT);
    zassert_equal(k_sem_take(&work_done,K_SECONDS(1)),0);
    zassert_equal(atomic_get(&submission_failed),0);
    (void)k_work_flush(&observed_work,&work_sync);
    enum zarc_result steady_result=zarc_native_collect_threads(&steady);
    emit("steady",&steady);
    zassert_true(steady_result==ZARC_OK || steady_result==ZARC_UNAVAILABLE);
    zassert_false(steady.overflow);
    const struct zarc_native_thread_record *t=find(&steady,"zarc-selected");
    zassert_not_null(t);
    zassert_equal(t->usable_stack_bytes,s->usable_stack_bytes);
    zassert_equal(t->priority,s->priority);
    struct zarc_native_callback_record timer=zarc_native_callback_snapshot(&timer_probe);
    struct zarc_native_callback_record work=zarc_native_callback_snapshot(&work_probe);
    zassert_equal(timer.count,1);
    zassert_true(timer.in_isr);
    zassert_false(timer.in_thread);
    zassert_equal(work.count,1);
    zassert_true(work.in_thread);
    zassert_false(work.in_isr);
    printk("ZARC-RT019 steady timer_isr=%u work_thread=%u completeness=NOT_ASSESSED\n",
        timer.in_isr,work.in_thread);
    k_sem_give(&worker_release);
    zassert_equal(k_thread_join(&selected_worker,K_SECONDS(1)),0);
    zassert_equal(worker_release_status,0);
}
ZTEST_SUITE(rt019,NULL,NULL,NULL,NULL,NULL);
