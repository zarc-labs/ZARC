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
int zarc_native_queue_test(void);
#ifdef ZARC_TEARDOWN_INTEGRATED
int zarc_native_teardown_test(void);
#endif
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
#ifdef ZARC_TEARDOWN_INTEGRATED
    if (zarc_native_teardown_test()) return 1;
#endif
    return zarc_native_queue_test();
}
