/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include <assert.h>
#include <string.h>
struct fixture { struct zarc_native_app rt; uint32_t clock,value; unsigned log[64],used; bool slow, backwards, callback_fail; };
struct app { struct fixture *f; unsigned id; bool bad; };
static int start(void *p) { struct app *a=p; a->f->log[a->f->used++]=a->id; return a->bad; }
static int stop(void *p) { struct app *a=p; a->f->log[a->f->used++]=10+a->id; return 0; }
static bool refuse_stop;
static int controlled_stop(void *p) {
    struct app *a=p;
    if (a->id==2 && refuse_stop) return 1;
    return stop(p);
}
static int change(void *p) { (void)p; return 0; }
static uint32_t clock_ms(void *p) { return ((struct fixture*)p)->clock; }
static int resource(void *p,uint8_t id,uint32_t value) {
    if (id!=1 && id!=3) return 1;
    ((struct fixture*)p)->value=value; return 0;
}
static int event(void *p,const struct zarc_native_observation *o) {
    struct app *a=p;
    if (a->f->slow) a->f->clock+=11;
    if (a->f->backwards) --a->f->clock;
    if (a->f->callback_fail) return 1;
    assert(zarc_native_access(&a->f->rt,1,0,9)==ZARC_DENIED);
    return zarc_native_access(&a->f->rt,a->id,a->id==4?3:1,(uint32_t)o->value)!=ZARC_OK;
}
static struct zarc_native_descriptor descriptor(struct app *a,const char *name,uint16_t mask,bool required) {
    struct zarc_native_descriptor d={.id=a->id,.abi=1,.deadline_ms=10,.resources=mask,.mandatory=required,
        .context=a,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    strcpy(d.producer,name); return d;
}
int main(void) {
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
    struct zarc_native_observation o={.version=1,.epoch=1,.generation=1,.tick=10,.value=42,.quality=1,.producer="source"};
    uint8_t wire[72]; size_t n=0; f.clock=10;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    for (uint32_t quality=0;quality<=2;quality+=2) {
        o.quality=quality;
        assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
        assert(zarc_native_dispatch(&f.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE && !f.rt.delivered && f.value==0);
    }
    o.quality=1;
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

    // Refused teardown leaves the dependent's prerequisite intact, and
    // independent services are cleaned up. A retry completes in order.
    struct fixture retry={0};
    struct app ra={&retry,1,false},rb={&retry,2,false},rc={&retry,3,false};
    one=descriptor(&ra,"provider",1,true); two=descriptor(&rb,"dependent",2,true);
    three=descriptor(&rc,"independent",4,false);
    two.dependency_count=1; two.dependencies[0]=1; two.stop=controlled_stop;
    assert(zarc_native_init(&retry.rt,3,7,&retry,clock_ms,resource)==ZARC_OK);
    assert(zarc_native_register(&retry.rt,&one)==ZARC_OK);
    assert(zarc_native_register(&retry.rt,&two)==ZARC_OK);
    assert(zarc_native_register(&retry.rt,&three)==ZARC_OK);
    assert(zarc_native_compose(&retry.rt)==ZARC_OK && zarc_native_start(&retry.rt)==ZARC_OK);
    refuse_stop=true;
    assert(zarc_native_stop(&retry.rt)==ZARC_UNAVAILABLE && retry.rt.faulted);
    assert(retry.rt.started==3 && retry.used==4 && retry.log[3]==13);
    assert(zarc_native_access(&retry.rt,2,1,7)==ZARC_UNAVAILABLE);
    assert(zarc_native_start(&retry.rt)==ZARC_CONFLICT);
    refuse_stop=false;
    assert(zarc_native_stop(&retry.rt)==ZARC_OK && !retry.rt.started && !retry.rt.faulted);
    assert(retry.log[4]==12 && retry.log[5]==11);
    // The failed-start rollback uses the same cleanup ordering.
    rb.bad=true; refuse_stop=true;
    assert(zarc_native_start(&retry.rt)==ZARC_UNAVAILABLE && retry.rt.faulted);
    assert(retry.rt.started==3);
    refuse_stop=false; rb.bad=false;
    assert(zarc_native_stop(&retry.rt)==ZARC_OK && !retry.rt.started);
    assert(zarc_native_start(&retry.rt)==ZARC_OK && zarc_native_stop(&retry.rt)==ZARC_OK);

    // An optional-only failure invalidates its dependent closure, but leaves
    // independent mandatory functions running. No automatic retry of effects.
    struct fixture isolated={0};
    struct app ia={&isolated,1,false},ib={&isolated,2,false},ic={&isolated,3,false},id={&isolated,4,false};
    one=descriptor(&ia,"source",1,true); two=descriptor(&ib,"optional",2,false);
    three=descriptor(&ic,"dependent",4,false);
    struct zarc_native_descriptor four=descriptor(&id,"independent",8,true);
    two.dependency_count=1; two.dependencies[0]=1;
    three.dependency_count=1; three.dependencies[0]=2;
    assert(zarc_native_init(&isolated.rt,4,15,&isolated,clock_ms,resource)==ZARC_OK);
    assert(zarc_native_register(&isolated.rt,&three)==ZARC_OK);
    assert(zarc_native_register(&isolated.rt,&one)==ZARC_OK);
    assert(zarc_native_register(&isolated.rt,&four)==ZARC_OK);
    assert(zarc_native_register(&isolated.rt,&two)==ZARC_OK);
    assert(zarc_native_route_add(&isolated.rt,1,2,0)==ZARC_OK);
    assert(zarc_native_route_add(&isolated.rt,1,4,0)==ZARC_OK);
    assert(zarc_native_compose(&isolated.rt)==ZARC_OK && zarc_native_start(&isolated.rt)==ZARC_OK);
    isolated.clock=30; isolated.slow=true;
    o=(struct zarc_native_observation){.version=1,.epoch=isolated.rt.epoch,.generation=1,.tick=30,.value=42,.quality=1,.producer="source"};
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&isolated.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE);
    assert(isolated.rt.running && !isolated.rt.faulted && zarc_ready(&isolated.rt.logical));
    assert(zarc_native_discover(&isolated.rt,2,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&isolated.rt,3,1,&state)==ZARC_OK && state==ZARC_FAULT);
    assert(zarc_native_discover(&isolated.rt,4,1,&state)==ZARC_OK && state==ZARC_READY);
    assert(isolated.log[4]==13 && isolated.log[5]==12);
    assert(zarc_native_resume(&isolated.rt,2)!=ZARC_OK);
    assert(zarc_native_pause(&isolated.rt,4)==ZARC_OK && zarc_native_resume(&isolated.rt,4)==ZARC_OK);
    isolated.slow=false;
    o.generation=2; o.tick=isolated.clock; o.value=77;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&isolated.rt,1,4,0,wire,n)==ZARC_OK && isolated.value==77);
    assert(zarc_native_stop(&isolated.rt)==ZARC_OK);
    assert(zarc_native_start(&isolated.rt)==ZARC_OK);
    isolated.clock=45; isolated.callback_fail=true;
    o.epoch=isolated.rt.epoch; o.generation=1; o.tick=45;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    assert(zarc_native_dispatch(&isolated.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE);
    assert(isolated.rt.running && !isolated.rt.faulted && zarc_ready(&isolated.rt.logical));
    assert(zarc_native_stop(&isolated.rt)==ZARC_OK);
    isolated.callback_fail=false;
    assert(zarc_native_start(&isolated.rt)==ZARC_OK);
    // Clock regression while the handler runs is a shared-clock failure,
    // not a valid timing sample. It cannot be hidden as optional isolation.
    isolated.clock=50; isolated.backwards=true;
    o.epoch=isolated.rt.epoch; o.tick=45;
    assert(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    const uint32_t samples=isolated.rt.timing.samples;
    assert(zarc_native_dispatch(&isolated.rt,1,2,0,wire,n)==ZARC_UNAVAILABLE && isolated.rt.faulted);
    assert(isolated.rt.timing.samples==samples);
    assert(zarc_native_stop(&isolated.rt)==ZARC_OK);
    return 0;
}
