/* SPDX-License-Identifier: Apache-2.0 */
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
/* Three metrics with 10, 20 and 30 tick intervals share one owner: each is
 * sampled only on its own slot, so differing intervals do not alias. */
ZTEST(svc029,test_multi_metric_intervals)
{
    static struct zarc_indicator_sampler s;
    static struct zarc_indicator_value v[3];
    struct zarc_indicator_allocation a[3]={
        {1,2,3,4,ZARC_METRIC_CPU,10,fixture_read,&v[0]},
        {2,2,3,4,ZARC_METRIC_MEMORY,20,fixture_read,&v[1]},
        {3,2,3,4,ZARC_METRIC_TASK,30,fixture_read,&v[2]}
    };
    struct zarc_indicator_record r;
    unsigned per_metric[3]={0,0,0};
    zassert_equal(zarc_indicator_init(&s,a,3,1,0),ZARC_OK);
    for (uint64_t now=0;now<=60;now+=5) {
        for (unsigned i=0;i<3;++i) {
            v[i].tick=now; v[i].value=now+i; v[i].reason=ZARC_METRIC_VALID;
        }
        zassert_equal(zarc_indicator_poll(&s,now),ZARC_OK);
    }
    zassert_equal(s.offered,14);
    zassert_equal(s.missed,0);
    zassert_equal(s.dropped,0);
    for (unsigned n=0;n<14;++n) {
        zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
        zassert_true(r.id>=1 && r.id<=3);
        zassert_equal(r.sequence,per_metric[r.id-1]);
        zassert_equal(r.reason,ZARC_METRIC_VALID);
        zassert_equal(r.value,r.tick+(uint64_t)(r.id-1));
        ++per_metric[r.id-1];
    }
    zassert_equal(per_metric[0],7);
    zassert_equal(per_metric[1],4);
    zassert_equal(per_metric[2],3);
    zassert_equal(zarc_indicator_take(&s,&r),ZARC_UNAVAILABLE);
}
/* 33 samples compete for 32 shared records: the surplus is counted as
 * dropped rather than overwriting an unconsumed record. */
ZTEST(svc029,test_shared_retention_contention)
{
    static struct zarc_indicator_sampler s;
    static struct zarc_indicator_value v[3];
    struct zarc_indicator_allocation a[3]={
        {1,2,3,4,ZARC_METRIC_CPU,1,fixture_read,&v[0]},
        {2,2,3,4,ZARC_METRIC_MEMORY,1,fixture_read,&v[1]},
        {3,2,3,4,ZARC_METRIC_IO,1,fixture_read,&v[2]}
    };
    struct zarc_indicator_record r;
    zassert_equal(zarc_indicator_init(&s,a,3,2,0),ZARC_OK);
    for (uint64_t now=0;now<=10;++now) {
        for (unsigned i=0;i<3;++i) {
            v[i].tick=now; v[i].value=now; v[i].reason=ZARC_METRIC_VALID;
        }
        zassert_equal(zarc_indicator_poll(&s,now),ZARC_OK);
    }
    zassert_equal(s.offered,3u*11u);
    zassert_equal(s.retained,ZARC_INDICATOR_RECORDS);
    zassert_equal(s.pending,ZARC_INDICATOR_RECORDS);
    zassert_equal(s.peak,ZARC_INDICATOR_RECORDS);
    zassert_equal(s.dropped,1);
    zassert_equal(s.offered,s.retained+s.dropped);
    for (unsigned n=0;n<ZARC_INDICATOR_RECORDS;++n)
        zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
    zassert_equal(s.consumed,ZARC_INDICATOR_RECORDS);
    zassert_equal(s.retained,s.consumed+s.pending);
    for (unsigned i=0;i<3;++i) { v[i].tick=11; v[i].value=11; }
    zassert_equal(zarc_indicator_poll(&s,11),ZARC_OK);
    zassert_equal(zarc_indicator_take(&s,&r),ZARC_OK);
    zassert_equal(r.tick,11);
}
ZTEST_SUITE(svc029,NULL,NULL,NULL,NULL,NULL);
