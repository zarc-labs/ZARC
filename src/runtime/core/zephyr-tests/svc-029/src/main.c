/* SPDX-License-Identifier: MIT */
#include <zephyr/ztest.h>
#include "zarc/zephyr_indicator_probes.h"

static struct zarc_indicator_value fixture_read(void *context)
{
    return *(struct zarc_indicator_value *)context;
}
ZTEST(svc029,test_slots_and_unavailable)
{
    static struct zarc_indicator_sampler s;
    struct zarc_indicator_value v={8,100,ZARC_METRIC_VALID};
    struct zarc_indicator_allocation a={1,2,3,4,ZARC_METRIC_POWER,10,fixture_read,&v};
    struct zarc_indicator_record r;
    zassert_equal(zarc_indicator_init(&s,&a,1,7,100),ZARC_OK);
    zassert_equal(zarc_indicator_poll(&s,100),ZARC_OK);
    zassert_equal(zarc_indicator_poll(&s,101),ZARC_OK);
    zassert_equal(s.offered,1);
    v.tick=130; v.reason=ZARC_METRIC_UNAVAILABLE;
    zassert_equal(zarc_indicator_poll(&s,130),ZARC_OK);
    zassert_equal(s.missed,2);
    zassert_equal(s.invalid,1);
    zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
    zassert_equal(r.sequence,0);
    zassert_equal(r.value,8);
    zassert_equal(r.owner,2);
    zassert_equal(r.epoch,7);
    zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
    zassert_equal(r.sequence,3);
    zassert_equal(r.reason,ZARC_METRIC_UNAVAILABLE);
    zassert_equal(r.value,0);
    zassert_equal(zarc_indicator_poll(&s,129),ZARC_UNAVAILABLE);
    zassert_true(s.fault);
    const uint64_t offered=s.offered;
    v.tick=140;
    zassert_equal(zarc_indicator_poll(&s,140),ZARC_UNAVAILABLE);
    zassert_equal(s.offered,offered);
    zassert_equal(s.pending,0);
}
ZTEST(svc029,test_bounded_retention)
{
    static struct zarc_indicator_sampler s;
    struct zarc_indicator_value v={1,0,ZARC_METRIC_VALID};
    struct zarc_indicator_allocation a={1,2,3,4,ZARC_METRIC_IO,1,fixture_read,&v};
    struct zarc_indicator_record r;
    zassert_equal(zarc_indicator_init(&s,&a,1,1,0),ZARC_OK);
    for (uint64_t n=0;n<ZARC_INDICATOR_RECORDS+3u;++n) {
        v.tick=n;
        zassert_equal(zarc_indicator_poll(&s,n),ZARC_OK);
    }
    zassert_equal(s.peak,ZARC_INDICATOR_RECORDS);
    zassert_equal(s.dropped,3);
    zassert_equal(s.offered,s.retained+s.dropped);
    for (unsigned n=0;n<ZARC_INDICATOR_RECORDS;++n) {
        zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
        zassert_equal(r.sequence,n);
    }
    zassert_equal(s.retained,s.consumed+s.pending);
}
ZTEST(svc029,test_multiple_intervals)
{
    static struct zarc_indicator_sampler s;
    struct zarc_indicator_value v[2]={{8,100,ZARC_METRIC_VALID},{9,100,ZARC_METRIC_VALID}};
    const struct zarc_indicator_allocation a[]={
        {1,2,3,4,ZARC_METRIC_POWER,10,fixture_read,&v[0]},
        {2,2,3,5,ZARC_METRIC_IO,20,fixture_read,&v[1]}
    };
    struct zarc_indicator_record r;
    zassert_equal(zarc_indicator_init(&s,a,2,1,100),ZARC_OK);
    zassert_equal(zarc_indicator_poll(&s,100),ZARC_OK);
    v[0].tick=110;
    zassert_equal(zarc_indicator_poll(&s,110),ZARC_OK);
    v[0].tick=v[1].tick=120;
    zassert_equal(zarc_indicator_poll(&s,120),ZARC_OK);
    zassert_equal(s.offered,5);
    const uint32_t ids[]={1,2,1,1,2};
    const uint64_t seq[]={0,0,1,2,1};
    for (unsigned i=0;i<5;++i) {
        zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
        zassert_equal(r.id,ids[i]);
        zassert_equal(r.sequence,seq[i]);
    }
    zassert_equal(s.pending,0);
    zassert_equal(s.retained,s.consumed);
}
ZTEST(svc029,test_native_stack)
{
    static struct zarc_indicator_sampler s;
    struct zarc_indicator_record r;
    struct zarc_indicator_allocation a={1,2,3,4,ZARC_METRIC_MEMORY,
        (uint64_t)k_ms_to_ticks_ceil32(1000),zarc_probe_stack,k_current_get()};
    zassert_equal(zarc_indicator_init(&s,&a,1,1,(uint64_t)k_uptime_ticks()),ZARC_OK);
    zassert_equal(zarc_zephyr_indicator_poll(&s),ZARC_OK);
    zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
    zassert_equal(r.reason,ZARC_METRIC_VALID);
    zassert_equal(r.domain,ZARC_METRIC_MEMORY);
}
ZTEST_SUITE(svc029,NULL,NULL,NULL,NULL,NULL);
