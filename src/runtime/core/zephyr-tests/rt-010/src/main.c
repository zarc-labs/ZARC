/* SPDX-License-Identifier: MIT */
#include <zephyr/ztest.h>
#include "zarc/zephyr_periodic.h"
#include "zarc/zephyr_resource_measurement.h"
#include "zarc/zephyr_interference_probe.h"

static struct zarc_zephyr_periodic periodic;
static struct zarc_campaign_capture capture;
struct marker_fixture { unsigned rising,falling; bool high,fail; };
static struct marker_fixture marker;
static int marker_write(void *context,bool high)
{
    struct marker_fixture *m=context;
    if (m->fail || m->high==high) return -1;
    m->high=high;
    if (high) ++m->rising;
    else ++m->falling;
    return 0;
}

ZTEST(rt010,test_native_capture)
{
    struct zarc_campaign_sample row;
    struct zarc_campaign_status status;
    zassert_equal(zarc_zephyr_periodic_attach_capture(&periodic,&capture),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_attach_marker(&periodic,marker_write,&marker),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_start(&periodic,1,k_ms_to_ticks_ceil32(100),
        k_ms_to_ticks_ceil32(40),k_ms_to_ticks_ceil32(80)),ZARC_OK);
    for (uint64_t n=0;n<3;++n) {
        zassert_equal(zarc_zephyr_periodic_begin(&periodic,K_MSEC(300)),ZARC_OK);
        zassert_equal(zarc_zephyr_periodic_complete(&periodic,true),ZARC_OK);
        zassert_equal(zarc_zephyr_periodic_capture_read(&periodic,&row,&status),ZARC_OK);
        zassert_equal(row.sequence,n);
        zassert_true(row.completion_tick>=row.release_tick);
        zassert_true(row.logical_ok);
        zassert_equal(status.lost,0);
        zassert_false(status.fault);
    }
    zassert_equal(zarc_zephyr_periodic_stop(&periodic),ZARC_OK);
    zassert_equal(marker.rising,3);
    zassert_equal(marker.falling,3);
    zassert_false(marker.high);
    struct zarc_stack_measurement stack={0};
    zassert_equal(zarc_measure_stack(k_current_get(),&stack),ZARC_OK);
    zassert_equal(stack.used_peak+stack.unused,stack.usable);
}
ZTEST(rt010,test_loss_latches)
{
    struct zarc_campaign_capture c={0};
    for (uint64_t n=0;n<ZARC_CAMPAIGN_CAPACITY;++n) {
        zarc_campaign_release(&c,2*n);
        zarc_campaign_complete(&c,2*n+1,true);
    }
    zarc_campaign_release(&c,100);
    zarc_campaign_complete(&c,101,true);
    zassert_true(c.fault);
    zassert_equal(c.lost,1);
    zassert_equal(c.high_water,ZARC_CAMPAIGN_CAPACITY);
    struct zarc_campaign_sample row;
    for (unsigned n=0;n<ZARC_CAMPAIGN_CAPACITY;++n) {
        zassert_true(zarc_campaign_read(&c,&row));
        zassert_equal(row.sequence,n);
    }
    zassert_false(zarc_campaign_read(&c,&row));
    zassert_true(c.fault);
}
ZTEST(rt010,test_overlapping_release)
{
    struct zarc_campaign_capture c={0};
    zarc_campaign_release(&c,10);
    zarc_campaign_release(&c,20);
    zarc_campaign_complete(&c,21,true);
    zassert_true(c.fault);
    zassert_equal(c.released,2);
    zassert_equal(c.count,0);
}
ZTEST(rt010,test_clock_regression_and_fault_accounting)
{
    struct zarc_campaign_capture c={0};
    zarc_campaign_release(&c,10);
    zarc_campaign_complete(&c,9,true);
    zassert_true(c.fault);
    zassert_false(c.active);
    zassert_equal(c.lost,1);
    zassert_equal(c.completed,0);
    zarc_campaign_release(&c,11);
    zassert_equal(c.released,2);
    zassert_equal(c.lost,2);
    zassert_false(c.active);
    zassert_equal(c.count,0);
    zarc_campaign_release(&c,8);
    zassert_equal(c.released,3);
    zassert_equal(c.lost,3);
}
ZTEST(rt010,test_marker_failure_latches)
{
    static struct zarc_zephyr_periodic p;
    static struct zarc_campaign_capture c;
    static struct marker_fixture failed={.fail=true};
    struct zarc_campaign_sample row;
    struct zarc_campaign_status status;
    zassert_equal(zarc_zephyr_periodic_attach_capture(&p,&c),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_attach_marker(&p,marker_write,&failed),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_start(&p,1,k_ms_to_ticks_ceil32(100),
        k_ms_to_ticks_ceil32(40),k_ms_to_ticks_ceil32(80)),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_begin(&p,K_MSEC(300)),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_complete(&p,true),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_stop(&p),ZARC_OK);
    zassert_equal(zarc_zephyr_periodic_capture_read(&p,&row,&status),ZARC_UNAVAILABLE);
    zassert_true(status.fault);
    zassert_true(status.lost>0);
}
/* Native timer ISR and actual task execution are distinct observations.
 * This is a short fixture; the physical 24-hour campaign needs an
 * independently calibrated instrument and the approved target workload. */
static struct zarc_interference_probe irq_probe;
K_SEM_DEFINE(probe_done,0,1);
static enum zarc_result probe_start_result,probe_end_result;
static void probe_timer_expiry(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    probe_start_result=zarc_interference_probe_begin(&irq_probe);
    probe_end_result=zarc_interference_probe_end(&irq_probe);
    k_sem_give(&probe_done);
}
K_TIMER_DEFINE(probe_timer,probe_timer_expiry,NULL);
ZTEST(rt010,test_native_irq_timing_probe)
{
    struct zarc_interference_probe_report r;
    zassert_equal(zarc_interference_probe_bind(&irq_probe,k_ms_to_ticks_ceil32(100)),ZARC_OK);
    k_timer_start(&probe_timer,K_MSEC(10),K_NO_WAIT);
    zassert_equal(k_sem_take(&probe_done,K_SECONDS(1)),0);
    k_timer_stop(&probe_timer);
    zassert_equal(probe_start_result,ZARC_OK);
    zassert_equal(probe_end_result,ZARC_OK);
    zassert_equal(zarc_interference_probe_read(&irq_probe,&r),ZARC_OK);
    zassert_equal(r.samples,1);
    zassert_false(r.active);
    zassert_false(r.fault);
}
ZTEST(rt010,test_native_stack_reservation)
{
    struct zarc_stack_measurement stack;
    struct zarc_rt_memory_watermark watermark;
    zassert_equal(zarc_measure_stack(k_current_get(),&stack),ZARC_OK);
    /* Fixture-only usable reservation; real map must add guard/alignment. */
    zassert_equal(zarc_measure_stack_region(k_current_get(),1,stack.usable,1,&watermark),ZARC_OK);
    zassert_equal(watermark.reserved,stack.usable);
    zassert_true(watermark.peak<=watermark.reserved);
}
ZTEST_SUITE(rt010,NULL,NULL,NULL,NULL,NULL);
