/* SPDX-License-Identifier: MIT */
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
ZTEST_SUITE(rt015,NULL,NULL,NULL,NULL,NULL);
