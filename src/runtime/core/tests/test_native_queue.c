/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/native_queue.h"
#include "zarc/native_request.h"
#include "zarc/native_arbitration.h"
#include "test_check.h"
#include <string.h>
#include <stdio.h>
struct fixture { struct zarc_native_app app; struct zarc_native_queue q; struct zarc_native_transition_report report; uint32_t clock; unsigned log[64],used,events[32],n; unsigned bad,stop_bad,slow_start; bool check_clock_context; unsigned clock_checks; };
struct actor { struct fixture *f; unsigned id; };
static uint32_t clock_ms(void *p) {
    struct fixture *f=p;
    if (f->check_clock_context) {
        ZARC_TEST_CHECK(f->app.busy && f->app.active==0);
        ++f->clock_checks;
    }
    return f->clock;
}
static int broker(void *p,uint8_t r,uint32_t value) { struct fixture *f=p; ZARC_TEST_CHECK(f->n<sizeof f->events/sizeof f->events[0]); f->events[f->n++]=value; return r>4; }
static int start(void *p) { struct actor *a=p; ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]); a->f->log[a->f->used++]=a->id; if (a->f->slow_start==a->id) a->f->clock+=11; return 0; }
static int stop(void *p) { struct actor *a=p; ZARC_TEST_CHECK(a->f->used<sizeof a->f->log/sizeof a->f->log[0]); a->f->log[a->f->used++]=10+a->id; return a->f->stop_bad==a->id; }
static int change(void *p) { (void)p; return 0; }
static int event(void *p,const struct zarc_native_observation *o) {
    struct actor *a=p; if (a->f->bad==a->id) return 1;
    return zarc_native_access(&a->f->app,a->id,(uint8_t)(a->id-1),(uint32_t)o->value)!=ZARC_OK;
}
static enum zarc_result request_handler(void *p,const struct zarc_request *request) {
    struct actor *a=p;
    if (a->f->bad==a->id) a->f->clock+=11;
    return zarc_native_access(&a->f->app,a->id,(uint8_t)(a->id-1),request->value);
}
static void add(struct fixture *f,struct actor *a,const char *name,unsigned dependency) {
    struct zarc_native_descriptor d={.id=a->id,.abi=1,.deadline_ms=10,.resources=(uint16_t)(1u<<(a->id-1)),.mandatory=true,
        .context=a,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    strcpy(d.producer,name); if (dependency) { d.dependency_count=1; d.dependencies[0]=dependency; }
    ZARC_TEST_CHECK(zarc_native_register(&f->app,&d)==ZARC_OK);
}
static enum zarc_result send_quality(struct fixture *f,unsigned source,unsigned dest,unsigned gen,unsigned tick,unsigned val,unsigned quality,bool snapshot) {
    struct zarc_native_observation o={.version=1,.epoch=f->app.epoch,.generation=gen,.tick=tick,.value=(int32_t)val,.quality=quality};
    strcpy(o.producer,source==1?"one":"four");
    uint8_t wire[72]; size_t n=0; ZARC_TEST_CHECK(zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK);
    return snapshot?zarc_native_queue_snapshot(&f->q,source,dest,(uint8_t)(source-1),wire,n):
        zarc_native_enqueue(&f->q,source,dest,(uint8_t)(source-1),wire,n);
}
static enum zarc_result send(struct fixture *f,unsigned source,unsigned dest,unsigned gen,unsigned tick,unsigned val,bool snapshot) {
    return send_quality(f,source,dest,gen,tick,val,ZARC_OBSERVATION_GOOD,snapshot);
}
static const struct zarc_native_transition_limits limits[]={
    {1,10,10,10,10},{2,10,10,10,10},{3,10,10,10,10},{4,10,10,10,10},{5,10,10,10,10}
};
static const struct zarc_native_lifecycle_policy policy={limits,5,ZARC_NATIVE_CONTAIN_DEPENDENTS};
static void setup_mode(struct fixture *f,struct actor *a,bool fanout) {
    memset(f,0,sizeof *f); f->clock=10;
    ZARC_TEST_CHECK(zarc_native_init(&f->app,5,31,f,clock_ms,broker)==ZARC_OK);
    for (unsigned i=0;i<5;++i) a[i]=(struct actor){f,i+1};
    add(f,&a[2],"three",2); add(f,&a[1],"two",1); add(f,&a[0],"one",0);
    add(f,&a[4],"five",4); add(f,&a[3],"four",0);
    ZARC_TEST_CHECK(zarc_native_route_add(&f->app,1,2,0)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_route_add(&f->app,4,5,3)==ZARC_OK);
    if (fanout) ZARC_TEST_CHECK(zarc_native_route_add(&f->app,1,3,0)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&f->app)==ZARC_OK);
    const struct zarc_native_lifecycle_policy invalid={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    ZARC_TEST_CHECK(zarc_native_queue_init(&f->q,&f->app,0,1,&policy,&f->report)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_queue_init(&f->q,&f->app,3,2,&invalid,&f->report)==ZARC_INVALID);
    if (fanout) {
        const struct zarc_native_route_limit reserved[]={{1,2,0,2},{1,3,0,1},{4,5,3,1}};
        ZARC_TEST_CHECK(zarc_native_queue_init(&f->q,&f->app,4,2,&policy,&f->report)==ZARC_CONFLICT);
        ZARC_TEST_CHECK(zarc_native_queue_init_routes(&f->q,&f->app,3,reserved,3,&policy,&f->report)==ZARC_FULL);
        ZARC_TEST_CHECK(zarc_native_queue_init_routes(&f->q,&f->app,4,reserved,2,&policy,&f->report)==ZARC_INVALID);
        ZARC_TEST_CHECK(zarc_native_queue_init_routes(&f->q,&f->app,4,reserved,3,&policy,&f->report)==ZARC_OK);
    } else ZARC_TEST_CHECK(zarc_native_queue_init(&f->q,&f->app,3,2,&policy,&f->report)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f->app,&policy,&f->report)==ZARC_OK);
}
static void setup(struct fixture *f,struct actor *a) { setup_mode(f,a,false); }
static const struct zarc_native_route_occupancy *occupancy(const struct zarc_native_queue_metrics *m,unsigned s,unsigned d) {
    for (uint8_t i=0;i<m->route_count;++i)
        if (m->routes[i].source==s && m->routes[i].destination==d) return &m->routes[i];
    ZARC_TEST_CHECK(false);
    return NULL;
}
static void test_occupancy_metrics(void) {
    struct fixture f; struct actor a[5]; setup_mode(&f,a,true);
    struct zarc_native_queue_metrics m={0};
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,NULL)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK);
    ZARC_TEST_CHECK(m.epoch==1 && m.capacity==4 && !m.pending && !m.epoch_peak && m.route_count==3);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,1,10,31,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,1,10,41,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,2,10,32,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK);
    ZARC_TEST_CHECK(m.pending==3 && m.epoch_peak==3 && m.lifetime_peak==3);
    const struct zarc_native_route_occupancy *r=occupancy(&m,1,2);
    ZARC_TEST_CHECK(r->capacity==2 && r->pending==2 && r->epoch_peak==2 && r->lifetime_peak==2);
    r=occupancy(&m,1,3);
    ZARC_TEST_CHECK(r->capacity==1 && r->pending==1 && r->epoch_peak==1);
    r=occupancy(&m,4,5);
    ZARC_TEST_CHECK(r->capacity==1 && !r->pending && !r->epoch_peak);
    ZARC_TEST_CHECK(send(&f,1,2,4,10,14,false)==ZARC_FULL);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK);
    ZARC_TEST_CHECK(m.pending==1 && m.epoch_peak==3 && m.cancelled==2 && m.dropped==1 && m.refused==1);
    r=occupancy(&m,1,2);
    ZARC_TEST_CHECK(!r->pending && r->epoch_peak==2);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK && !m.pending && m.epoch_peak==3);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    m.epoch=99;
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_UNAVAILABLE && m.epoch==99);
    ZARC_TEST_CHECK(zarc_native_queue_reset(&f.q)==ZARC_OK && zarc_native_start(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK);
    ZARC_TEST_CHECK(m.epoch==2 && !m.epoch_peak && m.lifetime_peak==3 && m.dropped==1);
    r=occupancy(&m,1,2);
    ZARC_TEST_CHECK(!r->epoch_peak && r->lifetime_peak==2);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK && m.epoch_peak==1 && m.lifetime_peak==3);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);

    setup(&f,a);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK && m.epoch_peak==2);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK && zarc_native_start(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_metrics_read(&f.q,&m)==ZARC_OK);
    ZARC_TEST_CHECK(m.epoch==2 && m.pending==1 && m.epoch_peak==1 && m.lifetime_peak==2 && m.cancelled==2);
    r=occupancy(&m,1,2);
    ZARC_TEST_CHECK(r->pending==1 && r->epoch_peak==1 && r->lifetime_peak==2);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
}
static void test_reserved_fanout(void) {
    struct fixture f; struct actor a[5]; setup_mode(&f,a,true);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_UNKNOWN && !f.n);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,2,10,32,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,1,10,41,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,2,10,42,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,3,10,33,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,4,10,14,false)==ZARC_OK && f.q.high_water==4);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(f.q.sample_valid && f.q.last_sample.destination==2 && f.q.last_sample.release_ms==10 &&
        f.q.last_sample.dispatch_ms==10 && f.q.last_sample.complete_ms==10 && f.q.last_sample.queued==3);
    while (f.q.count) ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK);
    struct zarc_native_observation out={0};
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,2,0,&out)==ZARC_OK && out.generation==4);
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,3,0,&out)==ZARC_OK && out.generation==3);
    ZARC_TEST_CHECK(f.n==7 && f.events[3]==13 && f.events[4]==33 && f.events[5]==14 && f.events[6]==42);
    ZARC_TEST_CHECK(send(&f,1,2,5,10,15,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,6,10,16,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,7,10,17,false)==ZARC_FULL && f.q.dropped==1 && f.q.cancelled==2);
    ZARC_TEST_CHECK(!f.q.count && send(&f,1,2,7,10,17,true)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,3,4,10,34,false)==ZARC_OK && zarc_native_run_next(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,3,10,43,false)==ZARC_OK && zarc_native_run_next(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,2,0,&out)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,3,0,&out)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,8,10,18,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_cancel(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,5,10,35,false)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,3,6,10,36,true)==ZARC_OK);
    f.clock=21;
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,3,0,&out)==ZARC_EXPIRED);
    ZARC_TEST_CHECK(send(&f,1,3,7,21,37,true)==ZARC_OK);
    f.clock=20;
    ZARC_TEST_CHECK(zarc_native_queue_advance_and_observe(&f.q,1,3,0,&out)==ZARC_UNAVAILABLE && f.q.clock_fault);
    ZARC_TEST_CHECK(zarc_native_queue_reset(&f.q)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK && zarc_native_queue_reset(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_start(&f.app)==ZARC_OK);
    f.clock=10;
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,1,10,31,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
}
static void test_unavailable_quality(void) {
    struct fixture f; struct actor a[5]; setup(&f,a);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_OK);
    ZARC_TEST_CHECK(send_quality(&f,1,2,2,10,12,ZARC_OBSERVATION_UNAVAILABLE,false)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(!f.q.count && f.q.cancelled==1 && !f.n);
    ZARC_TEST_CHECK(send_quality(&f,1,2,2,10,12,ZARC_OBSERVATION_INVALID,true)==ZARC_UNAVAILABLE && !f.n);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_UNKNOWN && !f.n);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,true)==ZARC_OK && f.n==1 && f.events[0]==12);
    ZARC_TEST_CHECK(send_quality(&f,1,2,3,10,13,ZARC_OBSERVATION_INVALID,false)==ZARC_UNAVAILABLE && f.n==1);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,true)==ZARC_OK && f.n==2 && f.events[1]==13);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
}
static void test_core_capacity_under_bulk(void) {
    struct fixture f; struct actor a[5]; setup_mode(&f,a,true);
    ZARC_TEST_CHECK(zarc_native_queue_set_core_routes(&f.q,1u,1)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_reset(&f.q)==ZARC_OK);
    /* Route 4->5 is reserved core traffic; the first two are bulk. */
    ZARC_TEST_CHECK(zarc_native_queue_set_core_routes(&f.q,2u,0)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_queue_set_core_routes(&f.q,7u,1)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_queue_set_core_routes(&f.q,2u,1)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_queue_set_core_routes(&f.q,1u,1)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.app,&policy,&f.report)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,1,10,31,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,1,10,41,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,3,2,10,32,false)==ZARC_OK);
    /* All bulk reservations are occupied, but the core slot is available. */
    ZARC_TEST_CHECK(send(&f,4,5,2,10,42,false)==ZARC_OK && f.q.count==4);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[3]==42);
    ZARC_TEST_CHECK(send(&f,4,5,3,10,43,false)==ZARC_OK);
    /* The configured burst bound gives bulk one grant before another core. */
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[4]==12);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[5]==43);
    ZARC_TEST_CHECK(send(&f,1,2,4,10,14,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,5,10,15,false)==ZARC_FULL);
    /* Bulk overflow invalidates only its own route, not core. */
    ZARC_TEST_CHECK(send(&f,4,5,4,10,44,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[6]==32);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[7]==44);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
}
static void test_quiescent_admission(void) {
    struct fixture f; struct actor a[5]; setup_mode(&f,a,true);
    struct zarc_native_request_link link={0}, refused={0};
    struct zarc_native_request_outcome outcome={0};
    struct zarc_request request={1,1,42,0,7,1,30,11};
    uint8_t wire[ZARC_WIRE_SIZE];
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.app,7,11,1,2,0,&a[1],request_handler)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,1,10,41,true)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,4,5,2,10,42,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_pause(&f.app,3)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_pause(&f.app,2)==ZARC_OK);
    unsigned n=f.n; uint16_t invalid=f.q.invalid_routes;
    /* An inadmissible snapshot must not sample a regressed clock or
     * invalidate the independent route's already admitted work. */
    f.clock=9;
    ZARC_TEST_CHECK(send(&f,1,2,1,9,11,true)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(f.q.invalid_routes==invalid && f.q.count==1 && !f.q.clock_fault && f.n==n);
    f.clock=10;
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_UNAVAILABLE && f.q.count==1);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&outcome)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_request_open(&refused,&f.app,8,11,1,2,0,&a[1],request_handler)==ZARC_DENIED);
    ZARC_TEST_CHECK(f.n==n && !outcome.retained);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[n]==42);
    ZARC_TEST_CHECK(zarc_native_pause(&f.app,1)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_resume(&f.app,1)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_resume(&f.app,2)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_resume(&f.app,3)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&outcome)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
}
static bool approve_arbitration(void *context,const struct zarc_arbitration_policy *p)
{
    return *(const bool *)context && p->approval_id==100 && p->broker==2 &&
        p->resource==1 && p->count==2 && p->participants[0].principal==11 &&
        p->participants[0].source==1 && p->participants[0].route_resource==0 &&
        p->participants[1].principal==44 && p->participants[1].source==4 &&
        p->participants[1].route_resource==3;
}
static void test_approved_arbitration(void)
{
    struct fixture f={0}; struct actor a[5];
    struct zarc_native_arbitration arbitration={0};
    struct zarc_arbitration_policy p={.approval_id=100,.broker=2,.resource=1,.count=2,
        .participants={{11,1,0},{44,4,3}}};
    struct zarc_native_request_link one={0},four={0},refused={0};
    struct zarc_native_request_outcome outcome={0};
    bool approved=false;
    f.clock=10;
    ZARC_TEST_CHECK(zarc_native_init(&f.app,3,11,&f,clock_ms,broker)==ZARC_OK);
    for (unsigned i=0;i<5;++i) a[i]=(struct actor){&f,i+1};
    add(&f,&a[0],"one",0); add(&f,&a[1],"two",0); add(&f,&a[3],"four",0);
    ZARC_TEST_CHECK(zarc_native_route_add(&f.app,1,2,0)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_route_add(&f.app,4,2,3)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_compose(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_arbitration_init(&arbitration,&f.app,&p,approve_arbitration,&approved)==ZARC_DENIED);
    ZARC_TEST_CHECK(!arbitration.configured && !f.app.busy);
    approved=true; p.participants[1].principal=11;
    ZARC_TEST_CHECK(zarc_native_arbitration_init(&arbitration,&f.app,&p,approve_arbitration,&approved)==ZARC_CONFLICT);
    p.participants[1].principal=44; p.participants[1].route_resource=0;
    ZARC_TEST_CHECK(zarc_native_arbitration_init(&arbitration,&f.app,&p,approve_arbitration,&approved)==ZARC_DENIED);
    p.participants[1].route_resource=3;
    ZARC_TEST_CHECK(zarc_native_arbitration_init(&arbitration,&f.app,&p,approve_arbitration,&approved)==ZARC_OK);
    p.participants[0].principal=99; /* admitted copy does not change */
    ZARC_TEST_CHECK(zarc_native_start(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_access(&f.app,1,1,42)==ZARC_DENIED && !f.n);
    ZARC_TEST_CHECK(zarc_native_access(&f.app,4,1,42)==ZARC_DENIED && !f.n);
    struct zarc_request request={1,1,42,0,7,1,30,11};
    uint8_t wire[ZARC_WIRE_SIZE];
    ZARC_TEST_CHECK(zarc_native_arbitration_handle(&arbitration,&request)==ZARC_DENIED && !f.n);
    ZARC_TEST_CHECK(zarc_native_arbitration_open(&arbitration,&refused,7,99)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_arbitration_open(&arbitration,&one,7,11)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_arbitration_open(&arbitration,&four,8,44)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&one,44,true,wire,sizeof wire,&outcome)==ZARC_DENIED && !f.n);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&one,11,true,wire,sizeof wire,&outcome)==ZARC_OK && f.n==1);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&one,11,true,wire,sizeof wire,&outcome)==ZARC_OK && f.n==1);
    request.session=8; request.principal=44; request.value=43;
    ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&four,44,true,wire,sizeof wire,&outcome)==ZARC_OK && f.n==2);
    ZARC_TEST_CHECK(f.events[0]==42 && f.events[1]==43);
    ZARC_TEST_CHECK(zarc_native_pause(&f.app,2)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&four,44,true,wire,sizeof wire,&outcome)==ZARC_UNAVAILABLE && f.n==2);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&one,11,true,wire,sizeof wire,&outcome)==ZARC_UNAVAILABLE);
}
static void test_platform_clock_context(void) {
    struct fixture f; struct actor a[5];
    for (unsigned reserved=0; reserved<2; ++reserved) {
        setup_mode(&f,a,reserved!=0);
        f.check_clock_context=true;
        if (reserved) ZARC_TEST_CHECK(send(&f,1,2,1,10,11,true)==ZARC_OK);
        ZARC_TEST_CHECK(send(&f,1,2,reserved?2:1,10,12,false)==ZARC_OK);
        ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK);
        ZARC_TEST_CHECK(f.clock_checks>=3 && !f.app.busy && !f.app.active);
        f.check_clock_context=false;
        ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    }
}
int zarc_native_queue_test(void) {
    test_platform_clock_context();
    test_approved_arbitration();
    test_quiescent_admission();
    test_core_capacity_under_bulk();
    test_occupancy_metrics();
    test_reserved_fanout();
    test_unavailable_quality();
    struct fixture f; struct actor a[5]; setup(&f,a);
    ZARC_TEST_CHECK(f.log[0]==1 && f.log[1]==2 && f.log[2]==3 && f.log[3]==4 && f.log[4]==5);
    ZARC_TEST_CHECK(send(&f,4,5,1,10,41,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,1,10,11,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,2,10,12,false)==ZARC_OK);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,false)==ZARC_FULL && f.q.high_water==3);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[0]==11);
    ZARC_TEST_CHECK(send(&f,1,2,3,10,13,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[1]==12);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[2]==13);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK && f.events[3]==41 && !f.q.count);
    ZARC_TEST_CHECK(send(&f,1,2,5,10,15,false)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,2,4,10,14,true)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,2,5,10,15,true)==ZARC_OK && f.events[4]==15);
    ZARC_TEST_CHECK(send(&f,1,2,6,10,16,false)==ZARC_OK); f.clock=21;
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_EXPIRED && f.q.expired==1);
    ZARC_TEST_CHECK(send(&f,1,2,7,21,17,false)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,2,6,21,16,true)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(send(&f,1,2,7,21,17,true)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_pause(&f.app,3)==ZARC_OK); f.bad=2;
    ZARC_TEST_CHECK(send(&f,1,2,8,21,18,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(f.app.running && !f.app.faulted && !zarc_ready(&f.app.logical));
    enum zarc_state state;
    ZARC_TEST_CHECK(zarc_native_discover(&f.app,3,1,&state)==ZARC_OK && state==ZARC_FAULT);
    ZARC_TEST_CHECK(f.log[5]==13 && f.log[6]==12);
    ZARC_TEST_CHECK(zarc_native_resume(&f.app,3)==ZARC_INVALID);
    ZARC_TEST_CHECK(zarc_native_access(&f.app,2,1,0)==ZARC_DENIED);
    ZARC_TEST_CHECK(send(&f,4,5,2,21,42,false)==ZARC_OK && zarc_native_run_next(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(f.events[f.n-1]==42);
    ZARC_TEST_CHECK(send(&f,4,5,3,21,43,false)==ZARC_OK); ZARC_TEST_CHECK(zarc_native_queue_cancel(&f.q)==ZARC_OK);
    ZARC_TEST_CHECK(!f.q.count && f.q.cancelled==1 && send(&f,4,5,4,21,44,false)==ZARC_UNKNOWN);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK && f.app.epoch==2); f.bad=0;
    ZARC_TEST_CHECK(zarc_native_start(&f.app)==ZARC_OK && send(&f,1,2,1,21,11,false)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_run_next(&f.q)==ZARC_OK); ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    setup(&f,a); f.stop_bad=3;
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(f.app.started && f.app.faulted);
    /* Stop failure at 3 must retain 2 and 1 until retry. */
    ZARC_TEST_CHECK(f.used==8 && f.log[5]==15 && f.log[6]==14 && f.log[7]==13);
    f.stop_bad=0;
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK && !f.app.started);
    ZARC_TEST_CHECK(f.log[8]==13 && f.log[9]==12 && f.log[10]==11);
    setup(&f,a);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    const struct zarc_native_lifecycle_policy invalid={limits,4,ZARC_NATIVE_CONTAIN_DEPENDENTS};
    struct zarc_native_transition_report startup={0}; f.slow_start=2;
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.app,&invalid,&startup)==ZARC_INVALID && !startup.count);
    ZARC_TEST_CHECK(zarc_native_start_checked(&f.app,&policy,&startup)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(startup.count==4 && startup.records[0].service==1 && startup.records[0].result==ZARC_OK);
    ZARC_TEST_CHECK(startup.records[1].service==2 && startup.records[1].result==ZARC_EXPIRED &&
           startup.records[1].callback_succeeded && startup.records[1].timing_valid);
    ZARC_TEST_CHECK(!f.app.started && f.app.faulted && zarc_native_stop(&f.app)==ZARC_OK);
    f.slow_start=0; ZARC_TEST_CHECK(zarc_native_start_checked(&f.app,&policy,&startup)==ZARC_OK);
    struct zarc_native_request_link link={0}; struct zarc_native_request_outcome result={0};
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.app,7,11,1,2,1,&a[1],request_handler)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.app,7,11,1,2,0,&a[1],request_handler)==ZARC_OK);
    struct zarc_request request={1,1,42,0,7,1,f.clock+10,11}; uint8_t wire[ZARC_WIRE_SIZE];
    ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    unsigned n=f.n;
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,12,true,wire,sizeof wire,&result)==ZARC_DENIED && f.n==n);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,false,wire,sizeof wire,&result)==ZARC_DENIED && f.n==n);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_OK && f.n==n+1 && result.handler_status==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_OK && f.n==n+1);
    request.value=43; ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_CONFLICT && f.n==n+1);
    request.id=2; request.valid_until_ms=f.clock-1; ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_EXPIRED && f.n==n+1);
    request.valid_until_ms=f.clock+10; ZARC_TEST_CHECK(zarc_encode(&request,wire,sizeof wire)==ZARC_OK); f.bad=2;
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_UNKNOWN && f.n==n+2 && result.handler_status==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_EXPIRED && f.n==n+2);
    result.retained=false;
    ZARC_TEST_CHECK(zarc_native_request_outcome_read(&link,11,true,7,1,&result)==ZARC_UNKNOWN && !result.retained);
    ZARC_TEST_CHECK(zarc_native_request_outcome_read(&link,12,true,7,2,&result)==ZARC_DENIED);
    ZARC_TEST_CHECK(zarc_native_request_outcome_read(&link,11,true,7,2,&result)==ZARC_UNKNOWN && result.retained && result.id==2);
    ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK && zarc_native_start(&f.app)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_outcome_read(&link,11,true,7,2,&result)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_request_invoke(&link,11,true,wire,sizeof wire,&result)==ZARC_UNAVAILABLE);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.app,7,11,1,2,0,&a[1],request_handler)==ZARC_CONFLICT);
    ZARC_TEST_CHECK(zarc_native_request_open(&link,&f.app,8,11,1,2,0,&a[1],request_handler)==ZARC_OK);
    ZARC_TEST_CHECK(zarc_native_request_close(&link)==ZARC_OK); ZARC_TEST_CHECK(zarc_native_stop(&f.app)==ZARC_OK);
    printf("native queue: bounded ordering, saturation/retry, gap/snapshot, expiry, scoped failure, cancellation, epoch recovery, teardown retry PASS; storage=%zu\n",sizeof f.q);
    return 0;
}
