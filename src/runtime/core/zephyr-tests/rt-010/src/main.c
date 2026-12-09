/* SPDX-License-Identifier: MIT */
#include <zephyr/ztest.h>
#include "zarc/zephyr_periodic.h"
#include "zarc/zephyr_resource_measurement.h"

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
/* A regressed completion clock accounts exactly one loss for the rejected
 * operation, and every later release is counted in both released and lost
 * without ever becoming the active sample. */
ZTEST(rt010,test_clock_regression_and_post_fault_accounting)
{
    struct zarc_campaign_capture c={0};
    zarc_campaign_release(&c,50);
    zarc_campaign_complete(&c,60,true);
    zassert_false(c.fault);
    zassert_equal(c.lost,0);
    zarc_campaign_complete(&c,55,true);
    zassert_true(c.fault);
    zassert_equal(c.lost,1);
    zassert_equal(c.completed,1);
    const uint64_t released=c.released;
    zarc_campaign_release(&c,70);
    zassert_equal(c.released,released+1);
    zassert_equal(c.lost,2);
    zassert_false(c.active);
    zarc_campaign_release(&c,80);
    zassert_equal(c.released,released+2);
    zassert_equal(c.lost,3);
    zassert_false(c.active);
    zarc_campaign_complete(&c,90,true);
    zassert_equal(c.lost,4);
    zassert_equal(c.count,0);
    const struct zarc_campaign_status status=zarc_campaign_status_get(&c);
    zassert_equal(status.lost,4);
    zassert_false(status.active);
    zassert_true(status.fault);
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
ZTEST_SUITE(rt010,NULL,NULL,NULL,NULL,NULL);
