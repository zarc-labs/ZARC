/* SPDX-License-Identifier: MIT */
#include <zephyr/ztest.h>
#include "zarc/zephyr_periodic.h"
#include "zarc/zephyr_resource_measurement.h"

static struct zarc_zephyr_periodic periodic;
static struct zarc_campaign_capture capture;

ZTEST(rt010,test_native_capture)
{
    struct zarc_campaign_sample row;
    struct zarc_campaign_status status;
    zassert_equal(zarc_zephyr_periodic_attach_capture(&periodic,&capture),ZARC_OK);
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
    struct zarc_stack_measurement stack;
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
ZTEST_SUITE(rt010,NULL,NULL,NULL,NULL,NULL);
