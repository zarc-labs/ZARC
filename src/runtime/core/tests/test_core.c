/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/core.h"
#include "zarc/native_log_wire.h"
#include <stdio.h>
#include <string.h>
#ifdef __ZEPHYR__
#include <zephyr/sys/printk.h>
#define CORE_PROGRESS(name) printk("ZARC-CORE CHECK %s\n", #name)
#else
#define CORE_PROGRESS(name) ((void)0)
#endif
#define CHECK(x) do { if (!(x)) { printf("ZARC-CORE FAIL line %d\n",__LINE__);return 1; } } while(0)
#include "test_periodic_supervision.h"
#include "test_response_time_conformance.h"
#include "test_event_count.h"
#include "test_diagnostic_event.h"
#include "test_power_loss_response.h"
#ifndef __ZEPHYR__
#include "test_portfolio_outcomes.h"
#include "test_rt_native_gaps.h"
#endif
struct invoke_fixture { uint32_t now, elapsed, calls; bool allow; enum zarc_result result; };
static uint32_t invoke_clock(void *p) { return ((struct invoke_fixture*)p)->now; }
static bool invoke_policy(void *p,uint32_t principal,const struct zarc_request *r)
{ return principal==11 && r->method==1 && ((struct invoke_fixture*)p)->allow; }
static enum zarc_result invoke_handler(void *p,const struct zarc_request *r)
{
    (void)r; struct invoke_fixture *f=p; f->calls++; f->now+=f->elapsed; return f->result;
}
#include "test_grouped_signals.h"
static int invoke_test(void)
{
    struct invoke_fixture f={100,10,0,true,ZARC_UNAVAILABLE};
    struct zarc_invocation v={0}; struct zarc_invocation_result out={.outcome=ZARC_FULL,.outcome_valid=true};
    struct zarc_request r={1,1,50,0,7,1,200,11};
    CHECK(zarc_invocation_open(&v,7,11,10,&f,invoke_clock,invoke_policy,invoke_handler)==ZARC_OK);
    r.principal=12; CHECK(zarc_invoke(&v,&r,&out)==ZARC_DENIED && !f.calls && out.outcome==ZARC_FULL && out.outcome_valid); r.principal=11;
    f.allow=false; CHECK(zarc_invoke(&v,&r,&out)==ZARC_DENIED && !f.calls); f.allow=true;
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_OK && out.outcome_valid && out.outcome==ZARC_UNAVAILABLE && !out.repeat && !out.deadline_missed && out.timing_valid && f.calls==1);
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_OK && out.repeat && out.outcome==ZARC_UNAVAILABLE && f.calls==1);
    r.value=51; CHECK(zarc_invoke(&v,&r,&out)==ZARC_CONFLICT && f.calls==1);
    r.id=2; f.elapsed=11; f.result=ZARC_OK;
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_OK && out.outcome==ZARC_OK && out.deadline_missed && f.calls==2);
    r.id=1; CHECK(zarc_invoke(&v,&r,&out)==ZARC_UNKNOWN && f.calls==2);
    r.id=3; f.now=201; CHECK(zarc_invoke(&v,&r,&out)==ZARC_EXPIRED && f.calls==2);
    f.now=1; CHECK(zarc_invoke(&v,&r,&out)==ZARC_UNAVAILABLE && !v.link.available);
    CHECK(zarc_invocation_open(&v,7,11,10,&f,invoke_clock,invoke_policy,invoke_handler)==ZARC_CONFLICT);
    CHECK(zarc_invocation_open(&v,8,11,10,&f,invoke_clock,invoke_policy,invoke_handler)==ZARC_OK);
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_UNAVAILABLE && out.outcome_valid && out.outcome==ZARC_OK);
    r.session=8; f.result=ZARC_UNKNOWN;
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_OK && !out.outcome_valid && f.calls==3);
    CHECK(zarc_invoke(&v,&r,&out)==ZARC_OK && out.repeat && !out.outcome_valid && f.calls==3);
    CHECK(zarc_invocation_close(&v)==ZARC_OK && !v.link.available);
    return 0;
}
#include "test_numeric.h"
#include "test_work_buffer.h"
#include "test_trigger_observation.h"
#include "test_dma_ownership.h"
#include "zarc/resource_feedback.h"
struct feedback_fixture {
    uint32_t clock,generation,value,writes,acquires,releases;
    bool stale,wrong,late,fail_release,live;
    uint32_t initialization_delay, sample_delay, sample_age;
};
static uint32_t feedback_clock(void *p) { return ((struct feedback_fixture *)p)->clock; }
static int feedback_acquire(void *p)
{
    struct feedback_fixture *f=p; ++f->acquires; f->live=true;
    f->clock+=f->initialization_delay; return 0;
}
static int feedback_release(void *p)
{
    struct feedback_fixture *f=p; ++f->releases;
    if (f->fail_release) return 1;
    f->live=false; return 0;
}
static int feedback_write(void *p,uint32_t value)
{
    struct feedback_fixture *f=p; ++f->writes;
    if (!f->live) return 1;
    f->value=f->wrong?value+1:value; return 0;
}
static int feedback_sample(void *p,struct zarc_resource_measurement *m)
{
    struct feedback_fixture *f=p;
    if (!f->live) return 1;
    if (!f->stale) ++f->generation;
    if (f->late) f->clock+=11;
    f->clock+=f->sample_delay;
    *m=(struct zarc_resource_measurement){f->generation,f->clock-f->sample_age,f->value,true};
    return 0;
}
static int verified_feedback_test(void)
{
    struct feedback_fixture f={.clock=100};
    struct zarc_verified_resource verified={0};
    struct zarc_resource_bank bank={0};
    const struct zarc_resource_provider native={.resource=0,.abi=ZARC_RESOURCE_PROVIDER_ABI,
        .provider_id=1,.provider_revision=1,.physical_id=1,.semantics_id=1,
        .minimum=0,.maximum=100,.context=&f,.acquire=feedback_acquire,
        .release=feedback_release,.write=feedback_write};
    struct zarc_resource_provider wrapper;
    struct zarc_resource_measurement m={0};
    CHECK(zarc_verified_provider_init(&verified,&native,feedback_sample,feedback_clock,0,10,&wrapper)==ZARC_OK);
    CHECK(zarc_resource_bank_configure(&bank,1,&wrapper,1)==ZARC_OK);
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK && f.live && f.acquires==1);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK && m.generation==1);
    CHECK(zarc_resource_bank_write(&bank,0,42)==ZARC_OK && f.writes==1);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK && m.value==42 && m.generation==2);
    f.wrong=true;
    CHECK(zarc_resource_bank_write(&bank,0,43)==ZARC_UNAVAILABLE && f.writes==2);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_UNAVAILABLE);
    CHECK(zarc_resource_bank_write(&bank,0,43)==ZARC_UNAVAILABLE && f.writes==2);
    f.fail_release=true;
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_UNAVAILABLE && bank.acquired==1 && f.live);
    CHECK(zarc_resource_bank_start(&bank)==ZARC_CONFLICT);
    f.fail_release=false;
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK && !f.live);
    f.stale=true;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !f.live && !bank.acquired);
    f.stale=false; f.wrong=false;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK && f.live);
    CHECK(zarc_resource_bank_write(&bank,0,44)==ZARC_OK);
    f.clock+=11;
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_UNAVAILABLE);
    CHECK(zarc_resource_bank_write(&bank,0,45)==ZARC_UNAVAILABLE && f.writes==3);
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK && !f.live);
    f.late=true;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !f.live);
    f.late=false;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK);
    --f.clock;
    CHECK(zarc_resource_bank_write(&bank,0,46)==ZARC_UNAVAILABLE && f.writes==3);
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK && !f.live);
    /* A newly numbered sample taken before initialization finished cannot
     * establish readiness. Acquisition and feedback share one deadline. */
    f.clock+=20;
    f.initialization_delay=5; f.sample_age=3;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !f.live && !bank.acquired);
    f.sample_age=0; f.sample_delay=6;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !f.live && !verified.measurement.valid);
    f.sample_delay=5;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK && f.live);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK && m.tick_ms==f.clock);
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK && !f.live);
    f.initialization_delay=11; f.sample_delay=0;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !f.live && !bank.acquired);
    return 0;
}

static int verified_initial_state_test(void)
{
    struct feedback_fixture f={.clock=100,.value=1};
    struct zarc_verified_resource verified={0};
    struct zarc_resource_bank bank={0};
    const struct zarc_resource_provider native={.resource=0,.abi=ZARC_RESOURCE_PROVIDER_ABI,
        .provider_id=1,.provider_revision=1,.physical_id=1,.semantics_id=1,
        .minimum=0,.maximum=1,.context=&f,.acquire=feedback_acquire,
        .release=feedback_release,.write=feedback_write};
    struct zarc_resource_provider wrapper={0};
    struct zarc_resource_measurement m={0};
    CHECK(zarc_verified_provider_init_expected(&verified,&native,feedback_sample,feedback_clock,0,10,2,&wrapper)==ZARC_INVALID);
    CHECK(!verified.configured && !wrapper.abi);
    CHECK(zarc_verified_provider_init_expected(&verified,&native,feedback_sample,feedback_clock,0,10,0,&wrapper)==ZARC_OK);
    CHECK(zarc_resource_bank_configure(&bank,1,&wrapper,1)==ZARC_OK);
    /* Fresh, valid, in-range feedback is insufficient if the expected
     * initialization value is not observed. Cleanup must still execute. */
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !bank.running && !bank.acquired && !f.live);
    CHECK(!verified.ready && !verified.measurement.valid && f.releases==1);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_UNAVAILABLE);
    f.value=0;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK && bank.running);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK && m.value==0);
    CHECK(zarc_resource_bank_write(&bank,0,1)==ZARC_OK);
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK && !bank.acquired);
    /* Re-acquisition cannot reuse either the previous measurement or its
     * prior ready state. A fresh mismatched initialization is rejected. */
    CHECK(zarc_resource_bank_start(&bank)==ZARC_UNAVAILABLE && !bank.running && !bank.acquired);
    f.value=0;
    CHECK(zarc_resource_bank_start(&bank)==ZARC_OK);
    CHECK(zarc_verified_read(&verified,10,&m)==ZARC_OK && m.value==0);
    CHECK(zarc_resource_bank_stop(&bank)==ZARC_OK);
    return 0;
}

/* Preserve #425: independent invocation owners and admitted-copy execution. */
struct copy_fixture {
    struct zarc_invocation *owner;
    struct zarc_request *caller;
    uint32_t calls;
    uint8_t expected;
    bool reentry_blocked;
};
static uint32_t copy_clock(void *p) { (void)p; return 100; }
static bool copy_policy(void *p,uint32_t principal,const struct zarc_request *r)
{
    struct copy_fixture *f=p;
    const bool allowed=principal==11 && r->method==1 && r->value==f->expected;
    /* The platform may update its own caller-side storage during a callback. */
    f->caller->value=99;
    return allowed;
}
static enum zarc_result copy_handler(void *p,const struct zarc_request *r)
{
    struct copy_fixture *f=p;
    ++f->calls;
    f->reentry_blocked=zarc_invocation_close(f->owner)==ZARC_CONFLICT;
    f->caller->value=99;
    return f->reentry_blocked && r->value==f->expected ? ZARC_OK : ZARC_INVALID;
}
static int invocation_copy_test(void)
{
    struct zarc_invocation a={0},b={0};
    struct zarc_request ra={1,1,50,0,7,1,200,11},rb={1,1,25,0,7,1,200,11};
    struct copy_fixture fa={&a,&ra,0,50,false},fb={&b,&rb,0,25,false};
    struct zarc_invocation_result out={0};
    CHECK(zarc_invocation_open(&a,7,11,10,&fa,copy_clock,copy_policy,copy_handler)==ZARC_OK);
    CHECK(zarc_invocation_open(&b,7,11,10,&fb,copy_clock,copy_policy,copy_handler)==ZARC_OK);
    CHECK(zarc_invoke(&a,&ra,&out)==ZARC_OK && out.outcome==ZARC_OK && fa.calls==1 && !fb.calls);
    CHECK(fa.reentry_blocked && a.link.retained.value==50 && ra.value==99);
    ra.value=50;
    CHECK(zarc_invoke(&a,&ra,&out)==ZARC_OK && out.repeat && fa.calls==1);
    CHECK(zarc_invoke(&b,&rb,&out)==ZARC_OK && out.outcome==ZARC_OK && fb.calls==1);
    CHECK(fb.reentry_blocked && b.link.retained.value==25 && rb.value==99);
    CHECK(zarc_invocation_close(&a)==ZARC_OK && b.link.available);
    rb.value=25;
    CHECK(zarc_invoke(&b,&rb,&out)==ZARC_OK && out.repeat && fb.calls==1);
    CHECK(zarc_invocation_close(&b)==ZARC_OK);
    return 0;
}
int zarc_core_test(void)
{
    {
        struct zarc_record log = {.epoch=7,.tick=42,.service=3,.code=9,.value=11,
            .sequence=UINT64_C(0x100000002),.kind=ZARC_RECORD_LOG};
        char line[256], tiny[2];
        CHECK(zarc_native_log_format(4,&log,line,sizeof line)>0);
        CHECK(strstr(line,"ZARC-LOG/1 {\"controller\":4")!=NULL);
        CHECK(strstr(line,"\"sequenceHi\":1,\"sequenceLo\":2")!=NULL);
        CHECK(zarc_native_log_format(4,&log,tiny,sizeof tiny)==0 && tiny[0]=='\0');
        CHECK(zarc_native_log_format(0,&log,line,sizeof line)==0);
        /* The documented minimum is the width of the widest frame the format can
         * emit, so it is proved at the widest record rather than at the easy one:
         * every uint32 field at its maximum digit count. */
        struct zarc_record widest = {.epoch=4294967295u,.tick=4294967295u,
            .service=4294967295u,.code=4294967295u,.value=4294967295u,
            .sequence=18446744073709551615ull,.kind=ZARC_RECORD_LOG};
        char fit[ZARC_NATIVE_LOG_MIN], short_[ZARC_NATIVE_LOG_MIN-1];
        size_t n = zarc_native_log_format(4294967295u,&widest,fit,sizeof fit);
        CHECK(n>0 && n+1<=sizeof fit && fit[n]=='\0');
        CHECK(strstr(fit,"\"sequenceHi\":4294967295,\"sequenceLo\":4294967295")!=NULL);
        /* One byte under the documented minimum the adapter says nothing rather
         * than half a frame, and it must not leave a partial line behind. */
        CHECK(zarc_native_log_format(4294967295u,&widest,short_,sizeof short_)==0
              && short_[0]=='\0');
    }
    CORE_PROGRESS(codec_and_runtime);
    struct zarc_request r={1,1,50,0,7,1,200,11},decoded={0};
    uint8_t b[ZARC_WIRE_SIZE]={0};
    const uint8_t golden[]={1,1,50,0,7,0,0,0,1,0,0,0,200,0,0,0,11,0,0,0};
    CHECK(zarc_encode(&r,b,sizeof b)==ZARC_OK && !memcmp(b,golden,sizeof b));
    CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_OK && decoded.principal==11 && decoded.value==50);
    CHECK(zarc_decode(b,sizeof b-1,&decoded)==ZARC_INVALID);
    b[0]=2;CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_INCOMPATIBLE && decoded.value==50);
    b[0]=1;b[2]=101;CHECK(zarc_decode(b,sizeof b,&decoded)==ZARC_INVALID && decoded.value==50);
    b[2]=50;
    struct zarc_link a={0},other={0};
    bool repeat=false;
    zarc_link_open(&a,7);zarc_link_open(&other,8);
    CHECK(zarc_admit(&a,&r,12,true,100,&repeat)==ZARC_DENIED);
    CHECK(zarc_admit(&a,&r,11,false,100,&repeat)==ZARC_DENIED);
    CHECK(zarc_admit(&a,&r,11,true,201,&repeat)==ZARC_EXPIRED);
    CHECK(zarc_admit(&a,&r,11,true,100,&repeat)==ZARC_OK && !repeat);
    CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_OK && repeat);
    r.value=25;CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_CONFLICT);
    CHECK(zarc_admit(&other,&r,11,true,101,&repeat)==ZARC_UNAVAILABLE);
    zarc_link_close(&a);CHECK(zarc_admit(&a,&r,11,true,101,&repeat)==ZARC_UNAVAILABLE);
    CHECK(other.available && other.session==8);
    struct zarc_observation obs={3,2,100,10,true};
    CHECK(zarc_reconcile(&obs,3,1)==ZARC_OK && obs.measured_value==10);
    CHECK(zarc_reconcile(&obs,2,1)==ZARC_UNAVAILABLE);
    CHECK(zarc_reconcile(&obs,3,0)==ZARC_UNKNOWN);
    struct zarc_runtime rt={0};
    struct zarc_service services[]={{0,1,true,true,ZARC_STOPPED},{1,2,true,true,ZARC_STOPPED},{0,4,false,true,ZARC_STOPPED}};
    services[1].resources=1;CHECK(zarc_compose(&rt,services,3)==ZARC_CONFLICT && !rt.admitted);
    services[1].resources=2;services[0].dependencies=2;CHECK(zarc_compose(&rt,services,3)==ZARC_CONFLICT);
    services[0].dependencies=0;services[1].dependencies=8;CHECK(zarc_compose(&rt,services,3)==ZARC_INVALID);
    services[1].dependencies=1;services[0].hardware_ready=false;
    CHECK(zarc_compose(&rt,services,3)==ZARC_OK);
    CHECK(zarc_start(&rt)==ZARC_UNAVAILABLE && !zarc_ready(&rt) && !zarc_owns(&rt,2,2));
    rt.services[0].hardware_ready=true;CHECK(zarc_start(&rt)==ZARC_OK && zarc_ready(&rt));
    CHECK(zarc_owns(&rt,0,0) && !zarc_owns(&rt,1,0));
    /* Highest representable resource is admitted; the next index is refused. */
    struct zarc_runtime resource_boundary={0};
    const struct zarc_service highest[]={
        {0,UINT16_C(0x8000),true,true,ZARC_STOPPED}
    };
    CHECK(zarc_compose(&resource_boundary,highest,1)==ZARC_OK);
    CHECK(zarc_start(&resource_boundary)==ZARC_OK);
    CHECK(zarc_owns(&resource_boundary,0,15));
    CHECK(!zarc_owns(&resource_boundary,0,16));
    zarc_stop(&resource_boundary);
    CHECK(zarc_quiesce(&rt,0)==ZARC_CONFLICT && zarc_quiesce(&rt,1)==ZARC_OK);
    CHECK(!zarc_ready(&rt) && zarc_resume(&rt,1)==ZARC_OK);
    zarc_fault(&rt,0);CHECK(!zarc_ready(&rt) && rt.services[1].state==ZARC_FAULT && zarc_owns(&rt,2,2));
    zarc_stop(&rt);CHECK(!zarc_owns(&rt,2,2) && rt.services[0].state==ZARC_STOPPED);
    /* Faulted providers invalidate dependent readiness even during suspension.
     * A stop/start must not reuse readiness established before that fault. */
    struct zarc_runtime recovery={0};
    const struct zarc_service chain[]={
        {2,1,true,true,ZARC_STOPPED}, /* reverse registration order */
        {4,2,true,true,ZARC_STOPPED},
        {0,4,true,true,ZARC_STOPPED},
        {0,8,false,true,ZARC_STOPPED}
    };
    CHECK(zarc_compose(&recovery,chain,4)==ZARC_OK);
    CHECK(zarc_start(&recovery)==ZARC_OK);
    CHECK(zarc_quiesce(&recovery,0)==ZARC_OK);
    CHECK(zarc_quiesce(&recovery,1)==ZARC_OK);
    zarc_fault(&recovery,2);
    CHECK(recovery.services[0].state==ZARC_FAULT && recovery.services[1].state==ZARC_FAULT);
    CHECK(!recovery.services[0].hardware_ready && !recovery.services[1].hardware_ready && !recovery.services[2].hardware_ready);
    CHECK(zarc_owns(&recovery,3,3) && recovery.services[3].hardware_ready);
    CHECK(!zarc_owns(&recovery,2,2) && !zarc_ready(&recovery));
    CHECK(zarc_resume(&recovery,0)!=ZARC_OK);
    zarc_stop(&recovery);
    CHECK(zarc_start(&recovery)==ZARC_UNAVAILABLE);
    recovery.services[2].hardware_ready=true;
    CHECK(zarc_start(&recovery)==ZARC_UNAVAILABLE);
    recovery.services[0].hardware_ready=true;
    recovery.services[1].hardware_ready=true;
    CHECK(zarc_start(&recovery)==ZARC_OK && zarc_ready(&recovery));
    zarc_stop(&recovery);
    struct zarc_queue q={0};struct zarc_event e={1,0,3,1},out={0};
    for (uint32_t i=0;i<ZARC_EVENT_CAPACITY;i++){e.sequence=i;CHECK(zarc_push(&q,&e)==ZARC_OK);}
    CHECK(zarc_push(&q,&e)==ZARC_FULL && q.dropped==1 && q.high_water==ZARC_EVENT_CAPACITY);
    for (uint32_t i=0;i<ZARC_EVENT_CAPACITY;i++) CHECK(zarc_pop(&q,&out)==ZARC_OK && out.sequence==i);
    CHECK(zarc_pop(&q,&out)==ZARC_UNAVAILABLE);
    struct zarc_timing t={0};
    CHECK(zarc_measure(&t,10,20,10)==ZARC_OK && zarc_measure(&t,20,31,10)==ZARC_OK);
    CHECK(t.samples==2 && t.misses==1 && t.max_elapsed_ms==11);
    CHECK(zarc_measure(&t,40,39,10)==ZARC_INVALID && t.samples==2);
    CORE_PROGRESS(event_count_test);
    CHECK(event_count_test()==0);
    CORE_PROGRESS(diagnostic_event_test);
    CHECK(diagnostic_event_test()==0);
    CORE_PROGRESS(power_loss_response_test);
    CHECK(power_loss_response_test()==0);
    CORE_PROGRESS(diagnostic_history_test);
    CHECK(diagnostic_history_test()==0);
    CORE_PROGRESS(diagnostic_history_codec_test);
    CHECK(diagnostic_history_codec_test()==0);
    CORE_PROGRESS(diagnostic_transition_matrix_test);
    CHECK(diagnostic_transition_matrix_test()==0);
    CORE_PROGRESS(periodic_supervision_test);
    CHECK(periodic_supervision_test()==0);
    CORE_PROGRESS(response_time_conformance_test);
    CHECK(response_time_conformance_test()==0);
    CORE_PROGRESS(independent_supervision_test);
    CHECK(independent_supervision_test()==0);
    CORE_PROGRESS(invoke_test);
    CHECK(invoke_test()==0);
    CORE_PROGRESS(grouped_signals_test);
    CHECK(grouped_signals_test()==0);
    CORE_PROGRESS(invocation_copy_test);
    CHECK(invocation_copy_test()==0);
    CORE_PROGRESS(numeric_test);
    CHECK(numeric_test()==0);
    CORE_PROGRESS(work_buffer_test);
    CHECK(work_buffer_test()==0);
    CORE_PROGRESS(trigger_observation_test);
    CHECK(trigger_observation_test()==0);
    CORE_PROGRESS(dma_ownership_test);
    CHECK(dma_ownership_test()==0);
    CORE_PROGRESS(verified_feedback_test);
    CHECK(verified_feedback_test()==0);
    CORE_PROGRESS(verified_initial_state_test);
    CHECK(verified_initial_state_test()==0);
#ifndef __ZEPHYR__
    CORE_PROGRESS(portfolio_outcomes_test);
    CHECK(portfolio_outcomes_test()==0);
    CORE_PROGRESS(rt_native_gaps_test);
    CHECK(rt_native_gaps_test()==0);
#endif
    printf("ZARC-CORE PASS\n");return 0;
}
#ifndef __ZEPHYR__
struct named_core_test { const char *name; int (*run)(void); };
static const struct named_core_test named_core_tests[]={
    {"event_count_test",event_count_test},
    {"diagnostic_event_test",diagnostic_event_test},
    {"power_loss_response_test",power_loss_response_test},
    {"diagnostic_history_test",diagnostic_history_test},
    {"diagnostic_history_codec_test",diagnostic_history_codec_test},
    {"diagnostic_transition_matrix_test",diagnostic_transition_matrix_test},
    {"periodic_supervision_test",periodic_supervision_test},
    {"response_time_conformance_test",response_time_conformance_test},
    {"independent_supervision_test",independent_supervision_test},
    {"invoke_test",invoke_test},
    {"grouped_signals_test",grouped_signals_test},
    {"invocation_copy_test",invocation_copy_test},
    {"numeric_test",numeric_test},
    {"work_buffer_test",work_buffer_test},
    {"trigger_observation_test",trigger_observation_test},
    {"dma_ownership_test",dma_ownership_test},
    {"verified_feedback_test",verified_feedback_test},
    {"verified_initial_state_test",verified_initial_state_test},
    {"portfolio_outcomes_test",portfolio_outcomes_test},
    {"rt_native_gaps_test",rt_native_gaps_test},
};
int main(int argc,char **argv)
{
    if (argc==1) return zarc_core_test();
    if (argc!=2) return 2;
    for (size_t i=0;i<sizeof named_core_tests/sizeof named_core_tests[0];++i) {
        if (!strcmp(argv[1],"--list")) puts(named_core_tests[i].name);
        else if (!strcmp(argv[1],named_core_tests[i].name)) return named_core_tests[i].run();
    }
    if (!strcmp(argv[1],"--list")) return 0;
    fprintf(stderr,"Unknown portable core test: %s\n",argv[1]);
    return 2;
}
#endif
