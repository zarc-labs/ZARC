/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_health.h"

static struct zarc_zephyr_periodic liveness,deadline,logical,unconfigured,healthy;

static void start(struct zarc_zephyr_periodic *p)
{
    zassert_equal(zarc_zephyr_periodic_start(p,1,k_ms_to_ticks_ceil32(200),
        k_ms_to_ticks_ceil32(40),k_ms_to_ticks_ceil32(160)),ZARC_OK);
}
static uint32_t faults(struct zarc_zephyr_periodic *p)
{
    const struct zarc_health_context context={1,p};
    struct zarc_health_report report;
    zassert_equal(zarc_zephyr_health_report(&context,1,&report),ZARC_OK);
    zassert_equal(report.degraded,report.entries[0].faults!=0);
    return report.entries[0].faults;
}
ZTEST(rt015,test_native_liveness)
{
    start(&liveness);
    k_sleep(K_MSEC(280));
    zassert_equal(faults(&liveness),ZARC_HEALTH_LIVENESS);
    zassert_equal(zarc_zephyr_periodic_stop(&liveness),ZARC_OK);
}
ZTEST(rt015,test_native_deadline)
{
    start(&deadline);
    zassert_equal(zarc_zephyr_periodic_begin(&deadline,K_MSEC(500)),ZARC_OK);
    k_sleep(K_MSEC(180));
    zassert_equal(faults(&deadline),ZARC_HEALTH_DEADLINE);
    zassert_equal(zarc_zephyr_periodic_stop(&deadline),ZARC_OK);
}
ZTEST(rt015,test_native_logical_failure)
{
    start(&logical);
    zassert_equal(zarc_zephyr_periodic_begin(&logical,K_MSEC(500)),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_complete(&logical,false),ZARC_UNAVAILABLE);
    zassert_equal(faults(&logical),ZARC_HEALTH_LOGICAL);
    zassert_equal(zarc_zephyr_periodic_stop(&logical),ZARC_OK);
}
ZTEST(rt015,test_aggregate_and_unavailable)
{
    start(&healthy);
    const struct zarc_health_context contexts[]={{1,&healthy},{2,&unconfigured}};
    struct zarc_health_report report;
    zassert_equal(zarc_zephyr_health_report(contexts,2,&report),ZARC_OK);
    zassert_true(report.degraded);
    zassert_equal(report.entries[0].faults,0);
    zassert_equal(report.entries[1].faults,ZARC_HEALTH_UNAVAILABLE);
    const struct zarc_health_context duplicate[]={{1,&healthy},{1,&unconfigured}};
    zassert_equal(zarc_zephyr_health_report(duplicate,2,&report),ZARC_CONFLICT);
    zassert_equal(zarc_zephyr_periodic_stop(&healthy),ZARC_OK);
}
static struct zarc_zephyr_periodic missed_worker;
static struct zarc_health_supervisor independent;
static struct k_thread supervisor_thread;
K_THREAD_STACK_DEFINE(supervisor_stack,2048);
static unsigned reaction_count;
static enum zarc_result bind_result,poll_result;
static bool benign_reaction(void *context,uint32_t id,uint32_t faults)
{
    ARG_UNUSED(context);
    ++reaction_count;
    return id==1 && (faults&ZARC_HEALTH_LIVENESS)!=0;
}
static void independent_worker(void *a,void *b,void *c)
{
    ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
    const struct zarc_health_context monitored={1,&missed_worker};
    bind_result=zarc_health_supervisor_bind(&independent,&monitored,
        k_ms_to_ticks_ceil32(100),k_ms_to_ticks_ceil32(100),benign_reaction,NULL);
    if (bind_result!=ZARC_OK) return;
    for (unsigned i=0;i<20;++i) {
        k_sleep(K_MSEC(25));
        poll_result=zarc_health_supervisor_poll(&independent);
        if (poll_result!=ZARC_OK) {
            (void)zarc_health_supervisor_poll(&independent);
            return;
        }
    }
}
ZTEST(rt015,test_independent_response_when_worker_never_runs)
{
    start(&missed_worker);
    const struct zarc_health_context monitored={1,&missed_worker};
    zassert_equal(zarc_health_supervisor_bind(&independent,&monitored,100,100,
        benign_reaction,NULL),ZARC_DENIED);
    k_thread_create(&supervisor_thread,supervisor_stack,K_THREAD_STACK_SIZEOF(supervisor_stack),
        independent_worker,NULL,NULL,NULL,K_PRIO_PREEMPT(1),0,K_NO_WAIT);
    const int joined=k_thread_join(&supervisor_thread,K_SECONDS(2));
    const enum zarc_result stopped=zarc_zephyr_periodic_stop(&missed_worker);
    zassert_equal(joined,0);
    zassert_equal(stopped,ZARC_OK);
    zassert_equal(bind_result,ZARC_OK);
    zassert_equal(poll_result,ZARC_UNAVAILABLE);
    zassert_true(independent.faults&ZARC_HEALTH_LIVENESS);
    zassert_true(independent.response_met);
    zassert_false(independent.supervisor_late);
    zassert_equal(reaction_count,1);
}
ZTEST_SUITE(rt015,NULL,NULL,NULL,NULL,NULL);
