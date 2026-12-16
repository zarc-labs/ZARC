/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "zarc/zephyr_event_work.h"
int zarc_core_test(void);
static struct zarc_zephyr_event_work occurrences;
static struct k_work blocker;
static struct k_work_sync sync;
K_SEM_DEFINE(blocker_started,0,1);
K_SEM_DEFINE(blocker_release,0,1);
K_SEM_DEFINE(isr_done,0,1);
K_SEM_DEFINE(consumed,0,1);
static uint32_t observed;
static enum zarc_result observed_result;
static bool overflow_round, isr_ok;

static void block_executor(struct k_work *work)
{
    (void)work;
    k_sem_give(&blocker_started);
    (void)k_sem_take(&blocker_release,K_SECONDS(2));
}
static void consume(void *context, enum zarc_result result, uint32_t count)
{
    (void)context;
    observed_result=result;
    observed=count;
    k_sem_give(&consumed);
}
static void occurrence_isr(struct k_timer *timer)
{
    (void)timer;
    isr_ok=k_is_in_isr();
    if (overflow_round) {
        isr_ok &= zarc_zephyr_event_record(&occurrences,UINT32_MAX)==ZARC_OK;
        isr_ok &= zarc_zephyr_event_record(&occurrences,1)==ZARC_FULL;
    } else {
        for (uint32_t n=1;n<=3;++n)
            isr_ok &= zarc_zephyr_event_record(&occurrences,n)==ZARC_OK;
    }
    k_sem_give(&isr_done);
}
K_TIMER_DEFINE(occurrence_timer,occurrence_isr,NULL);

static int native_occurrence_test(void)
{
    zarc_zephyr_event_init(&occurrences,&k_sys_work_q,consume,NULL);
    k_work_init(&blocker,block_executor);
    for (unsigned round=0;round<2;++round) {
        overflow_round=round!=0;
        if (k_work_submit(&blocker)<0 ||
            k_sem_take(&blocker_started,K_SECONDS(1))) return 1;
        k_timer_start(&occurrence_timer,K_MSEC(10),K_NO_WAIT);
        int wait_result=k_sem_take(&isr_done,K_SECONDS(1));
        k_sem_give(&blocker_release);
        if (wait_result || !isr_ok ||
            k_sem_take(&consumed,K_SECONDS(1))) return 1;
        (void)k_work_flush(&occurrences.work,&sync);
        (void)k_work_flush(&blocker,&sync);
        if (!overflow_round) {
            if (observed_result!=ZARC_OK || observed!=6 ||
                zarc_zephyr_event_fault(&occurrences)) return 1;
        } else if (observed_result!=ZARC_UNKNOWN || observed!=0 ||
                   !zarc_zephyr_event_fault(&occurrences)) return 1;
    }
    printk("ZARC-RT-017 native ISR coalescing and overflow PASS\n");
    return 0;
}
int main(void)
{
    printk("ZARC-CORE START\n");
    int result=zarc_core_test();
    if (!result) result=native_occurrence_test();
    size_t unused=0;
    int err=k_thread_stack_space_get(k_current_get(),&unused);
    if (!err) printk("ZARC-CORE STACK UNUSED %u\n",(unsigned int)unused);
    else printk("ZARC-CORE STACK UNAVAILABLE %d\n",err);
    printk("ZARC-CORE EXIT %d\n",result);
    return result;
}
