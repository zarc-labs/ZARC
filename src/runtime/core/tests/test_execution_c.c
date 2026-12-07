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
/* Optional callbacks must reflect the declared provider capability, not a stub. */
static void test_optional_callbacks(void) {
    struct zarc_exec_limits limits={2,2,3,0,1};
    size_t align=zarc_exec_alignment(), size=zarc_exec_size();
    void *storage=aligned_alloc(align,((size+align-1)/align)*align);
    assert(storage);
    zarc_exec *e=zarc_exec_create(storage,size,&limits); assert(e);
    struct peer a={0},b={0};
    struct zarc_exec_callbacks c={ZARC_EXEC_ABI,ZARC_EXEC_CAP_ABSOLUTE_STEP,&a,config,init,0,step,0,stop};
    /* Strict default still refuses incomplete capability, without consuming a slot. */
    assert(zarc_exec_register(e,1,1,&c,0,0,0)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_set_policy(e,ZARC_EXEC_CAP_ABSOLUTE_STEP,1,1)==ZARC_EXEC_OK);
    struct zarc_exec_callbacks invalid=c;
    invalid.capabilities|=ZARC_EXEC_CAP_RESET;
    assert(zarc_exec_register(e,1,1,&invalid,0,0,1)==ZARC_EXEC_INVALID);
    invalid=c; invalid.capabilities|=ZARC_EXEC_CAP_MESSAGE;
    assert(zarc_exec_register(e,1,1,&invalid,0,0,1)==ZARC_EXEC_INVALID);
    invalid=c; invalid.step=0;
    assert(zarc_exec_register(e,1,1,&invalid,0,0,1)==ZARC_EXEC_INVALID);
    invalid=c; invalid.capabilities|=8u;
    assert(zarc_exec_register(e,1,1,&invalid,0,0,1)==ZARC_EXEC_UNAVAILABLE);
    struct zarc_exec_health h;
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.providers==0 && h.callbacks==0);
    assert(zarc_exec_register(e,1,1,&c,0,0,1)==ZARC_EXEC_OK);
    c.context=&b; c.capabilities|=ZARC_EXEC_CAP_MESSAGE|ZARC_EXEC_CAP_RESET;
    c.receive=receive; c.reset=reset;
    assert(zarc_exec_register(e,2,2,&c,0,0,1)==ZARC_EXEC_OK);
    assert(zarc_exec_allow_route(e,1,2,1)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_allow_route(e,2,1,2)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_allow_route(e,2,2,2)==ZARC_EXEC_OK);
    struct zarc_exec_callback_sample sample={0}; sample.provider=99;
    assert(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_UNAVAILABLE && sample.provider==99);
    assert(zarc_exec_start(e)==ZARC_EXEC_OK && a.live && b.live);
    assert(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_OK && sample.kind==ZARC_EXEC_INITIALIZE &&
        sample.provider==2 && sample.epoch==1 && sample.complete_ns>=sample.release_ns && sample.callback_ok &&
        sample.budget_ns==0 && !sample.deadline_met);
    struct zarc_exec_provider_info info;
    assert(zarc_exec_discover(e,1,&info)==ZARC_EXEC_OK && info.available &&
           info.capabilities==ZARC_EXEC_CAP_ABSOLUTE_STEP);
    struct zarc_exec_message m={5,1,1,1,2,11};
    assert(zarc_exec_submit(e,1,1,&m)==ZARC_EXEC_UNAVAILABLE);
    m.source=2; m.destination=1;
    assert(zarc_exec_submit(e,2,2,&m)==ZARC_EXEC_UNAVAILABLE);
    m.destination=2;
    assert(zarc_exec_submit(e,2,2,&m)==ZARC_EXEC_OK);
    m.sequence=2; m.time=6; m.value=12;
    assert(zarc_exec_submit(e,2,2,&m)==ZARC_EXEC_FULL);
    assert(zarc_exec_seal(e,2,1,5)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,5)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_seal(e,1,1,5)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,5)==ZARC_EXEC_OK && a.time==5 && b.value==11);
    assert(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_OK && sample.kind==ZARC_EXEC_RECEIVE &&
        sample.provider==2 && sample.source==2 && sample.sequence==1 && sample.logical_time==5 && sample.queued==1 &&
        sample.complete_ns>=sample.release_ns && sample.callback_ok && sample.budget_ns==0 && !sample.deadline_met);
    assert(zarc_exec_submit(e,2,2,&m)==ZARC_EXEC_OK);
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.time==5 && h.queued==1);
    uint64_t callbacks=h.callbacks;
    assert(zarc_exec_reset(e)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.state==1 && h.time==5 &&
           h.epoch==1 && h.queued==1 && h.callbacks==callbacks);
    assert(zarc_exec_seal(e,1,1,6)==ZARC_EXEC_OK && zarc_exec_seal(e,2,1,6)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,6)==ZARC_EXEC_OK && a.time==6 && b.value==12);
    assert(zarc_exec_shutdown(e)==ZARC_EXEC_OK && !a.live && !b.live);
    assert(zarc_exec_start(e)==ZARC_EXEC_OK);
    assert(zarc_exec_submit(e,2,2,&m)==ZARC_EXEC_INVALID);
    assert(zarc_exec_seal(e,1,2,1)==ZARC_EXEC_OK && zarc_exec_seal(e,2,2,1)==ZARC_EXEC_OK);
    assert(zarc_exec_step(e,1)==ZARC_EXEC_OK && a.time==1 && b.time==1);
    assert(zarc_exec_shutdown(e)==ZARC_EXEC_OK);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_OK); free(storage);
}
/* A failed dependent must not tear down its still-needed prerequisite.
 * Independent cleanup must still proceed, including during startup rollback. */
struct cleanup_peer { struct peer base; int fail_init, fail_stop, stops; };
static int cleanup_init(void *p) {
    struct cleanup_peer *a=p; a->base.live=1; return a->fail_init;
}
static int cleanup_stop(void *p) {
    struct cleanup_peer *a=p; ++a->stops;
    return a->fail_stop ? 1 : stop(&a->base);
}
static void test_dependency_cleanup(int fail_start) {
    const struct zarc_exec_limits limits={3,4,7,0,0};
    size_t align=zarc_exec_alignment(), size=zarc_exec_size();
    void *storage=aligned_alloc(align,((size+align-1)/align)*align);
    assert(storage);
    zarc_exec *e=zarc_exec_create(storage,size,&limits); assert(e);
    struct cleanup_peer parent={0},child={0},independent={0};
    child.fail_init=fail_start; child.fail_stop=1;
    struct zarc_exec_callbacks c={ZARC_EXEC_ABI,7,&parent,config,cleanup_init,receive,step,reset,cleanup_stop};
    uint32_t dep=2;
    /* Lower ID for the child; dependency determines start/cleanup order. */
    c.context=&child; assert(zarc_exec_register(e,1,1,&c,&dep,1,0)==ZARC_EXEC_OK);
    c.context=&parent; assert(zarc_exec_register(e,2,2,&c,0,0,0)==ZARC_EXEC_OK);
    c.context=&independent; assert(zarc_exec_register(e,3,4,&c,0,0,0)==ZARC_EXEC_OK);
    assert(zarc_exec_start(e)==(fail_start?ZARC_EXEC_FAULT:ZARC_EXEC_OK));
    if (!fail_start) {
        struct zarc_exec_message m={10,1,1,1,2,42};
        assert(zarc_exec_submit(e,1,1,&m)==ZARC_EXEC_OK);
        assert(zarc_exec_shutdown(e)==ZARC_EXEC_FAULT);
    }
    assert(child.base.live && child.stops==1);
    assert(parent.base.live && parent.stops==0);
    assert(!independent.base.live && independent.stops==1);
    struct zarc_exec_health h;
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.state==2 && !h.busy && h.epoch==1);
    assert(zarc_exec_start(e)==ZARC_EXEC_INVALID && zarc_exec_step(e,1)==ZARC_EXEC_UNAVAILABLE);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_CONFLICT);
    child.fail_stop=0; child.fail_init=0;
    assert(zarc_exec_shutdown(e)==ZARC_EXEC_OK);
    assert(!parent.base.live && parent.stops==1 && !child.base.live && child.stops==2 && independent.stops==1);
    assert(zarc_exec_health_read(e,&h)==ZARC_EXEC_OK && h.state==0 && h.epoch==2 && h.queued==0);
    struct zarc_exec_queue_metrics q;
    assert(zarc_exec_queue_metrics_read(e,&q)==ZARC_EXEC_OK && q.previous_epoch==1 && !q.queued && !q.high_water &&
        q.previous_queued==(fail_start?0u:1u) && q.previous_high_water==(fail_start?0u:1u) &&
        q.discarded_entries==(fail_start?0u:1u));
    assert(zarc_exec_start(e)==ZARC_EXEC_OK && zarc_exec_shutdown(e)==ZARC_EXEC_OK);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_OK); free(storage);
}
int main(void) {
    test_optional_callbacks();
    test_dependency_cleanup(0);
    test_dependency_cleanup(1);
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
    assert(zarc_exec_reset(e)==ZARC_EXEC_OK);
    assert(zarc_exec_submit(e,1,1,&m)==ZARC_EXEC_INVALID);
    assert(zarc_exec_shutdown(e)==ZARC_EXEC_OK && !a.live && !b.live);
    assert(zarc_exec_destroy(e)==ZARC_EXEC_OK); free(storage); return 0;
}
