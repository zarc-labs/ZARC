/* SPDX-License-Identifier: MIT */
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include "zarc/native_queue.h"
#define CHECK(x) do { if (!(x)) { printk("ZARC-NATIVE-APP FAIL %u\n",(unsigned)__LINE__); return 1; } } while (0)
struct envelope { uint32_t source,destination; uint8_t resource; size_t length; uint8_t wire[72]; };
K_MSGQ_DEFINE(events,sizeof(struct envelope),4,_Alignof(struct envelope));
K_SEM_DEFINE(sink_resource,0,1);
static struct zarc_native_app runtime;
static struct zarc_native_queue pending;
static struct zarc_native_start_report startup;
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
int main(void) {
    const struct zarc_native_descriptor source={.id=1,.abi=1,.deadline_ms=1000,.producer="source",.resources=1,.mandatory=true,
        .context=&source_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    const struct zarc_native_descriptor sink={.id=2,.abi=1,.deadline_ms=1000,.producer="sink",.resources=2,.mandatory=true,
        .dependency_count=1,.dependencies={1},.context=&sink_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    CHECK(zarc_native_init(&runtime,2,3,NULL,clock_ms,broker)==ZARC_OK);
    CHECK(zarc_native_register(&runtime,&sink)==ZARC_OK);
    CHECK(zarc_native_register(&runtime,&source)==ZARC_OK);
    CHECK(zarc_native_route_add(&runtime,1,2,0)==ZARC_OK);
    /* Existing fixture capacities and one-second wait are test inputs, not
     * approved production budgets. Reserve the complete local route queue. */
    const struct zarc_native_start_limit start_limits[]={{1,1000},{2,1000}};
    const struct zarc_native_queue_limit queue_limits[]={{1,2,0,4}};
    CHECK(zarc_native_compose(&runtime)==ZARC_OK);
    CHECK(zarc_native_queue_init(&pending,&runtime,4,queue_limits,1)==ZARC_OK);
    CHECK(zarc_native_start_bounded(&runtime,start_limits,2,&startup)==ZARC_OK && starts==12);
    for (uint8_t i=0;i<startup.count;++i) {
        const struct zarc_native_start_sample *sample=&startup.samples[i];
        printk("ZARC-NATIVE-APP startup id=%u release_ms=%u complete_ms=%u deadline_ms=%u result=%u\n",
            (unsigned)sample->id,(unsigned)sample->release_ms,(unsigned)sample->complete_ms,
            (unsigned)sample->deadline_ms,(unsigned)sample->result);
    }
    CHECK(zarc_native_access(&runtime,1,1,42)==ZARC_DENIED && k_sem_take(&sink_resource,K_NO_WAIT)!=0);
    struct envelope item={0};
    for (unsigned i=0;i<4;++i) CHECK(k_msgq_put(&events,&item,K_NO_WAIT)==0);
    CHECK(k_msgq_num_used_get(&events)==4 && k_msgq_put(&events,&item,K_NO_WAIT)!=0);
    k_msgq_purge(&events);
    struct zarc_native_observation observation={.version=1,.epoch=runtime.epoch,.generation=1,
        .tick=k_uptime_get_32(),.value=42,.quality=1,.producer="source"};
    release_event.source=1; release_event.destination=2; release_event.resource=0;
    CHECK(zarc_native_observation_encode(&observation,release_event.wire,sizeof release_event.wire,&release_event.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&pending,1,2,0,release_event.wire,release_event.length)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0);
    observation.generation=2; observation.tick=k_uptime_get_32();
    CHECK(zarc_native_observation_encode(&observation,release_event.wire,sizeof release_event.wire,&release_event.length)==ZARC_OK);
    k_timer_start(&release_timer,K_MSEC(10),K_NO_WAIT);
    CHECK(k_msgq_get(&events,&item,K_SECONDS(1))==0 && !atomic_get(&enqueue_failed));
    CHECK(zarc_native_queue_submit(&pending,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_OK);
    CHECK(zarc_native_queue_dispatch(&pending)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0 && runtime.delivered==2 && runtime.timing.samples==2);
    CHECK(zarc_native_queue_submit(&pending,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_UNKNOWN);
    struct zarc_native_observation latest={0};
    CHECK(zarc_native_queue_observe(&pending,1,2,0,&latest)==ZARC_UNAVAILABLE);
    observation.generation=3; observation.tick=k_uptime_get_32();
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&pending,1,2,0,item.wire,item.length)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0);
    for (unsigned i=4;i<=8;++i) {
        observation.generation=i; observation.tick=k_uptime_get_32();
        CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
        CHECK(zarc_native_queue_submit(&pending,1,2,0,item.wire,item.length)==(i==8?ZARC_FULL:ZARC_OK));
    }
    CHECK(pending.high_water==4 && pending.dropped==1 && pending.canceled==4 && !pending.count);
    CHECK(zarc_native_queue_observe(&pending,1,2,0,&latest)==ZARC_UNAVAILABLE);
    observation.generation=9; observation.tick=k_uptime_get_32();
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&pending,1,2,0,item.wire,item.length)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0);
    CHECK(zarc_native_queue_cancel(&pending)==ZARC_OK);
    CHECK(zarc_native_pause(&runtime,1)==ZARC_CONFLICT && zarc_native_pause(&runtime,2)==ZARC_OK);
    CHECK(zarc_native_resume(&runtime,2)==ZARC_OK);
    CHECK(zarc_native_queue_observe(&pending,1,2,0,&latest)==ZARC_UNAVAILABLE);
    k_timer_stop(&release_timer); k_msgq_purge(&events);
    CHECK(zarc_native_stop(&runtime)==ZARC_OK && stops==21 && runtime.epoch==2);
    CHECK(zarc_native_queue_reset(&pending)==ZARC_OK);
    starts=stops=0;
    CHECK(zarc_native_start_bounded(&runtime,start_limits,2,&startup)==ZARC_OK && starts==12);
    CHECK(zarc_native_queue_snapshot(&pending,1,2,0,item.wire,item.length)==ZARC_UNKNOWN);
    observation.epoch=runtime.epoch; observation.generation=1; observation.tick=k_uptime_get_32();
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&pending,1,2,0,item.wire,item.length)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0);
    CHECK(zarc_native_queue_cancel(&pending)==ZARC_OK && zarc_native_stop(&runtime)==ZARC_OK && stops==21);
    printk("ZARC-NATIVE-APP runtime_bytes=%u queue_capacity=4 elapsed_ms=%u\n",(unsigned)sizeof runtime,(unsigned)runtime.timing.max_elapsed_ms);
    printk("ZARC-NATIVE-APP dispatch_queue_bytes=%u high_water=%u dropped=%u canceled=%u expired=%u misses=%u\n",
        (unsigned)sizeof pending,(unsigned)pending.high_water,(unsigned)pending.dropped,
        (unsigned)pending.canceled,(unsigned)pending.expired,(unsigned)runtime.timing.misses);
    CHECK(pending.sample_valid);
    printk("ZARC-NATIVE-APP last_dispatch epoch=%u generation=%u release_ms=%u dispatch_ms=%u complete_ms=%u deadline_ms=%u result=%u\n",
        (unsigned)pending.last_sample.epoch,(unsigned)pending.last_sample.generation,(unsigned)pending.last_sample.release_ms,
        (unsigned)pending.last_sample.dispatch_ms,(unsigned)pending.last_sample.complete_ms,(unsigned)pending.last_sample.deadline_ms,
        (unsigned)pending.last_sample.result);
    size_t unused=0;
    if (k_thread_stack_space_get(k_current_get(),&unused)==0) printk("ZARC-NATIVE-APP stack_unused=%u\n",(unsigned)unused);
    printk("ZARC-NATIVE-APP PASS\n"); return 0;
}
