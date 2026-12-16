/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_app.h"
#include "zarc/native_diagnostic_gate.h"
#include "zarc/native_request.h"
#include "zarc/native_queue.h"
#include "zarc/record_buffer.h"
#include "zarc/resource_provider.h"
#include "test_check.h"
#include <string.h>
#include <stdio.h>
struct fixture { struct zarc_native_app rt; uint32_t clock,value; unsigned log[24],used; bool slow; };
struct app { struct fixture *f; unsigned id; bool bad; };
static int start(void *p) { struct app *a=p; ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]); a->f->log[a->f->used++]=a->id; return a->bad; }
static int stop(void *p) { struct app *a=p; ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]); a->f->log[a->f->used++]=10+a->id; return 0; }
static int change(void *p) { (void)p; return 0; }
static uint32_t clock_ms(void *p) { return ((struct fixture*)p)->clock; }
static int resource(void *p,uint8_t id,uint32_t value) {
    if (id!=1) return 1;
    ((struct fixture*)p)->value=value; return 0;
}
static int event(void *p,const struct zarc_native_observation *o) {
    struct app *a=p;
    if (a->f->slow) a->f->clock+=11;
    ZARC_TEST_CHECK(zarc_native_access(&a->f->rt,1,0,9)==ZARC_DENIED);
    return zarc_native_access(&a->f->rt,a->id,1,(uint32_t)o->value)!=ZARC_OK;
}
static struct zarc_native_descriptor descriptor(struct app *a,const char *name,uint16_t mask,bool required) {
    struct zarc_native_descriptor d={.id=a->id,.abi=1,.deadline_ms=10,.resources=mask,.mandatory=required,
        .context=a,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    strcpy(d.producer,name); return d;
}
/* Explicit test policy only; these deadlines are not an admitted profile. */
struct checked_fixture {
    struct zarc_native_app rt;
    struct zarc_native_transition_report report;
    uint32_t clock, writes[4];
    unsigned inter_clock_reads;
    unsigned log[64], used;
    bool broker_probe;
};
struct checked_service {
    struct checked_fixture *f;
    unsigned id;
    uint32_t start_delay, stop_delay, event_delay, pause_delay, resume_delay;
    bool start_fail, stop_fail, event_fail, pause_fail, resume_fail, clock_regress;
    struct zarc_native_transition_limits *change_start_limit;
};
static uint32_t checked_clock(void *p) { return ((struct checked_fixture*)p)->clock; }
static int checked_resource(void *p,uint8_t id,uint32_t value) {
    struct checked_fixture *f=p;
    if (id>=4) return 1;
    if (!f->broker_probe) {
        f->broker_probe=true;
        ZARC_TEST_CHECK(zarc_native_access(&f->rt,(uint32_t)id+1,id,value)==ZARC_DENIED);
        ZARC_TEST_CHECK(zarc_native_stop(&f->rt)==ZARC_CONFLICT);
        f->broker_probe=false;
    }
    f->writes[id]=value; return 0;
}
static int checked_start(void *p) {
    struct checked_service *s=p; ZARC_TEST_CHECK(s->f->used<sizeof s->f->log/sizeof s->f->log[0]); s->f->log[s->f->used++]=s->id;
    if (s->change_start_limit) s->change_start_limit->start_ms=1;
    if (s->clock_regress) --s->f->clock; else s->f->clock+=s->start_delay;
    return s->start_fail;
}
static int checked_stop(void *p) {
    struct checked_service *s=p; ZARC_TEST_CHECK(s->f->used<sizeof s->f->log/sizeof s->f->log[0]); s->f->log[s->f->used++]=10+s->id;
    s->f->clock+=s->stop_delay; return s->stop_fail;
}
static int checked_pause(void *p) {
    struct checked_service *s=p; enum zarc_state state=ZARC_STOPPED;
    ZARC_TEST_CHECK(zarc_native_discover(&s->f->rt,s->id,1,&state)==ZARC_OK && state==ZARC_READY);
    s->f->clock+=s->pause_delay; return s->pause_fail;
}
static int checked_resume(void *p) {
    struct checked_service *s=p; enum zarc_state state=ZARC_STOPPED;
    ZARC_TEST_CHECK(zarc_native_discover(&s->f->rt,s->id,1,&state)==ZARC_OK && state==ZARC_QUIESCENT);
    s->f->clock+=s->resume_delay; return s->resume_fail;
}
static int checked_event(void *p,const struct zarc_native_observation *o) {
    struct checked_service *s=p;
    if (s->clock_regress) --s->f->clock; else s->f->clock+=s->event_delay;
    if (s->event_fail) return 1;
    return zarc_native_access(&s->f->rt,s->id,(uint8_t)(s->id-1),(uint32_t)o->value)!=ZARC_OK;
}
static void checked_init_routes(struct checked_fixture *f,struct checked_service *s,bool independent_route) {
    static const char *names[]={"source","sink","dependent","independent"};
    memset(f,0,sizeof *f); f->clock=100;
    memset(s,0,4*sizeof *s);
    ZARC_TEST_CHECK(zarc_native_init(&f->rt,4,15,f,checked_clock,checked_resource)==ZARC_OK);
    for (unsigned j=4;j>0;--j) {
        unsigned i=j-1; s[i].f=f; s[i].id=j;
        struct zarc_native_descriptor d={.id=j,.abi=1,.deadline_ms=10,.resources=(uint16_t)(1u<<i),.mandatory=true,
            .context=&s[i],.start=checked_start,.stop=checked_stop,.pause=checked_pause,.resume=checked_resume,.event=checked_event};
        strcpy(d.producer,names[i]);
        if (j==2 || j==3) { d.dependency_count=1; d.dependencies[0]=j-1; }
        ZARC_TEST_CHECK(zarc_native_register(&f->rt,&d)==ZARC_OK);
    }
    ZARC_TEST_CHECK(zarc_native_route_add(&f->rt,1,2,0)==ZARC_OK);
    if (independent_route) ZARC_TEST_CHECK(zarc_native_route_add(&f->rt,4,4,3)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&f->rt)==ZARC_OK);
}
static void checked_init(struct checked_fixture *f,struct checked_service *s) {
    checked_init_routes(f,s,false);
}
static enum zarc_state checked_state(struct checked_fixture *f,uint32_t id) {
    enum zarc_state state=ZARC_STOPPED;
    ZARC_TEST_CHECK(zarc_native_discover(&f->rt,id,1,&state)==ZARC_OK); return state;
}
static enum zarc_result checked_send(struct checked_fixture *f,uint32_t generation,
                                     const struct zarc_native_lifecycle_policy *p) {
    struct zarc_native_observation o={.version=1,.epoch=f->rt.epoch,.generation=generation,.tick=f->clock,.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="source"};
    uint8_t bytes[72]; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,bytes,sizeof bytes,&n)==ZARC_OK);
    return zarc_native_dispatch_checked(&f->rt,1,2,0,bytes,n,p,&f->report);
}
static void test_startup_window(void) {
    struct checked_fixture f; struct checked_service s[4];
    checked_init(&f,s);
    ZARC_TEST_CHECK(zarc_native_start_timed(&f.rt,0)==ZARC_INVALID && f.used==0);
    s[0].start_delay=4; s[1].start_delay=6;
    ZARC_TEST_CHECK(zarc_native_start_timed(&f.rt,10)==ZARC_OK && f.clock==110 && f.rt.running);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    checked_init(&f,s); s[0].start_delay=4; s[1].start_delay=7;
    ZARC_TEST_CHECK(zarc_native_start_timed(&f.rt,10)==ZARC_UNAVAILABLE && f.rt.faulted && !f.rt.running && !f.rt.started);
    ZARC_TEST_CHECK(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==12 && f.log[3]==11);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    checked_init(&f,s); f.clock=UINT32_MAX-1; s[0].start_delay=2;
    ZARC_TEST_CHECK(zarc_native_start_timed(&f.rt,10)==ZARC_UNAVAILABLE && f.rt.faulted && !f.rt.started);
    ZARC_TEST_CHECK(f.used==2 && f.log[0]==1 && f.log[1]==11);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
}
static void test_checked_startup_window(void) {
    struct checked_fixture f; struct checked_service s[4];
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    ZARC_TEST_CHECK(!zarc_native_ready(&f.rt) && !zarc_native_ready(NULL));
    ZARC_TEST_CHECK(zarc_native_start_checked_timed(&f.rt,&policy,&f.report,0)==ZARC_INVALID && f.used==0);
    s[0].start_delay=4; s[1].start_delay=6;
    ZARC_TEST_CHECK(zarc_native_start_checked_timed(&f.rt,&policy,&f.report,10)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_ready(&f.rt) && f.report.count==4 && f.clock==110);
    ZARC_TEST_CHECK(f.report.epoch==f.rt.epoch && f.report.policy_count==4 && f.report.limits[0].start_ms==10);
    ZARC_TEST_CHECK(f.report.startup_window_ms==10 && f.report.startup_window_sampled && f.report.startup_window_result==ZARC_OK && f.report.startup_elapsed_ms==10);
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,3,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(!zarc_native_ready(&f.rt));
    ZARC_TEST_CHECK(zarc_native_resume_checked(&f.rt,3,&policy,&f.report)==ZARC_OK && zarc_native_ready(&f.rt));
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && !zarc_native_ready(&f.rt));
    checked_init(&f,s); s[0].start_delay=4; s[1].start_delay=7;
    ZARC_TEST_CHECK(zarc_native_start_checked_timed(&f.rt,&policy,&f.report,10)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(!zarc_native_ready(&f.rt) && f.rt.faulted && !f.rt.started);
    ZARC_TEST_CHECK(f.report.count==4 && f.report.records[0].result==ZARC_OK && f.report.records[1].result==ZARC_OK);
    ZARC_TEST_CHECK(f.report.startup_window_ms==10 && f.report.startup_window_sampled && f.report.startup_window_result==ZARC_EXPIRED && f.report.startup_elapsed_ms==11);
    ZARC_TEST_CHECK(f.log[0]==1 && f.log[1]==2 && f.log[2]==12 && f.log[3]==11);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    checked_init(&f,s); s[0].start_delay=11;
    ZARC_TEST_CHECK(zarc_native_start_checked_timed(&f.rt,&policy,&f.report,20)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(!zarc_native_ready(&f.rt) && f.report.count==2 && f.report.records[0].result==ZARC_EXPIRED);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
}
/* Two individually monotonic callbacks can still straddle a clock regression. */
static uint32_t inter_transition_clock(void *p) {
    struct checked_fixture *f=p;
    ++f->inter_clock_reads;
    return f->inter_clock_reads==3 ? f->clock-1 : f->clock;
}
static void test_inter_transition_clock(void) {
    struct checked_fixture f; struct checked_service s[4];
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    f.inter_clock_reads=0; f.rt.clock_ms=inter_transition_clock;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(f.report.count>=2 && f.report.records[1].result==ZARC_INVALID &&
        !f.report.records[1].timing_valid && f.rt.faulted && !f.rt.running);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);

    /* Each callback may be locally monotonic while the clock between checked
     * operations regresses. The prior transaction's high-water is retained. */
    checked_init(&f,s);
    s[0].start_delay=4;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(f.rt.lifecycle_clock_seen && f.rt.lifecycle_clock_high_water==104);
    f.clock=103;
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,4,&policy,&f.report)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(f.report.records[0].result==ZARC_INVALID &&
        !f.report.records[0].timing_valid && f.rt.faulted && !f.rt.running);
    ZARC_TEST_CHECK(f.rt.lifecycle_clock_high_water==104);
    f.clock=104;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
}
static void test_bound_lifecycle_policy(void) {
    struct checked_fixture f; struct checked_service s[4];
    struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},
        {3,10,10,10,10},{4,10,10,10,10}};
    struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    limits[1].stop_ms=0;
    ZARC_TEST_CHECK(zarc_native_bind_lifecycle_policy(&f.rt,&policy)==ZARC_INVALID);
    limits[1].stop_ms=10;
    ZARC_TEST_CHECK(zarc_native_bind_lifecycle_policy(&f.rt,&policy)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_bind_lifecycle_policy(&f.rt,&policy)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_start_timed(&f.rt,10)==ZARC_CONFLICT && f.used==0);

    const struct zarc_native_transition_limits first=limits[0];
    limits[0]=limits[3]; limits[3]=first;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    const uint32_t epoch=f.report.epoch;
    const size_t count=f.report.count;
    limits[1].stop_ms=11;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_pause(&f.rt,4)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_resume(&f.rt,4)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,NULL,0)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(f.rt.running && f.used==4 && f.report.epoch==epoch && f.report.count==count);
    limits[1].stop_ms=10;
    policy.fault_policy=ZARC_NATIVE_FAIL_STOP;
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_CONFLICT && f.rt.delivered==0);
    policy.fault_policy=ZARC_NATIVE_CONTAIN_DEPENDENTS;
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_OK && f.rt.delivered==1);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    limits[1].start_ms=11;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_bind_lifecycle_policy(&f.rt,&policy)==ZARC_CONFLICT);
    limits[1].start_ms=10;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
}
static void test_checked_policy_snapshot(void) {
    struct checked_fixture f; struct checked_service s[4];
    struct zarc_native_transition_limits limits[]={{4,10,10,10,10},{2,10,10,10,10},
        {3,10,10,10,10},{1,10,10,10,10}};
    struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    s[0].change_start_limit=&limits[1];
    s[1].start_delay=5;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(limits[1].start_ms==1 && f.report.limits[1].start_ms==10);
    ZARC_TEST_CHECK(f.report.records[1].service==2 && f.report.records[1].limit_ms==10);
    ZARC_TEST_CHECK(f.report.fault_policy==ZARC_NATIVE_CONTAIN_DEPENDENTS && f.report.policy_count==4);
    for (size_t i=0;i<f.report.policy_count;++i) ZARC_TEST_CHECK(f.report.limits[i].id==i+1);
    /* A caller may reuse retained evidence as the next policy's source. */
    policy.limits=f.report.limits;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(f.report.limits[1].start_ms==10 && f.report.count==4);
}
static void test_checked_lifecycle(void) {
    struct checked_fixture f; struct checked_service s[4];
    struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    policy.count=3;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_INVALID && f.used==0 && !f.rt.started);
    policy.count=4; limits[3].id=3;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_INVALID && f.used==0);
    limits[3].id=4; limits[0].pause_ms=0;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_INVALID && f.used==0);
    limits[0].pause_ms=10; s[0].start_delay=10; s[1].start_delay=11;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE && !f.rt.started && !f.rt.running);
    ZARC_TEST_CHECK(f.report.count==4 && !f.report.omitted && f.report.records[0].result==ZARC_OK);
    ZARC_TEST_CHECK(f.report.records[1].result==ZARC_EXPIRED && f.report.records[1].callback_succeeded && f.report.records[1].timing_valid);
    ZARC_TEST_CHECK(f.report.records[0].end_ms-f.report.records[0].begin_ms==10);
    ZARC_TEST_CHECK(f.report.records[1].end_ms-f.report.records[1].begin_ms==11);
    ZARC_TEST_CHECK(f.log[0]==1 && f.log[1]==2 && f.log[2]==12 && f.log[3]==11);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    s[1].start_delay=0;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK && zarc_ready(&f.rt.logical));
    ZARC_TEST_CHECK(f.report.count==4 && f.report.records[0].service==1 && f.report.records[3].service==4);
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_OK && f.writes[1]==42 && f.rt.delivered==1);
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_UNKNOWN && f.rt.delivered==1);
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,3,&policy,&f.report)==ZARC_OK);
    s[1].event_delay=11;
    unsigned before=f.used;
    ZARC_TEST_CHECK(checked_send(&f,2,&policy)==ZARC_UNAVAILABLE && f.rt.timing.misses==1);
    ZARC_TEST_CHECK(f.rt.running && !f.rt.faulted && !zarc_ready(&f.rt.logical));
    struct zarc_timing measured={0};
    ZARC_TEST_CHECK(zarc_native_service_timing(&f.rt,2,&measured)==ZARC_OK &&
        measured.samples==2 && measured.misses==1 && measured.max_elapsed_ms==11);
    ZARC_TEST_CHECK(zarc_native_service_timing(&f.rt,1,&measured)==ZARC_OK &&
        !measured.samples && !measured.misses);
    ZARC_TEST_CHECK(zarc_native_service_timing(&f.rt,99,&measured)==ZARC_UNAVAILABLE &&
        !measured.samples);
    ZARC_TEST_CHECK(f.used==before+2 && f.log[before]==13 && f.log[before+1]==12);
    ZARC_TEST_CHECK(checked_state(&f,1)==ZARC_READY && checked_state(&f,2)==ZARC_FAULT && checked_state(&f,3)==ZARC_FAULT && checked_state(&f,4)==ZARC_READY);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,2,1,99)==ZARC_DENIED && zarc_native_access(&f.rt,4,3,7)==ZARC_OK && f.writes[3]==7);
    ZARC_TEST_CHECK(zarc_native_recover_checked(&f.rt,2,&policy,&f.report)==ZARC_UNAVAILABLE); /* route requires reconciliation */
    ZARC_TEST_CHECK(zarc_native_recover_checked(&f.rt,3,&policy,&f.report)==ZARC_UNAVAILABLE); /* failed dependency */
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    s[1].event_delay=0;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK && checked_send(&f,1,&policy)==ZARC_OK);
    s[3].pause_delay=11;
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,4,&policy,&f.report)==ZARC_UNAVAILABLE && checked_state(&f,4)==ZARC_FAULT);
    ZARC_TEST_CHECK(f.report.count==2 && f.report.records[0].result==ZARC_EXPIRED);
    s[3].pause_delay=0;
    ZARC_TEST_CHECK(zarc_native_recover_checked(&f.rt,4,&policy,&f.report)==ZARC_OK && checked_state(&f,4)==ZARC_READY);
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,4,&policy,&f.report)==ZARC_OK);
    s[3].resume_delay=11;
    ZARC_TEST_CHECK(zarc_native_resume_checked(&f.rt,4,&policy,&f.report)==ZARC_UNAVAILABLE && checked_state(&f,4)==ZARC_FAULT);
    ZARC_TEST_CHECK(zarc_native_recover_checked(&f.rt,4,&policy,&f.report)==ZARC_OK);
    s[2].stop_delay=11; before=f.used;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE && !f.rt.started && f.rt.faulted);
    ZARC_TEST_CHECK(f.used==before+4 && f.log[before]==14 && f.log[before+1]==13 && f.log[before+2]==12 && f.log[before+3]==11);
    ZARC_TEST_CHECK(f.report.records[1].result==ZARC_EXPIRED && f.report.records[1].callback_succeeded);
    before=f.used;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && f.used==before);
}
/* Preserve the #426 independent routed-service regression using the canonical
 * checked lifecycle API, rather than duplicate its superseded start API. */
static void test_independent_routed_service(void) {
    struct checked_fixture f; struct checked_service s[4];
    const struct zarc_native_transition_limits limits[]={{4,10,10,10,10},{2,10,10,10,10},{1,10,10,10,10},{3,10,10,10,10}};
    const struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init_routes(&f,s,true);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    s[1].event_fail=true;
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_UNAVAILABLE && f.rt.running && !f.rt.faulted);
    ZARC_TEST_CHECK(checked_state(&f,1)==ZARC_READY && checked_state(&f,2)==ZARC_FAULT && checked_state(&f,3)==ZARC_FAULT && checked_state(&f,4)==ZARC_READY);
    struct zarc_native_observation o={.version=1,.epoch=f.rt.epoch,.generation=1,.tick=f.clock,.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="independent"};
    uint8_t bytes[72]; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,bytes,sizeof bytes,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch_checked(&f.rt,4,4,3,bytes,n,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(f.writes[3]==42 && f.rt.delivered==1);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && !f.rt.started);
}
static void test_checked_failed_cleanup(void) {
    struct checked_fixture f; struct checked_service s[4];
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,s);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    s[1].event_fail=true; s[2].stop_fail=true;
    unsigned before=f.used;
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_UNAVAILABLE && f.rt.faulted && !f.rt.running);
    ZARC_TEST_CHECK(f.used==before+2 && f.log[before]==13 && f.log[before+1]==14);
    ZARC_TEST_CHECK(f.report.count==2 && f.report.records[0].service==3 && !f.report.records[0].callback_succeeded);
    ZARC_TEST_CHECK(f.report.records[1].service==4 && f.report.records[1].callback_succeeded);
    ZARC_TEST_CHECK(f.report.blocked_count==2 && f.report.blocked_cleanup[0]==2 && f.report.blocked_cleanup[1]==1);
    /* Neither the failed leaf nor its retained prerequisites are retried implicitly. */
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,1)==ZARC_UNAVAILABLE);
    s[2].stop_fail=false;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && !f.rt.started);
    checked_init(&f,s); s[2].start_fail=true; s[2].stop_fail=true;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE && f.rt.faulted);
    ZARC_TEST_CHECK(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==13);
    ZARC_TEST_CHECK(f.report.count==4 && f.report.records[3].kind==ZARC_NATIVE_STOP);
    ZARC_TEST_CHECK(!f.report.records[3].callback_succeeded && f.rt.started);
    s[2].stop_fail=false;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && !f.rt.started);
    ZARC_TEST_CHECK(f.used==7 && f.log[4]==13 && f.log[5]==12 && f.log[6]==11);
    checked_init(&f,s); s[0].clock_regress=true;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE && !f.rt.running);
    ZARC_TEST_CHECK(f.report.records[0].result==ZARC_INVALID && !f.report.records[0].timing_valid);
    checked_init(&f,s);
    /* Preserve #424: a callback clock regression must not enter timing statistics. */
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    s[1].clock_regress=true;
    ZARC_TEST_CHECK(checked_send(&f,1,&policy)==ZARC_UNAVAILABLE && f.rt.faulted);
    ZARC_TEST_CHECK(f.rt.timing.samples==0 && f.rt.timing.misses==0 && f.rt.delivered==0);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    checked_init(&f,s);
    /* Optional service 3 still owns resources after a failed start and stop. */
    for (unsigned i=0;i<f.rt.count;++i) if (f.rt.app[i].id==3) {
        f.rt.app[i].mandatory=false; f.rt.logical.services[i].mandatory=false;
    }
    s[2].start_fail=true; s[2].stop_fail=true;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_UNAVAILABLE && f.rt.faulted);
    ZARC_TEST_CHECK(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==13);
    ZARC_TEST_CHECK(f.report.count==4 && !f.report.records[3].callback_succeeded && f.rt.started);
    s[2].stop_fail=false;
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK && !f.rt.started);
    ZARC_TEST_CHECK(f.used==7 && f.log[4]==13 && f.log[5]==12 && f.log[6]==11);
}

extern int zarc_native_cpp_regression(void);
int zarc_native_queue_test(void);
extern int zarc_native_teardown_test(void);
static enum zarc_result checked_request_handler(void *p,const struct zarc_request *request) {
    struct checked_service *s=p;
    return zarc_native_access(&s->f->rt,s->id,(uint8_t)(s->id-1),request->value);
}
static void test_request_clock_regression(void) {
    struct checked_fixture f; struct checked_service s[4];
    struct zarc_native_request_link link={0};
    struct zarc_native_request_outcome outcome={0};
    checked_init(&f,s);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.rt,7,11,1,2,0,&s[1],checked_request_handler)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_close(NULL)==ZARC_INVALID);
    f.rt.busy=true;
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_CONFLICT && link.admission.available);
    f.rt.busy=false;
    struct zarc_request request={1,1,42,0,7,1,200,11};
    uint8_t bytes[ZARC_WIRE_SIZE];
    f.clock=101;
    ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_OK && f.writes[1]==42);
    request.id=2; request.value=17; f.clock=100;
    ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_UNAVAILABLE && f.writes[1]==42);
    ZARC_TEST_CHECK(!link.admission.available && outcome.id==1);
    ZARC_TEST_CHECK(zarc_native_request_outcome_read(&link,11,true,7,1,&outcome)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK && !link.runtime && link.last_session==7);
    ZARC_TEST_CHECK(zarc_native_queue_cancel(NULL)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.rt,7,11,1,2,0,&s[1],checked_request_handler)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.rt,8,11,1,2,0,&s[1],checked_request_handler)==ZARC_OK);
    request.session=8; request.id=1;
    ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_OK && f.writes[1]==17);
    /* Even an expired admission samples time; rewinding must not make it valid. */
    request.id=2; request.value=18; request.valid_until_ms=100; f.clock=101;
    ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_EXPIRED && f.writes[1]==17);
    f.clock=100;
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_UNAVAILABLE && f.writes[1]==17);
    ZARC_TEST_CHECK(!link.admission.available);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK);
    /* Regressing below the open sample is refused before the first handler. */
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.rt,9,11,1,2,0,&s[1],checked_request_handler)==ZARC_OK);
    request.session=9; request.id=1; request.valid_until_ms=99; f.clock=99;
    ZARC_TEST_CHECK(zarc_encode(&request,bytes,sizeof bytes)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,bytes,sizeof bytes,&outcome)==ZARC_UNAVAILABLE && f.writes[1]==17);
    ZARC_TEST_CHECK(!link.admission.available);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
}
struct provider_fixture {
    struct zarc_resource_bank bank;
    struct zarc_native_app rt;
    unsigned log[32],used;
    uint32_t clock;
};
struct provider_actor {
    struct provider_fixture *f;
    unsigned marker,writes;
    uint32_t value;
    bool fail_acquire,fail_release,fail_write;
};
static int provider_acquire(void *p) {
    struct provider_actor *a=p;
    ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]);
    a->f->log[a->f->used++]=a->marker;
    ZARC_TEST_CHECK(zarc_resource_bank_stop(&a->f->bank)==ZARC_CONFLICT);
    return a->fail_acquire;
}
static int provider_release(void *p) {
    struct provider_actor *a=p;
    ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]);
    a->f->log[a->f->used++]=10+a->marker;
    return a->fail_release;
}
static int provider_write(void *p,uint32_t value) {
    struct provider_actor *a=p;
    ++a->writes;
    ZARC_TEST_CHECK(zarc_resource_bank_write(&a->f->bank,0,value)==ZARC_CONFLICT);
    if (a->fail_write) return 1;
    a->value=value; return 0;
}
static struct zarc_resource_provider selected_provider(struct provider_actor *a,uint8_t id,uint32_t physical) {
    return (struct zarc_resource_provider){.resource=id,.abi=ZARC_RESOURCE_PROVIDER_ABI,
        .provider_id=a->marker,.provider_revision=1,.physical_id=physical,.semantics_id=100+id,
        .minimum=0,.maximum=100,.context=a,.acquire=provider_acquire,.release=provider_release,.write=provider_write};
}
static uint32_t provider_clock(void *p) { return ((struct provider_fixture*)p)->clock; }
static int provider_broker(void *p,uint8_t id,uint32_t value) {
    return zarc_resource_bank_write(&((struct provider_fixture*)p)->bank,id,value)!=ZARC_OK;
}
static int provider_event(void *p,const struct zarc_native_observation *o) { (void)p; (void)o; return 0; }
static void test_provider_substitution(void) {
    struct provider_fixture f={0};
    struct provider_actor a={.f=&f,.marker=1},b={.f=&f,.marker=2},replacement={.f=&f,.marker=3};
    struct zarc_resource_provider choices[]={selected_provider(&b,1,20),selected_provider(&a,0,10)};
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,1)==ZARC_INVALID && !f.bank.configured);
    choices[0].physical_id=10;
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_CONFLICT);
    choices[0].physical_id=20;
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_OK);
    b.fail_acquire=true; b.fail_release=true;
    ZARC_TEST_CHECK(zarc_resource_bank_start(&f.bank)==ZARC_UNAVAILABLE && !f.bank.running && f.bank.acquired==3);
    ZARC_TEST_CHECK(f.used==3 && f.log[0]==1 && f.log[1]==2 && f.log[2]==12);
    ZARC_TEST_CHECK(f.bank.acquisition_failed && f.bank.rollback_failed);
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_resource_bank_start(&f.bank)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_resource_bank_write(&f.bank,0,1)==ZARC_UNAVAILABLE);
    b.fail_release=false;
    ZARC_TEST_CHECK(zarc_resource_bank_stop(&f.bank)==ZARC_OK && !f.bank.acquired);
    ZARC_TEST_CHECK(f.used==5 && f.log[3]==12 && f.log[4]==11);
    b.fail_acquire=false;
    ZARC_TEST_CHECK(zarc_resource_bank_start(&f.bank)==ZARC_OK);
    ZARC_TEST_CHECK(!f.bank.acquisition_failed && !f.bank.rollback_failed);
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_init(&f.rt,2,3,&f,provider_clock,provider_broker)==ZARC_OK);
    struct zarc_native_descriptor one={.id=1,.abi=1,.deadline_ms=10,.resources=1,.mandatory=true,
        .producer="one",.start=change,.stop=change,.pause=change,.resume=change,.event=provider_event};
    struct zarc_native_descriptor two=one;
    two.id=2; two.resources=2; strcpy(two.producer,"two");
    ZARC_TEST_CHECK(zarc_native_register(&f.rt,&one)==ZARC_OK && zarc_native_register(&f.rt,&two)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&f.rt)==ZARC_OK && zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,1,42)==ZARC_DENIED && !b.writes);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,0,101)==ZARC_UNAVAILABLE && !a.writes);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,0,42)==ZARC_OK && a.value==42 && a.writes==1);
    a.fail_write=true;
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,0,43)==ZARC_UNAVAILABLE && a.writes==2);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,0,43)==ZARC_UNAVAILABLE && a.writes==2);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,2,1,17)==ZARC_OK && b.value==17);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK && zarc_resource_bank_stop(&f.bank)==ZARC_OK);
    choices[1]=selected_provider(&replacement,0,30);
    choices[1].semantics_id=999;
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_INCOMPATIBLE);
    ZARC_TEST_CHECK(f.bank.providers[0].provider_id==1);
    choices[1].semantics_id=100;
    ZARC_TEST_CHECK(zarc_resource_bank_configure(&f.bank,3,choices,2)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_resource_bank_start(&f.bank)==ZARC_OK && zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,0,42)==ZARC_OK && replacement.value==42 && replacement.writes==1);
    ZARC_TEST_CHECK(a.writes==2 && f.bank.providers[0].provider_id==3);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK && zarc_resource_bank_stop(&f.bank)==ZARC_OK);
}

static void test_queue_checked_cancellation_and_counters(void) {
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_queue q={0};
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_queue_init(&q,&f.rt,2,2,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=f.rt.epoch,.generation=1,.tick=f.clock,.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="source"};
    uint8_t wire[72]; size_t n=0;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_enqueue(&q,1,2,0,wire,n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_run_next(&q)==ZARC_OK);
    o.generation=2;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_enqueue(&q,1,2,0,wire,n)==ZARC_OK);
    f.rt.busy=true;
    ZARC_TEST_CHECK(zarc_native_queue_cancel(&q)==ZARC_CONFLICT && q.count==1);
    f.rt.busy=false;
    ZARC_TEST_CHECK(zarc_native_queue_cancel(&q)==ZARC_OK && !q.count && q.cancelled==1);
    q.refused=UINT32_MAX;
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&q,1,2,0,NULL)==ZARC_INVALID);
    struct zarc_native_queue_metrics metrics={0};
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&q,&metrics)==ZARC_OK && metrics.refused==UINT32_MAX && metrics.counter_saturated);
    ZARC_TEST_CHECK(metrics.admitted==2 && metrics.completed==1 && metrics.cancelled==1 && !metrics.failed_dispatch && !metrics.pending);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
}
static void test_bounded_runtime_records(void) {
    struct zarc_record_buffer buffer;
    const struct zarc_record_policy static_policy[ZARC_RECORD_CLASSES]={{1,1,10},{1,1,10},{1,1,10},{1,1,10}};
    uint8_t value=42; struct zarc_record_item static_item; enum zarc_record_class static_kind;
    ZARC_TEST_CHECK(zarc_record_init(&buffer,static_policy));
    ZARC_TEST_CHECK(zarc_record_offer(&buffer,ZARC_RECORD_FAULT,&value,1,1)==ZARC_RECORD_OK);
    ZARC_TEST_CHECK(zarc_record_take(&buffer,&static_item,&static_kind,1)==ZARC_RECORD_OK && static_kind==ZARC_RECORD_FAULT && static_item.data[0]==42);
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_records records={0};
    struct zarc_native_record_policy policies[]={{2,1,false},{2,1,false},{2,2,true},{1,1,false}};
    struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    struct zarc_native_lifecycle_policy policy={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    checked_init(&f,services);
    policies[0].sample_every=2;
    ZARC_TEST_CHECK(zarc_records_init(&records,policies,4)==ZARC_INVALID);
    policies[0].sample_every=1;
    ZARC_TEST_CHECK(zarc_records_init(&records,policies,4)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_attach_records(&f.rt,&records)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_attach_records(&f.rt,&records)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(records.lanes[ZARC_RECORD_LOG].count==2 && records.lanes[ZARC_RECORD_LOG].dropped==2);
    for (uint32_t i=1;i<=7;++i) ZARC_TEST_CHECK(checked_send(&f,i,&policy)==ZARC_OK);
    ZARC_TEST_CHECK(f.rt.delivered==7 && f.rt.timing.misses==0);
    struct zarc_native_record_lane *lane=&records.lanes[ZARC_RECORD_TELEMETRY];
    ZARC_TEST_CHECK(lane->offered==7 && lane->sampled_out==3 && lane->admitted==4 &&
           lane->evicted==2 && lane->count==2 && lane->high_water==2);
    ZARC_TEST_CHECK(zarc_records_offer(&records,ZARC_RECORD_TRACE,1,100,1,5,0)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_records_offer(&records,ZARC_RECORD_TRACE,1,100,1,5,0)==ZARC_FULL);
    services[1].event_delay=11;
    ZARC_TEST_CHECK(checked_send(&f,8,&policy)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(records.lanes[ZARC_RECORD_FAULT].count==1 && f.rt.timing.misses==1);
    struct zarc_record item;
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_FAULT &&
           item.service==2 && item.code==4 && item.value==ZARC_EXPIRED);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_LOG);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_LOG);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_TELEMETRY && item.sequence==5);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_TELEMETRY && item.sequence==7);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_OK && item.kind==ZARC_RECORD_TRACE);
    ZARC_TEST_CHECK(zarc_records_take(&records,&item)==ZARC_UNAVAILABLE);
    for (size_t i=0;i<ZARC_RECORD_CLASSES;++i) {
        lane=&records.lanes[i];
        ZARC_TEST_CHECK(lane->offered==lane->sampled_out+lane->admitted+lane->dropped);
        ZARC_TEST_CHECK(lane->admitted==lane->evicted+lane->drained+lane->count);
    }
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&policy,&f.report)==ZARC_OK);
}
static bool gate_evidence(void *ctx,uint16_t code,uint32_t now,
                          enum zarc_diag_quality quality,bool enabled,bool storage,int32_t measurement)
{
    unsigned *count=ctx;
    (void)code; (void)now; (void)quality; (void)enabled; (void)storage; (void)measurement;
    ++*count; return true;
}
static bool gate_evidence_reject(void *ctx,uint16_t code,uint32_t now,
    enum zarc_diag_quality quality,bool enabled,bool storage,int32_t measurement)
{
    (void)gate_evidence(ctx,code,now,quality,enabled,storage,measurement);
    return false;
}
static void test_diagnostic_execution_gate(void)
{
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_diagnostic_gate gate={0};
    struct zarc_diag_policy policies[]={{21,1,1,2,10,true},{22,1,1,2,10,true}};
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy lifecycle={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    unsigned evidence=0;
    checked_init_routes(&f,services,true);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,2,&gate,policies,2,false)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,2,&gate,policies,2,true)==ZARC_OK);
    policies[0].code=99; /* admitted copy remains unchanged */
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_function_available(&f.rt,2,f.clock)==ZARC_DENIED);
    ZARC_TEST_CHECK(checked_send(&f,1,&lifecycle)==ZARC_DENIED && !f.writes[1] && !f.rt.delivered);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,2,1,7)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,99,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,21,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(checked_send(&f,1,&lifecycle)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,22,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_function_available(&f.rt,2,f.clock)==ZARC_OK);
    ZARC_TEST_CHECK(checked_send(&f,1,&lifecycle)==ZARC_OK && f.writes[1]==42);
    struct zarc_native_request_link link={0};
    struct zarc_native_request_outcome outcome={0};
    struct zarc_request request={1,1,17,0,7,1,200,11};
    uint8_t wire[ZARC_WIRE_SIZE];
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.rt,7,11,1,2,0,&services[1],checked_request_handler)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,21,ZARC_DIAG_FAIL,true,false,5,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&outcome)==ZARC_DENIED && f.writes[1]==42);
    ZARC_TEST_CHECK(checked_send(&f,2,&lifecycle)==ZARC_DENIED && f.writes[1]==42);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,7)==ZARC_OK && f.writes[3]==7);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,21,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&outcome)==ZARC_OK && f.writes[1]==17);
    f.clock+=10;
    ZARC_TEST_CHECK(checked_send(&f,2,&lifecycle)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_function_available(&f.rt,2,f.clock)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,21,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_function_available(&f.rt,2,f.clock)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,2,22,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_function_available(&f.rt,2,f.clock)==ZARC_OK && gate.events[0].occurrences==1);
    ZARC_TEST_CHECK(evidence==6);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
}
static void test_diagnostic_lifecycle_requalification(void)
{
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_diagnostic_gate gate={0};
    const struct zarc_diag_policy policy={31,1,1,2,100,true};
    const struct zarc_native_transition_limits limits[]={{1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10}};
    const struct zarc_native_lifecycle_policy lifecycle={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    unsigned evidence=0;
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_FAIL,true,true,15,gate_evidence,&evidence)==ZARC_OK);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_PASS,true,false,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,7)==ZARC_OK);
    const uint32_t epoch=f.rt.epoch;
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,4,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_resume_checked(&f.rt,4,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(f.rt.epoch==epoch && zarc_native_access(&f.rt,4,3,8)==ZARC_DENIED && f.writes[3]==7);
    ZARC_TEST_CHECK(gate.events[0].stored && gate.events[0].frame==15 && gate.events[0].occurrences==1);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_PASS,true,false,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,8)==ZARC_OK);
    services[3].pause_fail=true;
    ZARC_TEST_CHECK(zarc_native_pause_checked(&f.rt,4,&lifecycle,&f.report)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(checked_state(&f,4)==ZARC_FAULT);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    services[3].pause_fail=false;
    ZARC_TEST_CHECK(zarc_native_recover_checked(&f.rt,4,&lifecycle,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(f.rt.epoch==epoch && zarc_native_access(&f.rt,4,3,9)==ZARC_DENIED && f.writes[3]==8);
    ZARC_TEST_CHECK(gate.events[0].stored && gate.events[0].occurrences==1 && gate.frame_epoch[0]==epoch);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,31,ZARC_DIAG_PASS,true,false,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,9)==ZARC_OK && evidence==4);
    ZARC_TEST_CHECK(zarc_native_stop_checked(&f.rt,&lifecycle,&f.report)==ZARC_OK);
}
struct gate_history_fixture {
    struct zarc_diag_history history;
    unsigned reads,writes;
    bool available,write_ok;
    struct checked_fixture *clock_owner;
    uint32_t read_delay,write_delay;
};
static bool gate_history_read(void *ctx,uint32_t service,uint16_t code,struct zarc_diag_history *out)
{
    struct gate_history_fixture *f=ctx;
    ZARC_TEST_CHECK(service==4 && code==41);
    ++f->reads;
    if (f->clock_owner) f->clock_owner->clock+=f->read_delay;
    if (!f->available) return false;
    *out=f->history; return true;
}
static bool gate_history_write(void *ctx,uint32_t service,uint16_t code,const struct zarc_diag_history *history)
{
    struct gate_history_fixture *f=ctx;
    ZARC_TEST_CHECK(service==4 && code==41);
    ++f->writes;
    if (f->clock_owner) f->clock_owner->clock+=f->write_delay;
    if (!f->write_ok) return false;
    f->history=*history; return true;
}
static bool partial_history_read(void *ctx,uint32_t service,uint16_t code,struct zarc_diag_history *out)
{
    const struct zarc_diag_policy *policy=ctx;
    ZARC_TEST_CHECK(service==4);
    if (code!=policy->code) return false;
    *out=(struct zarc_diag_history){.version=ZARC_DIAG_HISTORY_VERSION,.policy=*policy};
    return true;
}
static bool partial_history_write(void *ctx,uint32_t service,uint16_t code,const struct zarc_diag_history *history)
{
    (void)ctx; (void)service; (void)code; (void)history;
    return false;
}
static void test_partial_diagnostic_restore(void)
{
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_diagnostic_gate gate={0};
    struct zarc_diag_policy policies[]={{41,1,1,2,100,true},{42,1,1,2,100,true}};
    struct zarc_native_diagnostic_storage provider={policies,partial_history_read,partial_history_write};
    struct zarc_native_diagnostic_history_status status={0};
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,policies,2,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_diagnostic_storage_status(&f.rt,4,41,&status)==ZARC_OK);
    ZARC_TEST_CHECK(status.restore_result==ZARC_OK && status.history_admitted && !status.evidence_failed);
    ZARC_TEST_CHECK(zarc_native_diagnostic_storage_status(&f.rt,4,42,&status)==ZARC_OK);
    ZARC_TEST_CHECK(status.restore_result!=ZARC_OK && !status.history_admitted && status.evidence_failed);
    ZARC_TEST_CHECK(zarc_native_diagnostic_storage_status(&f.rt,4,43,&status)==ZARC_INVALID && status.evidence_failed);
}
static void test_diagnostic_storage_provider(void)
{
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_diagnostic_gate gate={0};
    const struct zarc_diag_policy policy={41,1,1,2,100,true};
    struct gate_history_fixture disk={
        .history={.version=ZARC_DIAG_HISTORY_VERSION,.policy=policy},
        .available=true,.write_ok=true
    };
    struct zarc_native_diagnostic_storage provider={&disk,gate_history_read,gate_history_write};
    unsigned evidence=0;
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_OK && disk.reads==1);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_FAIL,true,true,15,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(disk.writes==1 && disk.history.occurrences==1 && disk.history.stored && disk.history.frame==15);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_FAIL,true,true,16,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(disk.writes==1); /* repeated failure does not consume write budget */
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    /* Recreate the runtime and gate; only historical state is restored. */
    memset(&gate,0,sizeof gate);
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_OK && disk.reads==2);
    ZARC_TEST_CHECK(gate.events[0].stored && gate.events[0].occurrences==1 && !gate.events[0].seen);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,7)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,false,0,gate_evidence,&evidence)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,7)==ZARC_OK && disk.writes==1);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_OK);
    ++f.clock; disk.write_ok=false;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(disk.writes==2 && disk.history.stored && gate.events[0].evidence_failed);
    ZARC_TEST_CHECK(!gate.history_admitted[0]);
    ++f.clock; disk.write_ok=true;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_FAIL,true,true,19,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(disk.writes==2 && disk.history.frame==15 && disk.history.occurrences==1);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,8)==ZARC_DENIED && f.writes[3]==7);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    memset(&gate,0,sizeof gate);
    checked_init(&f,services); disk.available=false;
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(!gate.history_admitted[0]);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,true,0,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    const unsigned before_evidence=evidence;
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_FAIL,true,true,20,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(disk.writes==2 && disk.history.frame==15 && evidence==before_evidence+1);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,9)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);

    memset(&gate,0,sizeof gate);
    checked_init(&f,services);
    disk=(struct gate_history_fixture){.history={.version=ZARC_DIAG_HISTORY_VERSION,.policy=policy},
        .available=true,.write_ok=true};
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    /* Evidence-only loss must persist even when occurrence/frame did not change. */
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,false,0,
        gate_evidence_reject,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(disk.writes==1 && disk.history.incomplete && !disk.history.stored);
    ++f.clock;
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,false,0,
        gate_evidence,&evidence)==ZARC_UNAVAILABLE && disk.writes==1);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    memset(&gate,0,sizeof gate);
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage(&f.rt,4,&provider)==ZARC_UNAVAILABLE);
    struct zarc_native_diagnostic_history_status status={0};
    ZARC_TEST_CHECK(zarc_native_diagnostic_storage_status(&f.rt,4,41,&status)==ZARC_OK &&
        status.restore_result==ZARC_OK && status.history_admitted && status.evidence_failed);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_PASS,true,false,0,
        gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,4,3,9)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
}
static void test_timed_diagnostic_storage(void)
{
    struct checked_fixture f; struct checked_service services[4];
    struct zarc_native_diagnostic_gate gate={0};
    const struct zarc_diag_policy policy={41,1,1,2,100,true};
    struct gate_history_fixture disk={
        .history={.version=ZARC_DIAG_HISTORY_VERSION,.policy=policy},
        .available=true,.write_ok=true,.clock_owner=&f,.read_delay=2,.write_delay=3
    };
    const struct zarc_native_diagnostic_storage provider={&disk,gate_history_read,gate_history_write};
    const struct zarc_native_diagnostic_storage_budget budget={2,2};
    struct zarc_native_diagnostic_storage_budget retained={0};
    struct zarc_native_diagnostic_io_sample read={0},write={0};
    unsigned evidence=0;
    checked_init(&f,services);
    ZARC_TEST_CHECK(zarc_native_diagnostic_bind(&f.rt,4,&gate,&policy,1,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage_timed(&f.rt,4,&provider,budget)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_io_status(&f.rt,4,41,&retained,&read,&write)==ZARC_OK &&
        retained.read_ms==2 && retained.write_ms==2 && read.attempted && read.callback_succeeded &&
        read.timing_valid && read.deadline_met && !write.attempted);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_sample(&f.rt,4,41,ZARC_DIAG_FAIL,true,true,15,gate_evidence,&evidence)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_diagnostic_io_status(&f.rt,4,41,&retained,&read,&write)==ZARC_OK &&
        write.attempted && write.callback_succeeded && write.timing_valid && !write.deadline_met);
    ZARC_TEST_CHECK(disk.history.frame_epoch==f.rt.epoch && gate.frame_epoch[0]==f.rt.epoch &&
        !gate.history_admitted[0] && gate.events[0].evidence_failed);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_diagnostic_attach_storage_timed(&f.rt,4,&provider,budget)==ZARC_CONFLICT);
}
static void test_baseline_lifecycle(void) {
    struct fixture f={0}; struct app a={&f,1,false},b={&f,2,false},c={&f,3,true};
    struct zarc_native_descriptor one=descriptor(&a,"source",1,true),two=descriptor(&b,"sink",2,true),three=descriptor(&c,"optional",4,false);
    two.dependency_count=1; two.dependencies[0]=1;
    ZARC_TEST_CHECK(zarc_native_init(&f.rt,3,7,&f,clock_ms,resource)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_register(&f.rt,&two)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&f.rt)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_register(&f.rt,&one)==ZARC_OK && zarc_native_register(&f.rt,&one)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_register(&f.rt,&three)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_route_add(&f.rt,1,2,1)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_route_add(&f.rt,1,2,0)==ZARC_OK && zarc_native_compose(&f.rt)==ZARC_OK);
    enum zarc_state state;
    ZARC_TEST_CHECK(zarc_native_discover(&f.rt,1,2,&state)==ZARC_INCOMPATIBLE);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK && f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==13);
    ZARC_TEST_CHECK(zarc_native_discover(&f.rt,3,1,&state)==ZARC_OK && state==ZARC_STOPPED);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,1,1,42)==ZARC_DENIED && f.value==0);
    ZARC_TEST_CHECK(zarc_native_pause(&f.rt,1)==ZARC_CONFLICT && zarc_native_pause(&f.rt,2)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.rt,2,1,42)==ZARC_DENIED && zarc_native_resume(&f.rt,2)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="source"};
    uint8_t wire[72]; size_t n=0; f.clock=10;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,1,0,wire,n)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,2,2,1,wire,n)==ZARC_DENIED);
    /* Unusable qualities are not operational measurements. Neither
     * refusal consumes the generation nor invokes the resource handler. */
    const uint32_t unusable[]={ZARC_OBSERVATION_UNAVAILABLE,ZARC_OBSERVATION_INVALID};
    for (size_t i=0;i<sizeof unusable/sizeof unusable[0];++i) {
        o.quality=unusable[i];
        ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
        ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE);
        ZARC_TEST_CHECK(!f.value && !f.rt.delivered && !f.rt.timing.samples);
    }
    o.quality=ZARC_OBSERVATION_GOOD;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_OK && f.value==42 && f.rt.delivered==1);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNKNOWN);
    o.generation=2; o.tick=10; f.clock=21;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_EXPIRED);
    o.tick=21; f.slow=true;
    ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE && f.rt.faulted && f.rt.timing.misses==1);
    ZARC_TEST_CHECK(f.log[4]==12 && f.log[5]==11 && zarc_native_access(&f.rt,2,1,0)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_CONFLICT && zarc_native_stop(&f.rt)==ZARC_OK && f.rt.epoch==2);
    f.slow=false; ZARC_TEST_CHECK(zarc_native_start(&f.rt)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(zarc_native_stop(&f.rt)==ZARC_OK);
    struct zarc_native_app cycle;
    one.dependency_count=1; one.dependencies[0]=2;
    ZARC_TEST_CHECK(zarc_native_init(&cycle,2,3,&f,clock_ms,resource)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_register(&cycle,&one)==ZARC_OK && zarc_native_register(&cycle,&two)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&cycle)==ZARC_CONFLICT);
    struct zarc_native_app failed; one.dependency_count=0; a.bad=true;
    ZARC_TEST_CHECK(zarc_native_init(&failed,2,3,&f,clock_ms,resource)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_register(&failed,&one)==ZARC_OK && zarc_native_register(&failed,&two)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&failed)==ZARC_OK && zarc_native_start(&failed)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(failed.faulted && !failed.started && !failed.running && zarc_native_stop(&failed)==ZARC_OK);
}
static void run_teardown(void) { ZARC_TEST_CHECK(zarc_native_teardown_test()==0); }
static void run_cpp_regression(void) { ZARC_TEST_CHECK(zarc_native_cpp_regression()==0); }
static void run_queue(void) { ZARC_TEST_CHECK(zarc_native_queue_test()==0); }

int main(int argc,char **argv)
{
    static const struct { const char *name; void (*run)(void); } cases[]={
        {"test_partial_diagnostic_restore",test_partial_diagnostic_restore},
        {"test_diagnostic_storage_provider",test_diagnostic_storage_provider},
        {"test_diagnostic_lifecycle_requalification",test_diagnostic_lifecycle_requalification},
        {"test_diagnostic_execution_gate",test_diagnostic_execution_gate},
        {"test_queue_checked_cancellation_and_counters",test_queue_checked_cancellation_and_counters},
        {"test_bounded_runtime_records",test_bounded_runtime_records},
        {"test_provider_substitution",test_provider_substitution},
        {"test_request_clock_regression",test_request_clock_regression},
        {"run_teardown",run_teardown},
        {"run_cpp_regression",run_cpp_regression},
        {"test_startup_window",test_startup_window},
        {"test_checked_startup_window",test_checked_startup_window},
        {"test_inter_transition_clock",test_inter_transition_clock},
        {"test_checked_lifecycle",test_checked_lifecycle},
        {"test_checked_policy_snapshot",test_checked_policy_snapshot},
        {"test_bound_lifecycle_policy",test_bound_lifecycle_policy},
        {"test_independent_routed_service",test_independent_routed_service},
        {"test_checked_failed_cleanup",test_checked_failed_cleanup},
        {"test_timed_diagnostic_storage",test_timed_diagnostic_storage},
        {"test_baseline_lifecycle",test_baseline_lifecycle},
        {"run_queue",run_queue},
    };
    if (argc>2) return 2;
    bool matched=false;
    for (size_t i=0;i<sizeof cases/sizeof cases[0];++i) {
        if (argc==2 && strcmp(argv[1],cases[i].name)) continue;
        matched=true;
        printf("ZARC-NATIVE-CASE START %s\n",cases[i].name);
        fflush(stdout);
        cases[i].run();
        printf("ZARC-NATIVE-CASE PASS %s\n",cases[i].name);
    }
    return matched?0:2;
}
