/* SPDX-License-Identifier: MIT */
#include "zarc/native_app.h"
#include <assert.h>
#include <string.h>
struct fixture;
struct service { struct fixture *f; unsigned id; uint32_t startup; bool bad_start,bad_stop,bad_event; };
struct fixture { struct zarc_native_app rt; uint32_t now; unsigned log[64],used; struct service services[4]; };
static uint32_t now(void *p) { return ((struct fixture *)p)->now; }
static int broker(void *p,uint8_t resource,uint32_t value) { (void)p; (void)resource; (void)value; return 0; }
static int start(void *p) { struct service *s=p; s->f->log[s->f->used++]=s->id; s->f->now+=s->startup; return s->bad_start; }
static int stop(void *p) { struct service *s=p; s->f->log[s->f->used++]=10+s->id; return s->bad_stop; }
static int change(void *p) { (void)p; return 0; }
static int event(void *p,const struct zarc_native_observation *o) { struct service *s=p; (void)o; return s->bad_event; }
static struct zarc_native_start_limit limits[]={{4,10},{2,10},{1,10},{3,10}};
static void setup(struct fixture *f) {
    memset(f,0,sizeof *f);
    assert(zarc_native_init(&f->rt,4,15,f,now,broker)==ZARC_OK);
    /* Register reverse order: 2 depends on 1, 3 depends on 2, 4 independent. */
    for (unsigned i=4;i>0;--i) {
        struct service *s=&f->services[i-1]; s->id=i; s->f=f;
        struct zarc_native_descriptor d={.id=i,.abi=1,.deadline_ms=10,.resources=(uint16_t)(1u<<(i-1)),.mandatory=true,
            .context=s,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
        d.producer[0]=(char)('a'+i-1);
        if(i==2 || i==3) { d.dependency_count=1; d.dependencies[0]=i-1; }
        assert(zarc_native_register(&f->rt,&d)==ZARC_OK);
    }
    assert(zarc_native_route_add(&f->rt,1,2,0)==ZARC_OK);
    assert(zarc_native_route_add(&f->rt,4,4,3)==ZARC_OK);
    assert(zarc_native_compose(&f->rt)==ZARC_OK);
}
static enum zarc_result dispatch(struct fixture *f,unsigned source,unsigned destination,unsigned resource,uint32_t generation) {
    struct zarc_native_observation o={.version=1,.epoch=f->rt.epoch,.generation=generation,.tick=f->now,.value=42,.quality=1};
    o.producer[0]=(char)('a'+source-1); uint8_t bytes[72]; size_t size=0;
    assert(zarc_native_observation_encode(&o,bytes,sizeof bytes,&size)==ZARC_OK);
    return zarc_native_dispatch_isolated(&f->rt,source,destination,(uint8_t)resource,bytes,size);
}
static void state(struct fixture *f,uint32_t id,enum zarc_state expected) {
    enum zarc_state actual; assert(zarc_native_discover(&f->rt,id,1,&actual)==ZARC_OK && actual==expected);
}
int main(void) {
    struct fixture f; struct zarc_native_start_report report={0};
    setup(&f);
    struct zarc_native_start_limit invalid[]={{1,10},{2,10},{2,10},{4,10}};
    assert(zarc_native_start_bounded(&f.rt,invalid,4,&report)==ZARC_INVALID && f.used==0);
    assert(zarc_native_start_bounded(&f.rt,limits,3,&report)==ZARC_INVALID && f.used==0);
    f.services[1].startup=11;
    assert(zarc_native_start_bounded(&f.rt,limits,4,&report)==ZARC_UNAVAILABLE);
    assert(report.count==2 && report.samples[1].id==2 && report.samples[1].result==ZARC_EXPIRED);
    assert(report.samples[1].complete_ms-report.samples[1].release_ms==11);
    assert(f.used==4 && f.log[0]==1 && f.log[1]==2 && f.log[2]==12 && f.log[3]==11);
    assert(!f.rt.running && !f.rt.started && f.rt.faulted);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
    f.services[1].startup=10; f.used=0;
    assert(zarc_native_start_bounded(&f.rt,limits,4,&report)==ZARC_OK && report.count==4);
    assert(report.samples[1].result==ZARC_OK && report.samples[1].complete_ms-report.samples[1].release_ms==10);
    assert(f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==4);
    /* Failed sink and its dependent stop; provider and independent service remain live. */
    f.services[1].bad_event=true;
    assert(dispatch(&f,1,2,0,1)==ZARC_UNAVAILABLE);
    assert(f.rt.running && !f.rt.faulted && !zarc_ready(&f.rt.logical));
    state(&f,1,ZARC_READY); state(&f,2,ZARC_FAULT); state(&f,3,ZARC_FAULT); state(&f,4,ZARC_READY);
    assert(f.log[4]==13 && f.log[5]==12);
    assert(zarc_native_access(&f.rt,2,1,42)==ZARC_DENIED);
    assert(zarc_native_resume(&f.rt,2)==ZARC_INVALID);
    assert(dispatch(&f,4,4,3,1)==ZARC_OK);
    assert(zarc_native_stop(&f.rt)==ZARC_OK && f.log[6]==14 && f.log[7]==11);
    f.services[1].bad_event=false;
    assert(zarc_native_start_bounded(&f.rt,limits,4,&report)==ZARC_OK);
    assert(dispatch(&f,1,2,0,1)==ZARC_OK);
    /* A failed dependent stop retains both dependent and provider; retry safe. */
    f.services[2].bad_stop=true; f.used=0;
    assert(zarc_native_stop(&f.rt)==ZARC_UNAVAILABLE && f.rt.faulted);
    assert(f.used==2 && f.log[0]==14 && f.log[1]==13);
    assert(f.rt.started!=0 && zarc_native_start(&f.rt)==ZARC_CONFLICT);
    assert(zarc_native_access(&f.rt,1,0,0)==ZARC_UNAVAILABLE);
    f.services[2].bad_stop=false;
    assert(zarc_native_stop(&f.rt)==ZARC_OK && !f.rt.started);
    assert(f.used==5 && f.log[2]==13 && f.log[3]==12 && f.log[4]==11);
    /* Clock rollover in start is refused and no ready state is published. */
    setup(&f); f.now=UINT32_MAX-1; f.services[0].startup=2;
    assert(zarc_native_start_bounded(&f.rt,limits,4,&report)==ZARC_UNAVAILABLE);
    assert(report.count==1 && report.samples[0].result==ZARC_INVALID && !f.rt.started);
    assert(zarc_native_stop(&f.rt)==ZARC_OK);
    /* A failed startup cleanup blocks all access until explicit retry. */
    setup(&f); f.services[1].bad_start=true; f.services[1].bad_stop=true;
    assert(zarc_native_start_bounded(&f.rt,limits,4,&report)==ZARC_UNAVAILABLE);
    assert(f.rt.faulted && f.rt.started && f.used==3 && f.log[2]==12);
    f.services[1].bad_stop=false;
    assert(zarc_native_stop(&f.rt)==ZARC_OK && f.log[3]==12 && f.log[4]==11);
    return 0;
}
