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
static struct zarc_native_queue dispatch_queue;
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
    CHECK(zarc_native_compose(&runtime)==ZARC_OK);
    CHECK(zarc_native_queue_init(&dispatch_queue,&runtime,4,4)==ZARC_OK);
    CHECK(zarc_native_start(&runtime)==ZARC_OK && starts==12);
    CHECK(zarc_native_access(&runtime,1,1,42)==ZARC_DENIED && k_sem_take(&sink_resource,K_NO_WAIT)!=0);
    struct envelope item={0};
    for (unsigned i=0;i<4;++i) CHECK(k_msgq_put(&events,&item,K_NO_WAIT)==0);
    CHECK(k_msgq_num_used_get(&events)==4 && k_msgq_put(&events,&item,K_NO_WAIT)!=0);
    k_msgq_purge(&events);
    struct zarc_native_observation observation={.version=1,.epoch=runtime.epoch,.generation=1,
        .tick=k_uptime_get_32(),.value=42,.producer="source"};
    release_event.source=1; release_event.destination=2; release_event.resource=0;
    CHECK(zarc_native_observation_encode(&observation,release_event.wire,sizeof release_event.wire,&release_event.length)==ZARC_OK);
    k_timer_start(&release_timer,K_MSEC(10),K_NO_WAIT);
    CHECK(k_msgq_get(&events,&item,K_SECONDS(1))==0 && !atomic_get(&enqueue_failed));
    CHECK(zarc_native_enqueue(&dispatch_queue,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_OK);
    CHECK(zarc_native_run_next(&dispatch_queue)==ZARC_OK && dispatch_queue.high_water==1);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0 && runtime.delivered==1 && runtime.timing.samples==1);
    CHECK(zarc_native_dispatch(&runtime,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_UNKNOWN);
    CHECK(zarc_native_enqueue(&dispatch_queue,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_CONFLICT);
    CHECK(zarc_native_pause(&runtime,1)==ZARC_CONFLICT && zarc_native_pause(&runtime,2)==ZARC_OK);
    CHECK(zarc_native_resume(&runtime,2)==ZARC_OK);
    zarc_native_queue_cancel(&dispatch_queue);
    CHECK(zarc_native_stop(&runtime)==ZARC_OK && stops==21 && runtime.epoch==2);
    printk("ZARC-NATIVE-APP runtime_bytes=%u queue_capacity=4 elapsed_ms=%u\n",(unsigned)sizeof runtime,(unsigned)runtime.timing.max_elapsed_ms);
    printk("ZARC-NATIVE-APP dispatch_queue_bytes=%u high_water=%u refused=%u\n",
        (unsigned)sizeof dispatch_queue,(unsigned)dispatch_queue.high_water,(unsigned)dispatch_queue.refused);
    size_t unused=0;
    if (k_thread_stack_space_get(k_current_get(),&unused)==0) printk("ZARC-NATIVE-APP stack_unused=%u\n",(unsigned)unused);
    printk("ZARC-NATIVE-APP PASS\n"); return 0;
}
