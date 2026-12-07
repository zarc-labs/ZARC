/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include <assert.h>
#include <string.h>
struct fixture { struct zarc_native_app rt; uint32_t clock,value; unsigned log[24],used; bool slow; unsigned fail_stop_id,delay_start_id; uint32_t start_delay; bool reenter; };
struct app { struct fixture *f; unsigned id; bool bad; };
static int start(void *p) {
    struct app *a=p; a->f->log[a->f->used++]=a->id;
    if (a->f->delay_start_id==a->id) a->f->clock+=a->f->start_delay;
    return a->bad;
}
static int stop(void *p) {
    struct app *a=p; a->f->log[a->f->used++]=10+a->id;
    return a->f->fail_stop_id==a->id;
}
static int change(void *p) { (void)p; return 0; }
static uint32_t clock_ms(void *p) { return ((struct fixture*)p)->clock; }
static int resource(void *p,uint8_t id,uint32_t value) {
    if (id!=1) return 1;
    struct fixture *f=p;
    if (f->reenter) {
        assert(zarc_native_stop(&f->rt)==ZARC_CONFLICT);
        assert(zarc_native_access(&f->rt,4,id,value)==ZARC_DENIED);
    }
    f->value=value; return 0;
}
static int event(void *p,const struct zarc_native_observation *o) {
    struct app *a=p;
    if (a->f->slow) a->f->clock+=11;
    assert(zarc_native_access(&a->f->rt,1,0,9)==ZARC_DENIED);
    return zarc_native_access(&a->f->rt,a->id,1,(uint32_t)o->value)!=ZARC_OK;
}
static struct zarc_native_descriptor descriptor(struct app *a,const char *name,uint16_t mask,bool required) {
    struct zarc_native_descriptor d={.id=a->id,.abi=1,.deadline_ms=10,.resources=mask,.mandatory=required,
        .context=a,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    strcpy(d.producer,name); return d;
}
static int probe_event(void *p,const struct zarc_native_observation *o) {
    struct app *a=p; (void)o;
    if (a->f->slow) a->f->clock+=11;
    return a->bad;
}
static void chain(struct fixture *f,struct app a[4]) {
    const uint16_t masks[]={1,4,8,2};
    const char *names[]={"source","sink","dependent","independent"};
    assert(zarc_native_init(&f->rt,4,15,f,clock_ms,resource)==ZARC_OK);
    for (unsigned i=0;i<4;++i) {
        a[i]=(struct app){f,i+1,false};
        struct zarc_native_descriptor d=descriptor(&a[i],names[i],masks[i],true);
        d.event=probe_event;
        if (i==1 || i==2) { d.dependency_count=1; d.dependencies[0]=i; }
        assert(zarc_native_register(&f->rt,&d)==ZARC_OK);
    }
    assert(zarc_native_route_add(&f->rt,1,2,0)==ZARC_OK);
    assert(zarc_native_compose(&f->rt)==ZARC_OK);
}
static void teardown_refusal(void) {
    struct fixture f={0}; struct app a[4]; chain(&f,a);
    assert(zarc_native_start(&f.rt)==ZARC_OK);
    f.fail_stop_id=3;
    assert(zarc_native_stop(&f.rt)==ZARC_UNAVAILABLE);
    /* Independent service stopped; failed dependent and both prerequisites
     * remain started. No new resource access and no epoch advance. */
    assert(f.used==6 && f.log[4]==14 && f.log[5]==13);
    assert(f.rt.started==7 && f.rt.faulted && !f.rt.running && f.rt.epoch==1);
    assert(zarc_native_access(&f.rt,1,0,1)==ZARC_UNAVAILABLE);
    assert(zarc_native_start(&f.rt)==ZARC_CONFLICT);
    f.fail_stop_id=0;
    assert(zarc_native_stop(&f.rt)==ZARC_OK && !f.rt.started && f.rt.epoch==2);
    assert(f.used==9 && f.log[6]==13 && f.log[7]==12 && f.log[8]==11);
    assert(zarc_native_start(&f.rt)==ZARC_OK && zarc_native_stop(&f.rt)==ZARC_OK);
}
static void startup_rollback_refusal(void) {
    struct fixture f={0}; struct app a[4]; chain(&f,a);
    a[2].bad=true; f.fail_stop_id=3;
    assert(zarc_native_start(&f.rt)==ZARC_UNAVAILABLE);
    /* One stop attempt only, no implicit retry or prerequisite teardown. */
    assert(f.used==4 && f.log[3]==13 && f.rt.started==7 && f.rt.faulted);
    assert(zarc_native_start(&f.rt)==ZARC_CONFLICT);
    f.fail_stop_id=0; a[2].bad=false;
    assert(zarc_native_stop(&f.rt)==ZARC_OK && !f.rt.started);
    assert(f.used==7 && f.log[4]==13 && f.log[5]==12 && f.log[6]==11);
}
static void startup_window(void) {
    struct fixture f={0}; struct app a[4]; chain(&f,a);
    f.delay_start_id=2; f.start_delay=10;
    assert(zarc_native_start_timed(&f.rt,0)==ZARC_INVALID && f.used==0);
    assert(zarc_native_start_timed(&f.rt,10)==ZARC_OK && f.clock==10);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
    f.used=0; f.start_delay=11;
    assert(zarc_native_start_timed(&f.rt,10)==ZARC_UNAVAILABLE);
    assert(f.rt.faulted && !f.rt.running && !f.rt.started && !zarc_ready(&f.rt.logical));
    assert(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==12 && f.log[3]==11);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
    f.used=0; f.clock=UINT32_MAX-1; f.start_delay=2;
    assert(zarc_native_start_timed(&f.rt,10)==ZARC_UNAVAILABLE && !f.rt.started);
    assert(f.used==4 && f.log[2]==12 && f.log[3]==11);
}
static void contained_fault(bool late,bool cleanup_failed) {
    struct fixture f={0}; struct app a[4]; chain(&f,a);
    assert(zarc_native_start(&f.rt)==ZARC_OK);
    /* An already quiescent dependent is affected as well. */
    assert(zarc_native_pause(&f.rt,3)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.quality=1,.producer="source"};
    uint8_t wire[72]; size_t n=0; f.clock=10;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch_policy(&f.rt,1,2,0,wire,n,(enum zarc_native_fault_policy)99)==ZARC_INVALID);
    assert(f.rt.delivered==0 && f.used==4);
    a[1].bad=!late; f.slow=late;
    if (cleanup_failed) f.fail_stop_id=3;
    assert(zarc_native_dispatch_policy(&f.rt,1,2,0,wire,n,ZARC_NATIVE_CONTAIN)==ZARC_UNAVAILABLE);
    assert(f.rt.delivered==0 && f.rt.timing.misses==(uint32_t)late);
    if (cleanup_failed) {
        assert(f.rt.faulted && !f.rt.running && f.rt.started==15);
        assert(f.used==5 && f.log[4]==13);
        assert(zarc_native_access(&f.rt,4,1,42)==ZARC_UNAVAILABLE);
        f.fail_stop_id=0;
        assert(zarc_native_stop(&f.rt)==ZARC_OK && !f.rt.started);
        return;
    }
    assert(!f.rt.faulted && f.rt.running && f.rt.started==9 && !zarc_ready(&f.rt.logical));
    assert(f.used==6 && f.log[4]==13 && f.log[5]==12);
    enum zarc_state state;
    assert(zarc_native_discover(&f.rt,1,1,&state)==ZARC_OK && state==ZARC_READY);
    assert(zarc_native_discover(&f.rt,2,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&f.rt,3,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&f.rt,4,1,&state)==ZARC_OK && state==ZARC_READY);
    assert(zarc_native_access(&f.rt,2,2,42)==ZARC_DENIED);
    f.reenter=true;
    assert(zarc_native_access(&f.rt,4,1,42)==ZARC_OK && f.value==42);
    assert(!f.rt.busy && !f.rt.active && f.rt.running);
    assert(zarc_native_resume(&f.rt,3)==ZARC_INVALID && zarc_native_start(&f.rt)==ZARC_CONFLICT);
    assert(zarc_native_stop(&f.rt)==ZARC_OK && f.rt.epoch==2);
    assert(f.used==8 && f.log[6]==14 && f.log[7]==11);
    a[1].bad=false; f.slow=false;
    assert(zarc_native_start(&f.rt)==ZARC_OK);
    assert(zarc_native_dispatch_policy(&f.rt,1,2,0,wire,n,ZARC_NATIVE_CONTAIN)==ZARC_UNKNOWN);
    o.epoch=2; o.tick=f.clock;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch_policy(&f.rt,1,2,0,wire,n,ZARC_NATIVE_CONTAIN)==ZARC_OK);
    assert(f.rt.delivered==1 && zarc_native_stop(&f.rt)==ZARC_OK);
}
static void logical_quiescent_fault(void) {
    struct zarc_service services[4]={
        {.mandatory=true,.hardware_ready=true},
        {.dependencies=1,.mandatory=true,.hardware_ready=true},
        {.dependencies=2,.mandatory=true,.hardware_ready=true},
        {.mandatory=true,.hardware_ready=true}
    };
    struct zarc_runtime rt={0};
    assert(zarc_compose(&rt,services,4)==ZARC_OK && zarc_start(&rt)==ZARC_OK);
    assert(zarc_quiesce(&rt,2)==ZARC_OK);
    zarc_fault(&rt,0);
    assert(rt.services[0].state==ZARC_FAULT && rt.services[1].state==ZARC_FAULT);
    assert(rt.services[2].state==ZARC_FAULT && rt.services[3].state==ZARC_READY);
}
#ifdef ZARC_NATIVE_CPP_REGRESSION
extern int zarc_native_cpp_regression(void);
#endif
int main(void) {
#ifdef ZARC_NATIVE_CPP_REGRESSION
    assert(zarc_native_cpp_regression()==0);
#endif
    struct fixture f={0}; struct app a={&f,1,false},b={&f,2,false},c={&f,3,true};
    struct zarc_native_descriptor one=descriptor(&a,"source",1,true),two=descriptor(&b,"sink",2,true),three=descriptor(&c,"optional",4,false);
    two.dependency_count=1; two.dependencies[0]=1;
    assert(zarc_native_init(&f.rt,3,7,&f,clock_ms,resource)==ZARC_OK);
    assert(zarc_native_register(&f.rt,&two)==ZARC_OK);
    assert(zarc_native_compose(&f.rt)==ZARC_INVALID);
    assert(zarc_native_register(&f.rt,&one)==ZARC_OK && zarc_native_register(&f.rt,&one)==ZARC_CONFLICT);
    assert(zarc_native_register(&f.rt,&three)==ZARC_OK);
    assert(zarc_native_route_add(&f.rt,1,2,1)==ZARC_DENIED);
    assert(zarc_native_route_add(&f.rt,1,2,0)==ZARC_OK && zarc_native_compose(&f.rt)==ZARC_OK);
    enum zarc_state state;
    assert(zarc_native_discover(&f.rt,1,2,&state)==ZARC_INCOMPATIBLE);
    assert(zarc_native_start(&f.rt)==ZARC_OK && f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==13);
    assert(zarc_native_discover(&f.rt,3,1,&state)==ZARC_OK && state==ZARC_STOPPED);
    assert(zarc_native_access(&f.rt,1,1,42)==ZARC_DENIED && f.value==0);
    assert(zarc_native_pause(&f.rt,1)==ZARC_CONFLICT && zarc_native_pause(&f.rt,2)==ZARC_OK);
    assert(zarc_native_access(&f.rt,2,1,42)==ZARC_DENIED && zarc_native_resume(&f.rt,2)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.producer="source"};
    uint8_t wire[72]; size_t n=0; f.clock=10;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,1,0,wire,n)==ZARC_DENIED);
    assert(zarc_native_dispatch(&f.rt,2,2,1,wire,n)==ZARC_DENIED);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_OK && f.value==42 && f.rt.delivered==1);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNKNOWN);
    o.generation=2; o.tick=10; f.clock=21;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_EXPIRED);
    o.tick=21; f.slow=true;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE && f.rt.faulted && f.rt.timing.misses==1);
    assert(f.log[4]==12 && f.log[5]==11 && zarc_native_access(&f.rt,2,1,0)==ZARC_UNAVAILABLE);
    assert(zarc_native_start(&f.rt)==ZARC_CONFLICT && zarc_native_stop(&f.rt)==ZARC_OK && f.rt.epoch==2);
    f.slow=false; assert(zarc_native_start(&f.rt)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNKNOWN);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
    struct zarc_native_app cycle;
    one.dependency_count=1; one.dependencies[0]=2;
    assert(zarc_native_init(&cycle,2,3,&f,clock_ms,resource)==ZARC_OK);
    assert(zarc_native_register(&cycle,&one)==ZARC_OK && zarc_native_register(&cycle,&two)==ZARC_OK);
    assert(zarc_native_compose(&cycle)==ZARC_CONFLICT);
    struct zarc_native_app failed; one.dependency_count=0; a.bad=true;
    assert(zarc_native_init(&failed,2,3,&f,clock_ms,resource)==ZARC_OK);
    assert(zarc_native_register(&failed,&one)==ZARC_OK && zarc_native_register(&failed,&two)==ZARC_OK);
    assert(zarc_native_compose(&failed)==ZARC_OK && zarc_native_start(&failed)==ZARC_UNAVAILABLE);
    assert(failed.faulted && !failed.started && !failed.running && zarc_native_stop(&failed)==ZARC_OK);
    teardown_refusal(); startup_rollback_refusal(); startup_window();
    contained_fault(false,false); contained_fault(true,false); contained_fault(false,true);
    logical_quiescent_fault();
    return 0;
}
