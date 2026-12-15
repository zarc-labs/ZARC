/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/ztest.h>
#include "zarc/zephyr_periodic.h"

static struct zarc_zephyr_periodic periodic;
ZTEST(rt008,test_native_timer_release_and_late_cycle)
{
    const uint32_t period=(uint32_t)k_ms_to_ticks_ceil32(100);
    const uint32_t slack=(uint32_t)k_ms_to_ticks_ceil32(40);
    const uint32_t deadline=(uint32_t)k_ms_to_ticks_ceil32(80);
    struct zarc_periodic snapshot;
    zassert_equal(zarc_zephyr_periodic_start(&periodic,1,period,slack,deadline),ZARC_OK);
    for (uint32_t n=1;n<=3;++n) {
        zassert_equal(zarc_zephyr_periodic_begin(&periodic,K_MSEC(300)),ZARC_OK);
        zassert_equal(zarc_zephyr_periodic_complete(&periodic,true),ZARC_OK);
        zassert_equal(zarc_zephyr_periodic_snapshot(&periodic,&snapshot),ZARC_OK);
        zassert_equal(snapshot.completed,n);
        zassert_equal(snapshot.due,(uint64_t)(n+1)*period);
        zassert_false(snapshot.active);
    }
    /* Stop consuming releases. Native timer continues to sample; the
     * nominal release must not be reset or caught up after a missed cycle. */
    k_sleep(K_MSEC(350));
    zassert_equal(zarc_zephyr_periodic_snapshot(&periodic,&snapshot),ZARC_UNAVAILABLE);
    zassert_true(snapshot.liveness_fault);
    zassert_true(snapshot.deadline_fault);
    zassert_equal(snapshot.completed,3);
    zassert_equal(snapshot.due,(uint64_t)4*period);
    zassert_equal(zarc_zephyr_periodic_begin(&periodic,K_NO_WAIT),ZARC_UNAVAILABLE);
    zassert_equal(zarc_zephyr_periodic_stop(&periodic),ZARC_OK);
}
ZTEST(rt008,test_counter_wrap)
{
    struct zarc_periodic monitor={0};
    zassert_equal(zarc_periodic_init(&monitor,1,UINT32_MAX-4,10,2,8),ZARC_OK);
    zassert_equal(zarc_periodic_begin(&monitor,1,5),ZARC_OK);
    zassert_equal(zarc_periodic_complete(&monitor,1,6,true),ZARC_OK);
    zassert_equal(monitor.elapsed,11);
    zassert_equal(monitor.due,20);
}
ZTEST(rt008,test_full_width_native_clock_guard)
{
    struct zarc_zephyr_periodic p={0};
    p.full_tick=UINT32_MAX-4u;
    zassert_equal(zarc_periodic_init(&p.monitor,1,(uint32_t)p.full_tick,10,2,8),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_poll_full(&p,p.full_tick+10),ZARC_OK);
    zassert_equal(p.monitor.elapsed,10);
    zassert_equal(zarc_zephyr_periodic_poll_full(&p,p.full_tick+UINT64_C(0x100000000)),ZARC_UNAVAILABLE);
    zassert_true(p.monitor.clock_fault);
}
ZTEST_SUITE(rt008,NULL,NULL,NULL,NULL,NULL);
