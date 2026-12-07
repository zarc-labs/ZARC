/* SPDX-License-Identifier: MIT */
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include "zarc/native_app.h"
#define CHECK(x) do { if (!(x)) { printk("ZARC-NATIVE-APP FAIL %u\n",(unsigned)__LINE__); return 1; } } while (0)
struct envelope { uint32_t source,destination; uint8_t resource; size_t length; uint8_t wire[72]; };
K_MSGQ_DEFINE(events,sizeof(struct envelope),4,_Alignof(struct envelope));
K_SEM_DEFINE(sink_resource,0,1);
static struct zarc_native_app runtime;
static struct zarc_native_transition_report lifecycle;
static struct envelope release_event;
static atomic_t enqueue_failed;
static unsigned starts,stops;
static unsigned source_id=1,sink_id=2;
static uint32_t clock_ms(void *p) { (void)p; return k_uptime_get_32(); }
static int broker(void *p,uint8_t resource,uint32_t value) {
    (void)p;
    if (resource!=1 || value!=42) return 1;
    k_sem_give(&sink_resource); return 0;
}
static int start(void *p) { starts=starts*10+*(unsigned*)p; return 0; }
static int stop(void *p) { stops=stops*10+*(unsigned*)p; return 0; }
static int change(void *p) { (void)p; return 0; }
static int event(void *p,const struct zarc_native_observation *o) {
    unsigned id=*(unsigned*)p;
    if (id!=2 || zarc_native_access(&runtime,1,0,0)!=ZARC_DENIED) return 1;
    return zarc_native_access(&runtime,id,1,(uint32_t)o->value)!=ZARC_OK;
}
static void timer_expired(struct k_timer *timer) {
    (void)timer;
    if (k_msgq_put(&events,&release_event,K_NO_WAIT)) atomic_set(&enqueue_failed,1);
}
K_TIMER_DEFINE(release_timer,timer_expired,NULL);
static void report_lifecycle(void) {
    for (size_t i=0;i<lifecycle.count;++i) {
        const struct zarc_native_transition_sample *s=&lifecycle.samples[i];
        printk("ZARC-NATIVE-APP TRANSITION id=%u kind=%u release_ms=%u complete_ms=%u deadline_ms=%u callback=%d valid=%u met=%u\n",
            (unsigned)s->id,(unsigned)s->kind,(unsigned)s->release_ms,(unsigned)s->complete_ms,
            (unsigned)s->deadline_ms,s->callback_result,(unsigned)s->clock_valid,(unsigned)s->deadline_met);
    }
}
int main(void) {
    const struct zarc_native_descriptor source={.id=1,.abi=1,.deadline_ms=1000,.producer="source",.resources=1,.mandatory=true,
        .context=&source_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    const struct zarc_native_descriptor sink={.id=2,.abi=1,.deadline_ms=1000,.producer="sink",.resources=2,.mandatory=true,
        .dependency_count=1,.dependencies={1},.context=&sink_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    /* Reuse this fixture's existing deadline value for the transition tests;
     * this is a harness choice, not an allocated product deadline. */
    const struct zarc_native_lifecycle_budget budget[]={
        {source.id,source.deadline_ms,source.deadline_ms,source.deadline_ms,source.deadline_ms},
        {sink.id,sink.deadline_ms,sink.deadline_ms,sink.deadline_ms,sink.deadline_ms}};
    CHECK(zarc_native_init(&runtime,2,3,NULL,clock_ms,broker)==ZARC_OK);
    CHECK(zarc_native_register(&runtime,&sink)==ZARC_OK);
    CHECK(zarc_native_register(&runtime,&source)==ZARC_OK);
    CHECK(zarc_native_route_add(&runtime,1,2,0)==ZARC_OK);
    CHECK(zarc_native_compose(&runtime)==ZARC_OK);
    CHECK(zarc_native_transition(&runtime,ZARC_NATIVE_START,0,budget,2,&lifecycle)==ZARC_OK && starts==12);
    CHECK(lifecycle.count==2 && lifecycle.samples[0].id==1 && lifecycle.samples[1].id==2);
    report_lifecycle();
    CHECK(zarc_native_access(&runtime,1,1,42)==ZARC_DENIED && k_sem_take(&sink_resource,K_NO_WAIT)!=0);
    struct envelope item={0};
    for (unsigned i=0;i<4;++i) CHECK(k_msgq_put(&events,&item,K_NO_WAIT)==0);
    CHECK(k_msgq_num_used_get(&events)==4 && k_msgq_put(&events,&item,K_NO_WAIT)!=0);
    printk("ZARC-NATIVE-APP queue_high_water=%u queue_refused=1\n",(unsigned)k_msgq_num_used_get(&events));
    k_msgq_purge(&events);
    struct zarc_native_observation observation={.version=1,.epoch=runtime.epoch,.generation=1,
        .tick=k_uptime_get_32(),.value=42,.producer="source"};
    release_event.source=1; release_event.destination=2; release_event.resource=0;
    CHECK(zarc_native_observation_encode(&observation,release_event.wire,sizeof release_event.wire,&release_event.length)==ZARC_OK);
    k_timer_start(&release_timer,K_MSEC(10),K_NO_WAIT);
    CHECK(k_msgq_get(&events,&item,K_SECONDS(1))==0 && !atomic_get(&enqueue_failed));
    CHECK(zarc_native_dispatch_timed(&runtime,item.source,item.destination,item.resource,item.wire,item.length,budget,2,&lifecycle)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0 && runtime.delivered==1 && runtime.timing.samples==1);
    CHECK(zarc_native_dispatch_timed(&runtime,item.source,item.destination,item.resource,item.wire,item.length,budget,2,&lifecycle)==ZARC_UNKNOWN);
    CHECK(zarc_native_transition(&runtime,ZARC_NATIVE_PAUSE,1,budget,2,&lifecycle)==ZARC_CONFLICT);
    CHECK(zarc_native_transition(&runtime,ZARC_NATIVE_PAUSE,2,budget,2,&lifecycle)==ZARC_OK && lifecycle.count==1);
    report_lifecycle();
    CHECK(zarc_native_transition(&runtime,ZARC_NATIVE_RESUME,2,budget,2,&lifecycle)==ZARC_OK && lifecycle.count==1);
    report_lifecycle();
    CHECK(zarc_native_transition(&runtime,ZARC_NATIVE_STOP,0,budget,2,&lifecycle)==ZARC_OK && stops==21 && runtime.epoch==2);
    CHECK(lifecycle.count==2 && lifecycle.samples[0].id==2 && lifecycle.samples[1].id==1);
    report_lifecycle();
    printk("ZARC-NATIVE-APP runtime_bytes=%u queue_capacity=4 elapsed_ms=%u\n",(unsigned)sizeof runtime,(unsigned)runtime.timing.max_elapsed_ms);
    size_t unused=0;
    if (k_thread_stack_space_get(k_current_get(),&unused)==0) printk("ZARC-NATIVE-APP stack_unused=%u\n",(unsigned)unused);
    printk("ZARC-NATIVE-APP PASS\n"); return 0;
}
