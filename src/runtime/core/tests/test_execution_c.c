/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/execution_c.h"
#include "test_check.h"
#include <stdlib.h>
#ifdef _WIN32
#include <malloc.h>
#endif
static void *allocate_storage(size_t alignment,size_t size) {
#ifdef _WIN32
    return _aligned_malloc(size,alignment);
#else
    return aligned_alloc(alignment,((size+alignment-1)/alignment)*alignment);
#endif
}
static void free_storage(void *storage) {
#ifdef _WIN32
    _aligned_free(storage);
#else
    free(storage);
#endif
}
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
/* Capability declarations must match optional callback availability. */
static void test_optional_callbacks(void) {
    const struct zarc_exec_limits limits={1,2,1,0,0};
    size_t alignment=zarc_exec_alignment(), size=zarc_exec_size();
    void *storage=allocate_storage(alignment,size);
    ZARC_TEST_CHECK(storage);
    zarc_exec *e=zarc_exec_create(storage,size,&limits); ZARC_TEST_CHECK(e);
    struct peer p={0};
    struct zarc_exec_callbacks c={ZARC_EXEC_ABI,ZARC_EXEC_CAP_ABSOLUTE_STEP,&p,config,init,0,step,0,stop};
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,1)==ZARC_EXEC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_exec_set_policy(e,ZARC_EXEC_CAP_ABSOLUTE_STEP,0,0)==ZARC_EXEC_OK);
    c.capabilities|=ZARC_EXEC_CAP_MESSAGE;
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,1)==ZARC_EXEC_INVALID);
    c.capabilities=ZARC_EXEC_CAP_ABSOLUTE_STEP|ZARC_EXEC_CAP_RESET;
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,1)==ZARC_EXEC_INVALID);
    c.capabilities=ZARC_EXEC_CAP_ABSOLUTE_STEP;
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,1)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_start(e)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_reset(e)==ZARC_EXEC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_exec_step(e,1)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_shutdown(e)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_destroy(e)==ZARC_EXEC_OK);
    free_storage(storage);
}
int main(void) {
    test_optional_callbacks();
    struct zarc_exec_limits limits={2,4,3,0,1};
    size_t align=zarc_exec_alignment(), size=zarc_exec_size();
    void *storage=allocate_storage(align,size);
    ZARC_TEST_CHECK(storage);
    ZARC_TEST_CHECK(!zarc_exec_create(storage,size-1,&limits));
    zarc_exec *e=zarc_exec_create(storage,size,&limits); ZARC_TEST_CHECK(e);
    ZARC_TEST_CHECK(zarc_exec_set_policy(e,0,1,0)==ZARC_EXEC_INVALID);
    ZARC_TEST_CHECK(zarc_exec_set_policy(e,7,1,0)==ZARC_EXEC_OK);
    struct peer a={0},b={0};
    struct zarc_exec_callbacks c={ZARC_EXEC_ABI,ZARC_EXEC_CAP_ABSOLUTE_STEP,&a,config,init,receive,step,reset,stop};
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,0)==ZARC_EXEC_UNAVAILABLE);
    c.capabilities|=ZARC_EXEC_CAP_RESET|ZARC_EXEC_CAP_MESSAGE;
    ZARC_TEST_CHECK(zarc_exec_register(e,1,1,&c,0,0,0)==ZARC_EXEC_OK);
    c.context=&b; uint32_t dep=1;
    ZARC_TEST_CHECK(zarc_exec_register(e,2,2,&c,&dep,1,1)==ZARC_EXEC_OK);
    struct zarc_exec_provider_info info;
    ZARC_TEST_CHECK(zarc_exec_discover(e,2,&info)==ZARC_EXEC_OK && !info.available && info.queue_limit==1);
    ZARC_TEST_CHECK(zarc_exec_allow_route(e,1,2,1)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_set_callback_budget(e,2,UINT64_C(5000000000))==ZARC_EXEC_OK);
    struct zarc_exec_callback_sample sample={0}; sample.provider=99;
    ZARC_TEST_CHECK(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_UNAVAILABLE && sample.provider==99);
    ZARC_TEST_CHECK(zarc_exec_start(e)==ZARC_EXEC_OK && a.live && b.live);
    ZARC_TEST_CHECK(zarc_exec_set_callback_budget(e,2,1)==ZARC_EXEC_CONFLICT);
    ZARC_TEST_CHECK(zarc_exec_discover(e,2,&info)==ZARC_EXEC_OK && info.available && info.capabilities==7);
    ZARC_TEST_CHECK(zarc_exec_destroy(e)==ZARC_EXEC_CONFLICT);
    struct zarc_exec_message m={10,1,1,1,2,42}; uint8_t wire[ZARC_EXEC_WIRE_SIZE];
    ZARC_TEST_CHECK(zarc_exec_encode(&m,wire,sizeof wire)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_submit_wire(e,2,2,wire,sizeof wire)==ZARC_EXEC_DENIED);
    ZARC_TEST_CHECK(zarc_exec_submit_wire(e,1,1,wire,sizeof wire)==ZARC_EXEC_OK);
    struct zarc_exec_message cancelled={11,2,1,1,2,17};
    ZARC_TEST_CHECK(zarc_exec_submit(e,1,1,&cancelled)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_cancel(e,1,1,2)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_cancel(e,1,1,2)==ZARC_EXEC_UNAVAILABLE);
    struct zarc_exec_provider_queue_health epoch_q;
    ZARC_TEST_CHECK(zarc_exec_provider_queue_read(e,1,&epoch_q)==ZARC_EXEC_OK && epoch_q.epoch==1 && epoch_q.queued==1 && epoch_q.high_water==2 && epoch_q.capacity==4);
    struct zarc_exec_health before_rejected,after_rejected;
    ZARC_TEST_CHECK(zarc_exec_health_read(e,&before_rejected)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_provider_queue_read(e,99,&epoch_q)==ZARC_EXEC_UNAVAILABLE && epoch_q.queued==1);
    ZARC_TEST_CHECK(zarc_exec_health_read(e,&after_rejected)==ZARC_EXEC_OK && after_rejected.rejected==before_rejected.rejected+1);
    struct zarc_exec_provider_stats stats;
    ZARC_TEST_CHECK(zarc_exec_provider_stats_read(e,1,&stats)==ZARC_EXEC_OK && stats.accepted==2 && stats.cancelled==1 && stats.pending==1 && stats.high_water==2);
    ZARC_TEST_CHECK(zarc_exec_seal(e,1,1,10)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_cancel(e,1,1,1)==ZARC_EXEC_CONFLICT);
    ZARC_TEST_CHECK(zarc_exec_step(e,10)==ZARC_EXEC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_exec_seal(e,2,1,10)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_step(e,10)==ZARC_EXEC_OK && b.value==42);
    ZARC_TEST_CHECK(zarc_exec_provider_stats_read(e,1,&stats)==ZARC_EXEC_OK && stats.delivered==1 && stats.pending==0);
    ZARC_TEST_CHECK(zarc_exec_provider_stats_read(e,2,&stats)==ZARC_EXEC_OK && stats.last_kind==ZARC_EXEC_CALLBACK_RECEIVE && stats.last_logical_time==10 && stats.last_callback_ok);
    ZARC_TEST_CHECK(stats.last_end_ns>=stats.last_begin_ns && stats.last_epoch==1 && stats.last_budget_ns==UINT64_C(5000000000) && stats.last_queue_depth==1);
    ZARC_TEST_CHECK(stats.max_callback_ns>=stats.last_end_ns-stats.last_begin_ns);
    ZARC_TEST_CHECK(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_OK && sample.kind==ZARC_EXEC_CALLBACK_RECEIVE &&
        sample.provider==2 && sample.source==1 && sample.sequence==1 && sample.epoch==1 &&
        sample.logical_time==10 && sample.queued==1 && sample.callback_ok && sample.deadline_met);
    ZARC_TEST_CHECK(zarc_exec_provider_stats_read(e,1,&stats)==ZARC_EXEC_OK && stats.last_budget_ns==0);
    struct zarc_exec_progress progress;
    ZARC_TEST_CHECK(zarc_exec_progress_read(e,&progress)==ZARC_EXEC_OK && !progress.callback_active && !progress.callback_overdue);
    struct zarc_exec_health h;
    ZARC_TEST_CHECK(zarc_exec_snapshot_read(e,&h,&progress)==ZARC_EXEC_OK && h.time==10 && h.grants==1 && h.state==1 && !progress.callback_active);
    ZARC_TEST_CHECK(zarc_exec_snapshot_read(e,&h,NULL)==ZARC_EXEC_INVALID && h.time==10);
    ZARC_TEST_CHECK(zarc_exec_provider_queue_read(e,1,&epoch_q)==ZARC_EXEC_OK && !epoch_q.queued && epoch_q.high_water==2);
    struct zarc_exec_message pending={12,3,1,1,2,99};
    ZARC_TEST_CHECK(zarc_exec_submit(e,1,1,&pending)==ZARC_EXEC_OK);
    ZARC_TEST_CHECK(zarc_exec_reset(e)==ZARC_EXEC_OK);
    struct zarc_exec_queue_metrics previous;
    ZARC_TEST_CHECK(zarc_exec_queue_metrics_read(e,&previous)==ZARC_EXEC_OK && previous.previous_epoch==1 &&
        previous.previous_queued==1 && previous.previous_high_water==2 && previous.discarded_entries==1 &&
        !previous.queued && !previous.high_water);
    ZARC_TEST_CHECK(zarc_exec_last_callback_read(e,&sample)==ZARC_EXEC_OK && sample.kind==ZARC_EXEC_CALLBACK_RESET &&
        !sample.source && !sample.sequence);
    ZARC_TEST_CHECK(zarc_exec_provider_queue_read(e,1,&epoch_q)==ZARC_EXEC_OK && epoch_q.epoch==2 && !epoch_q.queued && !epoch_q.high_water && !epoch_q.refused_full);
    ZARC_TEST_CHECK(zarc_exec_submit(e,1,1,&m)==ZARC_EXEC_INVALID);
    ZARC_TEST_CHECK(zarc_exec_shutdown(e)==ZARC_EXEC_OK && !a.live && !b.live);
    struct zarc_exec_queue_evidence q;
    ZARC_TEST_CHECK(zarc_exec_queue_evidence_read(e,0,&q)==ZARC_EXEC_OK && q.admitted==3 && q.committed==1 && q.cancelled==2 && q.unresolved==0 && q.queued==0 && q.high_water==2);
    ZARC_TEST_CHECK(zarc_exec_queue_evidence_read(e,99,&q)==ZARC_EXEC_UNAVAILABLE && q.admitted==3);
    /* MD-D1-05: the C++ QueueEvidence lifetime saturation disclosure crosses the
     * C ABI. A normal epoch reports an exact aggregate, and a refused read leaves
     * the caller's disclosure bit untouched, so a stale saturated flag cannot be
     * silently cleared by a refused read. */
    ZARC_TEST_CHECK(zarc_exec_queue_evidence_read(e,1,&q)==ZARC_EXEC_OK && !q.counter_precision_lost);
    q.counter_precision_lost=1;
    ZARC_TEST_CHECK(zarc_exec_queue_evidence_read(e,99,&q)==ZARC_EXEC_UNAVAILABLE && q.counter_precision_lost==1);
    /* Appended last: the disclosure field must not move an existing offset. */
    ZARC_TEST_CHECK(offsetof(struct zarc_exec_queue_evidence,counter_precision_lost)==
                    offsetof(struct zarc_exec_queue_evidence,high_water)+sizeof(size_t));
    ZARC_TEST_CHECK(zarc_exec_destroy(e)==ZARC_EXEC_OK); free_storage(storage); return 0;
}
