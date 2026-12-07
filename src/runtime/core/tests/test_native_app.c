/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include <assert.h>
#include <string.h>
struct fixture { struct zarc_native_app rt; uint32_t clock,value; unsigned log[24],used; bool slow; };
struct app { struct fixture *f; unsigned id; bool bad; };
static int start(void *p) { struct app *a=p; a->f->log[a->f->used++]=a->id; return a->bad; }
static int stop(void *p) { struct app *a=p; a->f->log[a->f->used++]=10+a->id; return 0; }
static int change(void *p) { (void)p; return 0; }
static uint32_t clock_ms(void *p) { return ((struct fixture*)p)->clock; }
static int resource(void *p,uint8_t id,uint32_t value) {
    if (id!=1) return 1;
    ((struct fixture*)p)->value=value; return 0;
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
/* Actual application entrypoints with an independent branch and a failed
 * optional dependency chain. All bounds below are local fixture choices. */
struct isolated_peer { struct fixture *f; unsigned id; bool live, fail_stop, fail_event; unsigned calls; };
static int iso_start(void *p) { struct isolated_peer *a=p; a->live=true; return 0; }
static int iso_stop(void *p) {
    struct isolated_peer *a=p; a->f->log[a->f->used++]=a->id;
    if (a->fail_stop) return 1;
    a->live=false; return 0;
}
static int iso_event(void *p,const struct zarc_native_observation *o) {
    struct isolated_peer *a=p;
    assert(a->live); ++a->calls;
    if (a->fail_event) { a->f->clock+=11; return 1; }
    return zarc_native_access(&a->f->rt,a->id,(uint8_t)(a->id-1),(uint32_t)o->value)!=ZARC_OK;
}
static int iso_resource(void *p,uint8_t id,uint32_t value) {
    (void)id; ((struct fixture*)p)->value=value; return 0;
}
static struct zarc_native_descriptor iso_descriptor(struct isolated_peer *a,const char *name,bool mandatory) {
    struct zarc_native_descriptor d={.id=a->id,.abi=1,.deadline_ms=10,.resources=(uint16_t)(1u<<(a->id-1)),
        .mandatory=mandatory,.context=a,.start=iso_start,.stop=iso_stop,.pause=change,.resume=change,.event=iso_event};
    strcpy(d.producer,name); return d;
}
static void test_optional_isolation(bool cleanup_fails) {
    struct fixture f={0};
    struct isolated_peer a={.f=&f,.id=1},b={.f=&f,.id=2,.fail_event=true},
        c={.f=&f,.id=3,.fail_stop=cleanup_fails},d={.f=&f,.id=4};
    struct zarc_native_descriptor one=iso_descriptor(&a,"source",true),two=iso_descriptor(&b,"optional",false),
        three=iso_descriptor(&c,"dependent",false),four=iso_descriptor(&d,"independent",true);
    two.dependency_count=1; two.dependencies[0]=1;
    three.dependency_count=1; three.dependencies[0]=2;
    assert(zarc_native_init(&f.rt,4,15,&f,clock_ms,iso_resource)==ZARC_OK);
    assert(zarc_native_register(&f.rt,&three)==ZARC_OK && zarc_native_register(&f.rt,&two)==ZARC_OK);
    assert(zarc_native_register(&f.rt,&four)==ZARC_OK && zarc_native_register(&f.rt,&one)==ZARC_OK);
    assert(zarc_native_route_add(&f.rt,1,2,0)==ZARC_OK && zarc_native_route_add(&f.rt,1,4,0)==ZARC_OK);
    assert(zarc_native_compose(&f.rt)==ZARC_OK && zarc_native_start(&f.rt)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.producer="source"};
    uint8_t wire[72]; size_t n; f.clock=10;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE);
    assert(f.rt.running && !f.rt.faulted && zarc_ready(&f.rt.logical));
    assert(f.rt.timing.misses==1 && a.live && d.live && b.calls==1);
    assert(f.log[0]==3 && f.used==(cleanup_fails?1u:2u));
    assert(b.live==cleanup_fails && c.live==cleanup_fails);
    if (!cleanup_fails) assert(f.log[1]==2);
    enum zarc_state state;
    assert(zarc_native_discover(&f.rt,2,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&f.rt,3,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&f.rt,4,1,&state)==ZARC_OK && state==ZARC_READY);
    assert(zarc_native_access(&f.rt,2,1,1)==ZARC_DENIED);
    assert(zarc_native_resume(&f.rt,2)==ZARC_INVALID);
    o.generation=2; o.tick=f.clock;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,4,0,wire,n)==ZARC_OK && d.calls==1 && f.value==42);
    if (cleanup_fails) {
        assert(zarc_native_stop(&f.rt)==ZARC_UNAVAILABLE);
        assert(b.live && c.live && a.live && !d.live);
        assert(zarc_native_start(&f.rt)==ZARC_CONFLICT);
        c.fail_stop=false;
    }
    assert(zarc_native_stop(&f.rt)==ZARC_OK && f.rt.epoch==2 && !f.rt.started);
    assert(!a.live && !b.live && !c.live && !d.live);
    b.fail_event=false;
    assert(zarc_native_start(&f.rt)==ZARC_OK);
    assert(zarc_native_dispatch(&f.rt,1,4,0,wire,n)==ZARC_UNKNOWN);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
}
struct timed_peer { struct fixture *f; unsigned id; uint32_t delay[4], event_delay; bool live; };
static int timed_start(void *p) {
    struct timed_peer *a=p; a->live=true; a->f->clock+=a->delay[ZARC_NATIVE_START]; return 0;
}
static int timed_stop(void *p) {
    struct timed_peer *a=p; a->live=false; a->f->clock+=a->delay[ZARC_NATIVE_STOP]; return 0;
}
static int timed_pause(void *p) {
    struct timed_peer *a=p; a->f->clock+=a->delay[ZARC_NATIVE_PAUSE]; return 0;
}
static int timed_resume(void *p) {
    struct timed_peer *a=p; a->f->clock+=a->delay[ZARC_NATIVE_RESUME]; return 0;
}
static int timed_event(void *p,const struct zarc_native_observation *o) {
    struct timed_peer *a=p; (void)o; a->f->clock+=a->event_delay; return !a->live;
}
static void test_lifecycle_budgets(void) {
    struct fixture f={0};
    struct timed_peer a={.f=&f,.id=1},b={.f=&f,.id=2,.delay={11,0,0,0}};
    struct zarc_native_descriptor one={.id=1,.abi=1,.deadline_ms=10,.producer="source",.resources=1,.mandatory=true,
        .context=&a,.start=timed_start,.stop=timed_stop,.pause=timed_pause,.resume=timed_resume,.event=timed_event};
    struct zarc_native_descriptor two=one;
    two.id=2; two.resources=2; two.context=&b; strcpy(two.producer,"sink");
    two.dependency_count=1; two.dependencies[0]=1;
    assert(zarc_native_init(&f.rt,2,3,&f,clock_ms,iso_resource)==ZARC_OK);
    assert(zarc_native_register(&f.rt,&two)==ZARC_OK && zarc_native_register(&f.rt,&one)==ZARC_OK);
    assert(zarc_native_route_add(&f.rt,1,2,0)==ZARC_OK && zarc_native_compose(&f.rt)==ZARC_OK);
    /* Explicit fixture values only; not an approved product transition budget. */
    struct zarc_native_lifecycle_budget policy[]={{1,10,10,10,10},{2,10,10,10,10}};
    struct zarc_native_transition_report report={.count=7};
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,1,&report)==ZARC_INVALID && report.count==7);
    policy[1].id=1;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_INVALID && !a.live && !b.live);
    policy[1].id=2; policy[1].start_ms=0;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_INVALID && report.count==7);
    policy[1].start_ms=10;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_UNAVAILABLE);
    assert(report.count==4 && report.samples[0].id==1 && report.samples[0].deadline_met);
    assert(report.samples[1].id==2 && report.samples[1].kind==ZARC_NATIVE_START && report.samples[1].clock_valid &&
        !report.samples[1].deadline_met && report.samples[1].callback_result==0 &&
        report.samples[1].complete_ms-report.samples[1].release_ms==11);
    assert(report.samples[2].id==2 && report.samples[2].kind==ZARC_NATIVE_STOP && report.samples[3].id==1);
    assert(!a.live && !b.live && f.rt.faulted && !f.rt.started);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_STOP,0,policy,2,&report)==ZARC_OK);
    b.delay[ZARC_NATIVE_START]=10;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_OK && report.count==2);
    assert(report.samples[1].deadline_met && report.samples[1].complete_ms-report.samples[1].release_ms==10);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_PAUSE,1,policy,2,&report)==ZARC_CONFLICT && report.count==0);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_PAUSE,2,policy,2,&report)==ZARC_OK && report.count==1);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_RESUME,2,policy,2,&report)==ZARC_OK && report.count==1);
    b.delay[ZARC_NATIVE_STOP]=11;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_STOP,0,policy,2,&report)==ZARC_UNAVAILABLE);
    assert(report.count==1 && report.samples[0].id==2 && !report.samples[0].deadline_met && a.live);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_CONFLICT);
    b.delay[ZARC_NATIVE_STOP]=0;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_STOP,0,policy,2,&report)==ZARC_OK && report.count==2 && !a.live && !b.live);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_OK);
    struct zarc_native_observation o={.version=1,.epoch=f.rt.epoch,.generation=1,.tick=f.clock,.value=42,.producer="source"};
    uint8_t wire[72]; size_t n;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    b.event_delay=11;
    assert(zarc_native_dispatch_timed(&f.rt,1,2,0,wire,n,policy,2,&report)==ZARC_UNAVAILABLE);
    assert(f.rt.timing.misses==1 && report.count==2 && report.samples[0].id==2 && report.samples[1].id==1);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_STOP,0,policy,2,&report)==ZARC_OK);
    /* Clock rollover during callback is invalid, not a short successful sample. */
    f.clock=UINT32_MAX-1; a.delay[ZARC_NATIVE_START]=3;
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_START,0,policy,2,&report)==ZARC_UNAVAILABLE);
    assert(report.count==2 && !report.samples[0].clock_valid && !report.samples[0].deadline_met);
    assert(zarc_native_transition(&f.rt,ZARC_NATIVE_STOP,0,policy,2,&report)==ZARC_OK);
}
int main(void) {
    test_lifecycle_budgets();
    test_optional_isolation(false);
    test_optional_isolation(true);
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
    return 0;
}
