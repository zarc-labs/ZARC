/* SPDX-License-Identifier: MIT */
#include "zarc/execution_c.h"
#include <assert.h>
#include <stdlib.h>
struct peer { uint64_t time; uint32_t value; int live; };
static int config(void *p,uint32_t id,uint64_t resource) { (void)p; return !(id && resource); }
static int init(void *p) { ((struct peer *)p)->live=1; return 0; }
static int receive(void *p,const struct zarc_exec_message *m) {
    struct peer *a=p; if (!a->live || a->time!=m->time) return 1;
    a->value=m->value; return 0;
}
static int step(void *p,uint64_t t) {
    struct peer *a=p; if (!a->live || t<=a->time) return 1; a->time=t; return 0;
}
static int reset(void *p) { struct peer *a=p; a->time=0; a->value=0; return 0; }
static int stop(void *p) { ((struct peer *)p)->live=0; return reset(p); }
int main(void) {
    struct zarc_exec_limits limits={2,4,3,0,1};
    size_t align=zarc_exec_alignment(), size=zarc_exec_size();
    void *storage=aligned_alloc(align,((size+align-1)/align)*align);
    assert(storage);
    assert(!zarc_exec_create(storage,size-1,&limits));
    zarc_exec *e=zarc_exec_create(storage,size,&limits); assert(e);
    assert(zarc_exec_set_policy(e,0,1,0)==ZARC_EXEC_INVALID);
    assert(zarc_exec_set_policy(e,7,1,0)==ZARC_EXEC_OK);
    struct peer a={0},b={0};
    struct zarc_exec_callbacks c={ZARC_EXEC_ABI,ZARC_EXEC_CAP_ABSOLUTE_STEP,&a,config,init,receive,step,reset,stop};
    assert(zarc_exec_register(e,1,1,&c,0,0,0)==ZARC_EXEC_UNAVAILABLE);
    c.capabilities|=ZARC_EXEC_CAP_RESET|ZARC_EXEC_CAP_MESSAGE;
    assert(zarc_exec_register(e,1,1,&c,0,0,0)==ZARC_EXEC_OK);
    c.context=&b; uint32_t dep=1;
    assert(zarc_exec_register(e,2,2,&c,&dep,1,1)==ZARC_EXEC_OK);
    struct zarc_exec_provider_info info;
    assert(zarc_exec_discover(e,2,&info)==ZARC_EXEC_OK && !info.available && info.queue_limit==1);
    assert(zarc_exec_allow_route(e,1,2,1)==ZARC_EXEC_OK);
    assert(zarc_exec_start(e)==ZARC_EXEC_OK && a.live && b.live);
    assert(zarc_exec_discover(e,2,&info)==ZARC_EXEC_OK && info.available && info.capabilities==7);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_CONFLICT);
    struct zarc_exec_message m={10,1,1,1,2,42}; uint8_t wire[ZARC_EXEC_WIRE_SIZE];
    assert(zarc_exec_encode(&m,wire,sizeof wire)==ZARC_EXEC_OK);
    assert(zarc_exec_submit_wire(e,2,2,wire,sizeof wire)==ZARC_EXEC_DENIED);
    assert(zarc_exec_submit_wire(e,1,1,wire,sizeof wire)==ZARC_EXEC_OK);
    assert(zarc_exec_seal(e,1,1,10)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,10)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_seal(e,2,1,10)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,10)==ZARC_EXEC_OK && b.value==42);
    struct zarc_exec_progress progress;
    assert(zarc_exec_progress_read(e,&progress)==ZARC_EXEC_OK && !progress.callback_active && !progress.callback_overdue);
    struct zarc_exec_health h;
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.time==10 && h.grants==1 && h.state==1);
    struct zarc_exec_callback_sample sample;
    assert(zarc_exec_callback_sample_read(e,2,&sample)==ZARC_EXEC_OK && sample.kind==ZARC_EXEC_RECEIVE &&
        sample.epoch==1 && sample.logical_time==10 && sample.end_ns>=sample.start_ns && sample.handler_ok && !sample.overdue);
    struct zarc_exec_message pending={20,2,1,1,2,99};
    assert(zarc_exec_submit(e,1,1,&pending)==ZARC_EXEC_OK);
    struct zarc_exec_queue_usage queue;
    assert(zarc_exec_queue_usage_read(e,1,&queue)==ZARC_EXEC_OK && queue.pending==1 && queue.high_water==1);
    assert(zarc_exec_cancel(e,1,2,2)==ZARC_EXEC_INVALID);
    assert(zarc_exec_cancel(e,1,1,2)==ZARC_EXEC_OK && zarc_exec_submit(e,1,1,&pending)==ZARC_EXEC_INVALID);
    assert(zarc_exec_queue_usage_read(e,1,&queue)==ZARC_EXEC_OK && !queue.pending && queue.cancelled==1);
    pending.sequence=3; assert(zarc_exec_submit(e,1,1,&pending)==ZARC_EXEC_OK);
    assert(zarc_exec_seal(e,1,1,20)==ZARC_EXEC_OK && zarc_exec_cancel(e,1,1,3)==ZARC_EXEC_CONFLICT);
    assert(zarc_exec_reset(e)==ZARC_EXEC_OK);
    assert(zarc_exec_queue_usage_read(e,1,&queue)==ZARC_EXEC_OK && !queue.pending && queue.cancelled==2);
    assert(zarc_exec_submit(e,1,1,&m)==ZARC_EXEC_INVALID);
    assert(zarc_exec_shutdown(e)==ZARC_EXEC_OK && !a.live && !b.live);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_OK); free(storage); return 0;
}
