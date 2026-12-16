/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TEST_RT_NATIVE_GAPS_H
#define ZARC_TEST_RT_NATIVE_GAPS_H
#include "zarc/rt_allocation.h"
#include "zarc/rt_measurement.h"
#include "zarc/rt_campaign.h"
#include "zarc/rt_memory_map.h"
#include "zarc/native_profile.h"
#include "zarc/accelerator_admission.h"
#include "zarc/accelerator_contract.h"

static int rt_allocation_test(void)
{
    struct zarc_rt_context a[]={
        {.id=1,.owner=1,.trigger=1,.core=0,.priority=2,.kind=ZARC_RT_THREAD,
         .period_ticks=20,.deadline_ticks=10,.cpu_ticks=5,.blocking_ticks=2,
         .stack_bytes=512,.reaction=1,.critical=true,.independent_supervision=true},
        {.id=2,.owner=1,.trigger=2,.core=0,.priority=0,.kind=ZARC_RT_ISR,
         .deadline_ticks=3,.cpu_ticks=2,.blocking_not_applicable=true,
         .stack_not_applicable=true}
    };
    struct zarc_rt_observed o[]={{1,0,2,ZARC_RT_THREAD,512},{2,0,0,ZARC_RT_ISR,0}};
    CHECK(zarc_rt_reconcile(a,2,o,2)==ZARC_OK);
    CHECK(zarc_rt_reconcile(a,2,o,1)==ZARC_UNAVAILABLE);
    o[1].id=3;
    CHECK(zarc_rt_reconcile(a,2,o,2)==ZARC_UNAVAILABLE);
    o[1].id=2; a[1].blocking_ticks=1;
    CHECK(zarc_rt_reconcile(a,2,o,2)==ZARC_INVALID);
    struct zarc_interference_campaign c={0};
    struct zarc_interference_budget b[ZARC_IF_COUNT]={{0}};
    b[ZARC_IF_IRQ]=(struct zarc_interference_budget){10,1};
    b[ZARC_IF_DMA]=(struct zarc_interference_budget){20,2};
    const uint32_t mask=(1u<<ZARC_IF_IRQ)|(1u<<ZARC_IF_DMA);
    CHECK(zarc_interference_init(&c,1,1,mask,b,false)==ZARC_DENIED);
    CHECK(zarc_interference_init(&c,1,1,mask,b,true)==ZARC_OK);
    CHECK(zarc_interference_observe(&c,1,1,ZARC_IF_IRQ,9,1,3,true)==ZARC_OK);
    CHECK(zarc_interference_result(&c)==ZARC_UNAVAILABLE);
    CHECK(zarc_interference_observe(&c,1,1,ZARC_IF_DMA,20,1,4,true)==ZARC_EXPIRED);
    CHECK(zarc_interference_result(&c)==ZARC_EXPIRED);
    struct zarc_rt_quota q={0};
    const uint64_t limits[ZARC_RT_RESOURCE_COUNT]={10,20,30,40,5,6};
    CHECK(zarc_rt_quota_init(&q,1,1,limits,true)==ZARC_OK);
    for (unsigned i=0;i<ZARC_RT_RESOURCE_COUNT;++i) {
        CHECK(zarc_rt_reserve(&q,1,1,(enum zarc_rt_resource)i,limits[i])==ZARC_OK);
        CHECK(zarc_rt_reserve(&q,1,1,(enum zarc_rt_resource)i,1)==ZARC_FULL);
        CHECK(q.peak[i]==limits[i] && q.refused[i]==1);
    }
    CHECK(zarc_rt_release(&q,1,1,ZARC_RT_CPU,1)==ZARC_DENIED);
    CHECK(zarc_rt_release(&q,2,1,ZARC_RT_QUEUE,1)==ZARC_DENIED);
    CHECK(zarc_rt_release(&q,1,1,ZARC_RT_QUEUE,5)==ZARC_OK);
    CHECK(zarc_rt_reserve(&q,1,1,ZARC_RT_QUEUE,5)==ZARC_OK);
    return 0;
}
static int rt_measurement_test(void)
{
    struct zarc_rt_timing t={0};
    CHECK(zarc_rt_timing_init(&t,1,2,10,1)==ZARC_OK);
    CHECK(zarc_rt_timing_observe(&t,1,0,9,true)==ZARC_OK);
    CHECK(zarc_rt_timing_result(&t,9,false)==ZARC_UNKNOWN);
    CHECK(zarc_rt_timing_result(&t,9,true)==ZARC_OK);
    CHECK(zarc_rt_timing_observe(&t,3,10,19,true)==ZARC_UNKNOWN);
    CHECK(t.missing==1 && t.samples==2);
    CHECK(zarc_rt_timing_observe(&t,4,20,30,true)==ZARC_EXPIRED && t.misses==1);
    CHECK(zarc_rt_timing_result(&t,30,true)==ZARC_UNAVAILABLE);
    struct zarc_uart_timing u={0};
    CHECK(zarc_uart_timing_init(&u,1,2,100,2,10,ZARC_UART_WIRE_END)==ZARC_OK);
    CHECK(zarc_uart_timing_record(&u,1,0,98,ZARC_UART_INTERNAL_COMMIT,ZARC_UART_ADMITTED,8)==ZARC_INVALID);
    CHECK(zarc_uart_timing_record(&u,1,0,98,ZARC_UART_WIRE_END,ZARC_UART_ADMITTED,8)==ZARC_OK);
    CHECK(zarc_uart_timing_record(&u,2,100,199,ZARC_UART_WIRE_END,ZARC_UART_REFUSED,9)==ZARC_EXPIRED);
    CHECK(zarc_uart_timing_record(&u,3,200,220,ZARC_UART_WIRE_END,ZARC_UART_LOST,9)==ZARC_EXPIRED);
    CHECK(u.outcomes[ZARC_UART_ADMITTED]==1 && u.outcomes[ZARC_UART_REFUSED]==1 &&
        u.outcomes[ZARC_UART_LOST]==1 && u.max_ring==9 && u.timing.misses==2);
    CHECK(zarc_rt_headroom(100,80)==ZARC_OK);
    CHECK(zarc_rt_headroom(100,81)==ZARC_UNAVAILABLE);
    CHECK(zarc_rt_headroom(6,5)==ZARC_UNAVAILABLE);
    CHECK(zarc_rt_nominal_queue(5,4)==ZARC_UNAVAILABLE);
    CHECK(zarc_rt_nominal_queue(6,4)==ZARC_OK);
    struct zarc_profile_sample off={1,2,3,100,10,10,100,100,0,false,true};
    struct zarc_profile_sample on={1,2,4,100,12,9,120,110,30,true,true};
    struct zarc_profile_overhead out={0};
    CHECK(zarc_profile_compare(&off,&on,false,&out)==ZARC_UNAVAILABLE);
    CHECK(zarc_profile_compare(&off,&on,true,&out)==ZARC_OK);
    CHECK(out.elapsed==2 && out.cpu==1 && out.ram==20 && out.flash==10 &&
        out.collection_bytes==30 && out.decreases==2);
    return 0;
}
static int rt_accelerator_test(void)
{
    struct zarc_accel a={0};
    struct zarc_accel_job j={0};
    uint64_t first=0,second=0,id=0;
    CHECK(zarc_accel_bind(&a,2,1,64,10,false)==ZARC_DENIED);
    CHECK(zarc_accel_bind(&a,2,1,64,10,true)==ZARC_OK);
    CHECK(zarc_accel_submit(&a,1,64,0,10,&first)==ZARC_OK);
    CHECK(zarc_accel_submit(&a,1,1,0,10,&id)==ZARC_CONFLICT);
    CHECK(zarc_accel_submit(&a,2,64,0,10,&second)==ZARC_OK);
    CHECK(zarc_accel_submit(&a,3,1,0,10,&id)==ZARC_FULL);
    CHECK(zarc_accel_take(&a,1,&j)==ZARC_OK && j.id==first);
    CHECK(zarc_accel_take(&a,1,&j)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_poll(&a,10)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_collect(&a,first,&j)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_reset(&a,11,false,true)==ZARC_DENIED);
    CHECK(zarc_accel_reset(&a,11,true,true)==ZARC_OK);
    CHECK(zarc_accel_collect(&a,first,&j)==ZARC_OK && j.state==ZARC_ACCEL_FAILED);
    CHECK(zarc_accel_collect(&a,second,&j)==ZARC_OK && j.state==ZARC_ACCEL_FAILED);
    CHECK(zarc_accel_submit(&a,1,1,12,10,&id)==ZARC_OK && id>second);
    CHECK(zarc_accel_take(&a,12,&j)==ZARC_OK);
    CHECK(zarc_accel_complete(&a,id,13,true,true)==ZARC_OK);
    CHECK(zarc_accel_collect(&a,id,&j)==ZARC_OK && j.state==ZARC_ACCEL_COMPLETED);
    return 0;
}
static int rt_accelerator_contract_test(void)
{
    struct zarc_accel_v1 a={0};
    struct zarc_accel_contract c={.version=1,.provider=7,.count=2,
        .operations={{1,1u<<ZARC_ACCEL_INT8,16,64,10},{2,1u<<ZARC_ACCEL_FP32,32,128,20}}};
    struct zarc_accel_contract bad=c;
    bad.version=2;CHECK(zarc_accel_v1_bind(&a,&bad,2,1,true)==ZARC_INCOMPATIBLE);
    bad=c;bad.operations[0].alignment=3;CHECK(zarc_accel_v1_bind(&a,&bad,2,1,true)==ZARC_INVALID);
    bad=c;bad.operations[1].operation=1;CHECK(zarc_accel_v1_bind(&a,&bad,2,1,true)==ZARC_CONFLICT);
    CHECK(zarc_accel_v1_bind(&a,&c,2,1,false)==ZARC_DENIED);
    CHECK(zarc_accel_v1_bind(&a,&c,2,1,true)==ZARC_OK);
    c.operations[0].max_bytes=1;
    struct zarc_accel_request_v1 r={.version=1,.operation=1,.buffer_id=1,.bytes=64,
        .precision=ZARC_ACCEL_INT8,.offset=16,.duration=10}, invalid=r;
    uint64_t id=999,second=0;
    invalid.operation=9;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_UNAVAILABLE && id==999);
    invalid=r;invalid.version=2;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_INCOMPATIBLE);
    invalid=r;invalid.precision=ZARC_ACCEL_FP32;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_UNAVAILABLE);
    invalid=r;invalid.offset=1;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_INVALID);
    invalid=r;invalid.bytes=65;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_INVALID);
    invalid=r;invalid.duration=11;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_INVALID);
    invalid=r;invalid.offset=UINT64_MAX-15;CHECK(zarc_accel_v1_submit(&a,&invalid,0,&id)==ZARC_INVALID);
    CHECK(a.queue.accepted==0 && id==999);
    CHECK(zarc_accel_v1_submit(&a,&r,0,&id)==ZARC_OK);
    r.offset=32;CHECK(zarc_accel_v1_submit(&a,&r,0,&second)==ZARC_CONFLICT);
    r.buffer_id=2;r.operation=2;r.precision=ZARC_ACCEL_FP32;r.bytes=128;r.duration=20;
    CHECK(zarc_accel_v1_submit(&a,&r,0,&second)==ZARC_OK);
    struct zarc_accel_work_v1 out={0};
    CHECK(zarc_accel_v1_take(&a,1,&out)==ZARC_OK && out.job.id==id && out.provider==7 && out.request.offset==16);
    CHECK(zarc_accel_v1_take(&a,1,&out)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_v1_complete(&a,id,2,true,true)==ZARC_OK);
    CHECK(zarc_accel_v1_collect(&a,id,&out)==ZARC_OK && out.request.operation==1 && out.job.state==ZARC_ACCEL_COMPLETED);
    CHECK(zarc_accel_v1_take(&a,2,&out)==ZARC_OK && out.job.id==second && out.request.precision==ZARC_ACCEL_FP32);
    CHECK(zarc_accel_v1_poll(&a,20)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_v1_collect(&a,second,&out)==ZARC_UNAVAILABLE);
    CHECK(zarc_accel_v1_reset(&a,21,true,true)==ZARC_OK);
    CHECK(zarc_accel_v1_collect(&a,second,&out)==ZARC_OK && out.job.state==ZARC_ACCEL_FAILED && out.request.operation==2);
    return 0;
}
static int rt_full_measurement_test(void)
{
    struct zarc_rt_periodic_campaign c={0};
    CHECK(zarc_rt_periodic_campaign_init(&c,1,1,100,130,10,1,10,1,1)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_record(&c,1,100,109,true)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_record(&c,2,110,119,true)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_record(&c,3,121,129,true)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_close(&c,130,3,3,30,false,true)==ZARC_UNAVAILABLE);
    CHECK(zarc_rt_periodic_campaign_close(&c,130,3,3,30,true,true)==ZARC_OK);
    struct zarc_rt_periodic_campaign sparse={0};
    CHECK(zarc_rt_periodic_campaign_init(&sparse,1,1,0,100,10,1,10,0,1)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_record(&sparse,1,0,1,true)==ZARC_OK);
    CHECK(zarc_rt_periodic_campaign_record(&sparse,2,90,91,true)==ZARC_EXPIRED);
    CHECK(zarc_rt_periodic_campaign_close(&sparse,100,2,2,100,true,true)==ZARC_UNAVAILABLE);
    struct zarc_uart_campaign u={0};
    CHECK(zarc_uart_campaign_init(&u,1,1,1,1,20,100,1,8,ZARC_UART_WIRE_END,2)==ZARC_OK);
    CHECK(zarc_uart_campaign_record(&u,1,0,10,ZARC_UART_WIRE_END,ZARC_UART_ADMITTED,true,3)==ZARC_OK);
    CHECK(zarc_uart_campaign_record(&u,2,20,40,ZARC_UART_WIRE_END,ZARC_UART_DUPLICATE,true,4)==ZARC_OK);
    uint64_t pct=0;
    CHECK(zarc_uart_campaign_percentile(&u,95,&pct)==ZARC_OK && pct==21);
    CHECK(zarc_uart_campaign_close(&u,3,true)==ZARC_UNAVAILABLE);
    struct zarc_uart_campaign lost={0};
    CHECK(zarc_uart_campaign_init(&lost,1,1,1,1,20,100,1,8,ZARC_UART_INTERNAL_COMMIT,2)==ZARC_OK);
    CHECK(zarc_uart_campaign_record(&lost,1,0,10,ZARC_UART_INTERNAL_COMMIT,ZARC_UART_REORDERED,false,1)==ZARC_EXPIRED);
    CHECK(zarc_uart_campaign_close(&lost,1,true)==ZARC_UNAVAILABLE);
    struct zarc_interference_campaign i={0};
    struct zarc_interference_budget b[ZARC_IF_COUNT]={{0}};
    b[ZARC_IF_IRQ]=(struct zarc_interference_budget){2,1};
    b[ZARC_IF_DMA]=(struct zarc_interference_budget){1,2};
    CHECK(zarc_interference_init(&i,1,1,3,b,true)==ZARC_OK);
    const struct zarc_rt_hp_work hp={5,1,0};
    struct zarc_rt_response response={0};
    CHECK(zarc_rt_response_bound(2,1,10,&i,&hp,1,&response)==ZARC_OK);
    CHECK(response.bound==8 && response.interference==3);
    CHECK(zarc_rt_response_bound(2,1,7,&i,&hp,1,&response)==ZARC_EXPIRED);
    static struct zarc_rt_memory_plan plan;
    plan=(struct zarc_rt_memory_plan){.configuration=1,.image=1,.map_evidence=1,
        .inventory_evidence=2,.budget={100,100},.count=3,
        .regions={{1,ZARC_RT_FLASH,ZARC_RT_SECTION,0,80},
                  {2,ZARC_RT_RAM,ZARC_RT_SECTION,0,40},
                  {3,ZARC_RT_RAM,ZARC_RT_STACK_REGION,40,40}}};
    const struct zarc_rt_memory_watermark w={3,40,32,1};
    struct zarc_rt_memory_report mr;
    CHECK(zarc_rt_memory_reconcile(&plan,NULL,0,true,&mr)==ZARC_UNAVAILABLE);
    CHECK(zarc_rt_memory_reconcile(&plan,&w,1,true,&mr)==ZARC_OK);
    CHECK(mr.used[ZARC_RT_RAM]==80 && mr.free_bytes[ZARC_RT_FLASH]==20);
    plan.regions[2].address=39;
    CHECK(zarc_rt_memory_reconcile(&plan,&w,1,true,&mr)==ZARC_CONFLICT);
    struct zarc_native_profile p={0};
    CHECK(zarc_profile_begin(&p,1,1)==ZARC_OK);
    CHECK(zarc_profile_end(&p,3)==ZARC_OK);
    const struct zarc_profile_event *row=zarc_profile_peek(&p);
    CHECK(row && row->ordinal==1 && row->end-row->begin==2);
    CHECK(zarc_profile_commit(&p,2,28)==ZARC_INVALID);
    CHECK(zarc_profile_commit(&p,1,28)==ZARC_OK);
    CHECK(p.collected==1 && p.bytes==28 && !p.count);
    return 0;
}
static int rt_native_gaps_test(void)
{
    CHECK(rt_full_measurement_test()==0);
    CHECK(rt_allocation_test()==0);
    CHECK(rt_measurement_test()==0);
    CHECK(rt_accelerator_test()==0);
    CHECK(rt_accelerator_contract_test()==0);
    return 0;
}
#endif
