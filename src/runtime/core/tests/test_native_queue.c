/* SPDX-License-Identifier: MIT */
#include "zarc/native_queue.h"
#include <assert.h>
#include <string.h>
struct fixture;
struct service { struct fixture *f; unsigned id; };
struct fixture { struct zarc_native_app runtime; struct zarc_native_queue queue; struct service services[3];
    uint32_t now; unsigned order[64],used; uint32_t writes; };
static uint32_t clock_ms(void *p) { return ((struct fixture *)p)->now; }
static int broker(void *p,uint8_t resource,uint32_t value) {
    struct fixture *f=p; (void)resource; (void)value; ++f->writes; return 0;
}
static int lifecycle(void *p) { (void)p; return 0; }
static int event(void *p,const struct zarc_native_observation *o) {
    struct service *s=p; assert(o->quality==1); s->f->order[s->f->used++]=s->id;
    return zarc_native_access(&s->f->runtime,s->id,(uint8_t)(s->id-1),(uint32_t)o->value)!=ZARC_OK;
}
static struct zarc_native_queue_limit limits[]={{1,2,0,2},{1,3,0,1},{3,3,2,1}};
static void setup(struct fixture *f) {
    memset(f,0,sizeof *f); f->now=100;
    assert(zarc_native_init(&f->runtime,3,7,f,clock_ms,broker)==ZARC_OK);
    for (unsigned i=1;i<=3;++i) {
        f->services[i-1]=(struct service){f,i};
        struct zarc_native_descriptor d={.id=i,.abi=1,.deadline_ms=10,.resources=(uint16_t)(1u<<(i-1)),.mandatory=true,
            .context=&f->services[i-1],.start=lifecycle,.stop=lifecycle,.pause=lifecycle,.resume=lifecycle,.event=event};
        d.producer[0]=(char)('a'+i-1);
        assert(zarc_native_register(&f->runtime,&d)==ZARC_OK);
    }
    assert(zarc_native_route_add(&f->runtime,3,3,2)==ZARC_OK);
    assert(zarc_native_route_add(&f->runtime,1,3,0)==ZARC_OK);
    assert(zarc_native_route_add(&f->runtime,1,2,0)==ZARC_OK);
    assert(zarc_native_compose(&f->runtime)==ZARC_OK);
    assert(zarc_native_queue_init(&f->queue,&f->runtime,3,limits,3)==ZARC_FULL);
    assert(zarc_native_queue_init(&f->queue,&f->runtime,4,limits,2)==ZARC_INVALID);
    assert(zarc_native_queue_init(&f->queue,&f->runtime,4,limits,3)==ZARC_OK);
    assert(zarc_native_start(&f->runtime)==ZARC_OK);
}
static enum zarc_result send(struct fixture *f,uint32_t source,uint32_t destination,uint8_t resource,
                             uint32_t generation,uint32_t tick,uint32_t quality,bool snapshot,bool wrong_peer) {
    struct zarc_native_observation o={.version=1,.epoch=f->runtime.epoch,.generation=generation,.tick=tick,.value=42,.quality=quality};
    o.producer[0]=wrong_peer?'x':(char)('a'+source-1); uint8_t bytes[72]; size_t size=0;
    assert(zarc_native_observation_encode(&o,bytes,sizeof bytes,&size)==ZARC_OK);
    return snapshot?zarc_native_queue_snapshot(&f->queue,source,destination,resource,bytes,size):
        zarc_native_queue_submit(&f->queue,source,destination,resource,bytes,size);
}
static enum zarc_result submit(struct fixture *f,uint32_t source,uint32_t destination,uint8_t resource,uint32_t generation,uint32_t tick) {
    return send(f,source,destination,resource,generation,tick,1,false,false);
}
static enum zarc_result snapshot(struct fixture *f,uint32_t source,uint32_t destination,uint8_t resource,uint32_t generation) {
    return send(f,source,destination,resource,generation,f->now,1,true,false);
}
int main(void) {
    struct fixture f; setup(&f); struct zarc_native_observation out={.value=-99};
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_UNAVAILABLE && out.value==-99);
    assert(submit(&f,1,2,0,1,100)==ZARC_UNKNOWN && f.writes==0);
    assert(snapshot(&f,1,2,0,1)==ZARC_UNKNOWN);
    assert(snapshot(&f,1,2,0,2)==ZARC_OK && snapshot(&f,1,3,0,2)==ZARC_OK && snapshot(&f,3,3,2,1)==ZARC_OK);
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_OK && out.generation==2 && out.quality==1);
    assert(send(&f,1,2,0,3,100,1,false,true)==ZARC_DENIED && f.queue.count==0);
    /* Both same-source consumers retain independent generation state; reserved
     * capacity allows the independent producer through while bulk route is full. */
    assert(submit(&f,3,3,2,2,100)==ZARC_OK);
    assert(submit(&f,1,3,0,3,100)==ZARC_OK);
    assert(submit(&f,1,2,0,3,100)==ZARC_OK);
    assert(submit(&f,1,2,0,4,100)==ZARC_OK && f.queue.high_water==4);
    assert(zarc_native_queue_dispatch(&f.queue)==ZARC_OK && f.order[3]==2);
    assert(f.queue.sample_valid && f.queue.last_sample.source==1 && f.queue.last_sample.destination==2 &&
        f.queue.last_sample.release_ms==100 && f.queue.last_sample.complete_ms==100 && f.queue.last_sample.deadline_ms==10);
    assert(zarc_native_queue_dispatch(&f.queue)==ZARC_OK && f.order[4]==3);
    assert(zarc_native_queue_dispatch(&f.queue)==ZARC_OK && f.order[5]==2);
    assert(zarc_native_queue_dispatch(&f.queue)==ZARC_OK && f.order[6]==3 && f.queue.count==0);
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_OK && out.generation==4);
    assert(zarc_native_queue_observe(&f.queue,1,3,0,&out)==ZARC_OK && out.generation==3);
    assert(submit(&f,1,2,0,5,100)==ZARC_OK && submit(&f,1,2,0,6,100)==ZARC_OK);
    assert(submit(&f,1,2,0,7,100)==ZARC_FULL && f.queue.dropped==1 && f.queue.canceled==2);
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_UNAVAILABLE);
    assert(zarc_native_queue_observe(&f.queue,1,3,0,&out)==ZARC_OK);
    assert(snapshot(&f,1,2,0,7)==ZARC_UNKNOWN && snapshot(&f,1,2,0,8)==ZARC_OK);
    /* Unavailable quality is never delivered; replay or gap needs a newer snapshot. */
    uint32_t writes=f.writes;
    assert(send(&f,1,2,0,9,100,0,false,false)==ZARC_UNAVAILABLE && f.writes==writes);
    assert(snapshot(&f,1,2,0,10)==ZARC_OK);
    assert(submit(&f,1,2,0,12,100)==ZARC_UNKNOWN && snapshot(&f,1,2,0,12)==ZARC_UNKNOWN);
    assert(snapshot(&f,1,2,0,13)==ZARC_OK);
    assert(submit(&f,1,2,0,14,100)==ZARC_OK);
    f.now=111; writes=f.writes;
    assert(zarc_native_queue_dispatch(&f.queue)==ZARC_EXPIRED && f.writes==writes && f.queue.expired==1);
    assert(snapshot(&f,1,2,0,15)==ZARC_OK);
    assert(submit(&f,1,2,0,16,111)==ZARC_OK);
    assert(zarc_native_queue_cancel(&f.queue)==ZARC_OK && f.queue.count==0 && f.queue.canceled==3);
    assert(zarc_native_pause(&f.runtime,2)==ZARC_OK && zarc_native_resume(&f.runtime,2)==ZARC_OK);
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_UNAVAILABLE);
    assert(snapshot(&f,1,2,0,17)==ZARC_OK);
    /* Clock regression invalidates all observations until clean epoch reset. */
    f.now=110;
    assert(zarc_native_queue_observe(&f.queue,1,2,0,&out)==ZARC_UNAVAILABLE && f.queue.clock_fault);
    assert(snapshot(&f,1,2,0,18)==ZARC_UNAVAILABLE);
    assert(zarc_native_queue_reset(&f.queue)==ZARC_CONFLICT);
    assert(zarc_native_stop(&f.runtime)==ZARC_OK && zarc_native_queue_reset(&f.queue)==ZARC_OK);
    assert(f.queue.epoch==2 && !f.queue.clock_fault && f.queue.high_water==4 && f.queue.dropped==1);
    assert(zarc_native_start(&f.runtime)==ZARC_OK && snapshot(&f,1,2,0,1)==ZARC_OK);
    assert(zarc_native_queue_cancel(&f.queue)==ZARC_OK && zarc_native_stop(&f.runtime)==ZARC_OK);
    return 0;
}
