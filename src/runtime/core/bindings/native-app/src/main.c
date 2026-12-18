/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include "zarc/native_queue.h"
#include "zarc/redundant_observation.h"
#include "zarc/replica_observation.h"
#include "zarc/periodic_supervision.h"
#include "zarc/scheduling.h"
#include "zarc/zephyr_work_buffer.h"
#include "zarc/zephyr_host_outbox.h"
#include "zarc_native_configuration.h"
#define CHECK(x) do { if (!(x)) { printk("ZARC-NATIVE-APP FAIL %u\n",(unsigned)__LINE__); return 1; } } while (0)
struct envelope { uint32_t source,destination; uint8_t resource; size_t length; uint8_t wire[72]; };
K_MSGQ_DEFINE(events,sizeof(struct envelope),4,_Alignof(struct envelope));
K_SEM_DEFINE(sink_resource,0,1);
K_SEM_DEFINE(release_sample_ready,0,1);
static struct zarc_native_app runtime;
static struct zarc_native_queue dispatch_queue;
static struct zarc_native_transition_report transitions;
static struct envelope release_event;
static atomic_t enqueue_failed;
static atomic_t release_count, release_in_isr;
/* Published by the one-shot timer before giving release_sample_ready. The
 * timer callback is ISR context, so this shared scalar uses the same atomic
 * access as the neighbouring ingress flags; never a plain scalar read. */
static atomic_t release_ingress_cycles;
static unsigned starts,stops;
static unsigned source_id=1,sink_id=2;
K_MSGQ_DEFINE(host_events,sizeof(struct zarc_native_observation),3,_Alignof(struct zarc_native_observation));
static struct zarc_host_outbox host_outbox;
static bool host_export_enabled;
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
    if (zarc_native_access(&runtime,id,1,(uint32_t)o->value)!=ZARC_OK) return 1;
    if (host_export_enabled) (void)zarc_host_outbox_offer(&host_outbox,o);
    return 0;
}
static void timer_expired(struct k_timer *timer) {
    (void)timer;
    const uint32_t begin=k_cycle_get_32();
    const int result=k_msgq_put(&events,&release_event,K_NO_WAIT);
    atomic_set(&release_ingress_cycles,(atomic_val_t)(k_cycle_get_32()-begin));
    atomic_set(&enqueue_failed,result!=0);
    atomic_set(&release_in_isr,k_is_in_isr());
    atomic_inc(&release_count);
    k_sem_give(&release_sample_ready);
}
K_TIMER_DEFINE(release_timer,timer_expired,NULL);
/* This fixture deliberately leaves the monitored context inactive or
 * unfinished. A distinct Zephyr timer callback owns polling while the
 * main thread is blocked. Handoff is serialized by the one-shot timer and
 * semaphore; no concurrent monitor mutation is allowed. */
K_SEM_DEFINE(supervision_done,0,1);
static struct zarc_periodic monitored;
static struct zarc_periodic_supervisor supervisor;
static uint32_t reaction_epoch,reaction_faults,reaction_tick;
static enum zarc_result supervision_result;
static bool supervision_in_isr;
static void record_reaction(void *unused,uint32_t epoch,uint32_t faults)
{
    (void)unused;
    reaction_epoch=epoch; reaction_faults=faults; reaction_tick=k_uptime_get_32();
}
static void supervision_expired(struct k_timer *timer)
{
    (void)timer;
    supervision_in_isr=k_is_in_isr();
    supervision_result=zarc_periodic_supervise(&supervisor,&monitored,k_uptime_get_32(),record_reaction,NULL);
    k_sem_give(&supervision_done);
}
K_TIMER_DEFINE(supervision_timer,supervision_expired,NULL);
static int test_independent_supervision(void)
{
    for (uint32_t epoch=1;epoch<=2;++epoch) {
        uint32_t start=k_uptime_get_32();
        /* Second case has an admitted activation that never completes. */
        CHECK(zarc_periodic_init(&monitored,epoch,start-(epoch==2?10u:0u),10,2,5)==ZARC_OK);
        if (epoch==2) CHECK(zarc_periodic_begin(&monitored,epoch,start)==ZARC_OK);
        reaction_faults=0; reaction_epoch=0; supervision_in_isr=false;
        k_timer_start(&supervision_timer,K_MSEC(30),K_NO_WAIT);
        CHECK(k_sem_take(&supervision_done,K_SECONDS(1))==0);
        CHECK(supervision_in_isr && supervision_result==ZARC_UNAVAILABLE && reaction_epoch==epoch);
        CHECK(reaction_faults==(epoch==1?(ZARC_PERIODIC_LIVENESS|ZARC_PERIODIC_DEADLINE):ZARC_PERIODIC_DEADLINE));
        CHECK(reaction_tick-start<=1000u);
        printk("ZARC-NATIVE-APP supervision epoch=%u faults=%u elapsed_ms=%u\n",
            (unsigned)epoch,(unsigned)reaction_faults,(unsigned)(reaction_tick-start));
    }
    return 0;
}
static struct zarc_zephyr_buffer_executor buffer_executor;
static struct k_work buffer_blocker;
static struct k_work_sync buffer_blocker_sync;
static bool buffer_blocker_submitted;
K_SEM_DEFINE(buffer_blocker_started,0,1);
K_SEM_DEFINE(buffer_blocker_release,0,1);
static bool buffer_callback_ok;
static unsigned buffer_callbacks;

static void block_buffer_queue(struct k_work *work)
{
    (void)work;
    k_sem_give(&buffer_blocker_started);
    (void)k_sem_take(&buffer_blocker_release,K_SECONDS(2));
}
static void buffer_callback(void *context,uint8_t *bytes,size_t size)
{
    struct zarc_zephyr_buffer_executor *executor=context;
    struct zarc_buffer_ticket ticket;
    uint8_t *other;
    buffer_callback_ok=size==ZARC_WORK_BUFFER_SIZE && bytes[0]==42 &&
        zarc_zephyr_buffer_acquire(executor,&ticket,&other)==ZARC_DENIED;
    ++buffer_callbacks;
    bytes[0]=43;
}
static int native_buffer_test(void)
{
    struct zarc_buffer_ticket tickets[ZARC_WORK_BUFFER_COUNT], extra, reused;
    struct zarc_buffer_completion completion;
    uint8_t *bytes;
    CHECK(zarc_zephyr_buffer_init(&buffer_executor,&k_sys_work_q)==ZARC_OK);
    for (size_t i=0;i<ZARC_WORK_BUFFER_COUNT;++i) {
        CHECK(zarc_zephyr_buffer_acquire(&buffer_executor,&tickets[i],&bytes)==ZARC_OK);
        bytes[0]=42;
    }
    CHECK(zarc_zephyr_buffer_acquire(&buffer_executor,&extra,&bytes)==ZARC_FULL);
    k_work_init(&buffer_blocker,block_buffer_queue);
    CHECK(k_work_submit(&buffer_blocker)>=0);
    buffer_blocker_submitted=true;
    CHECK(k_sem_take(&buffer_blocker_started,K_SECONDS(1))==0);
    CHECK(zarc_zephyr_buffer_submit(&buffer_executor,tickets[0],buffer_callback,&buffer_executor)==ZARC_OK);
    CHECK(zarc_zephyr_buffer_acquire(&buffer_executor,&extra,&bytes)==ZARC_FULL);
    enum zarc_result result=zarc_zephyr_buffer_finish(&buffer_executor,tickets[0],true,&completion);
    k_sem_give(&buffer_blocker_release);
    (void)k_work_flush(&buffer_blocker,&buffer_blocker_sync);
    buffer_blocker_submitted=false;
    CHECK(result==ZARC_OK && completion.outcome==ZARC_WORK_CANCELLED &&
        completion.cancellation_requested && buffer_callbacks==0);
    CHECK(zarc_zephyr_buffer_acquire(&buffer_executor,&reused,&bytes)==ZARC_OK &&
        reused.slot==tickets[0].slot && reused.generation!=tickets[0].generation && bytes[0]==0);
    CHECK(zarc_zephyr_buffer_finish(&buffer_executor,tickets[0],true,&completion)==ZARC_UNKNOWN);
    bytes[0]=42;
    CHECK(zarc_zephyr_buffer_submit(&buffer_executor,reused,buffer_callback,&buffer_executor)==ZARC_OK);
    CHECK(zarc_zephyr_buffer_finish(&buffer_executor,reused,false,&completion)==ZARC_OK &&
        completion.outcome==ZARC_WORK_COMPLETED && !completion.cancellation_requested &&
        buffer_callback_ok && buffer_callbacks==1);
    for (size_t i=1;i<ZARC_WORK_BUFFER_COUNT;++i)
        CHECK(zarc_zephyr_buffer_release_reserved(&buffer_executor,tickets[i])==ZARC_OK);
    printk("ZARC-RT-020 native buffer ownership and cancellation PASS\n");
    return 0;
}
K_THREAD_STACK_DEFINE(host_stack,2048);
static struct k_thread host_thread;
static bool host_thread_created;
K_SEM_DEFINE(host_waiting,0,1);
K_SEM_DEFINE(host_available,0,1);
static struct zarc_native_observation host_received[4];
static unsigned host_count;
static bool host_worker_ok;
static void host_transport_worker(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    if (zarc_host_outbox_take(&host_outbox,&host_received[0],K_SECONDS(2))!=ZARC_OK) return;
    host_count=1;
    /* A disconnected or slow host blocks only this transport context. */
    k_sem_give(&host_waiting);
    if (k_sem_take(&host_available,K_SECONDS(2))!=0) return;
    while (host_count<4) {
        if (zarc_host_outbox_take(&host_outbox,&host_received[host_count],K_SECONDS(1))!=ZARC_OK)
            return;
        ++host_count;
    }
    host_worker_ok=true;
}
static int local_during_host_outage(struct zarc_native_observation observation)
{
    CHECK(zarc_host_outbox_init(&host_outbox,&host_events)==ZARC_OK);
    host_export_enabled=true;
    k_thread_create(&host_thread,host_stack,K_THREAD_STACK_SIZEOF(host_stack),
        host_transport_worker,NULL,NULL,NULL,K_PRIO_PREEMPT(1),0,K_NO_WAIT);
    host_thread_created=true;
    const uint32_t baseline=runtime.delivered;
    const uint32_t prior_misses=runtime.timing.misses;
    uint32_t max_elapsed=0;
    /* Existing virtual fixture's 1000 ms response allocation, expressed in us.
     * Bracket elapsed is a conservative execution upper bound including
     * preemption; not CPU execution time or a product allocation. */
    const struct zarc_schedule_task local_budget={.id=2,.priority=0,.period=1000000,
        .deadline=1000000,.execution=1000000};
    struct zarc_schedule_evidence local_evidence={0};
    for (uint32_t i=0;i<6;++i) {
        const uint32_t release_cycles=k_cycle_get_32();
        observation.generation=9+i;
        observation.tick=k_uptime_get_32();
        uint8_t bytes[72]; size_t length=0;
        CHECK(zarc_native_observation_encode(&observation,bytes,sizeof bytes,&length)==ZARC_OK);
        CHECK(zarc_native_enqueue(&dispatch_queue,1,2,0,bytes,length)==ZARC_OK);
        const uint32_t dispatch_cycles=k_cycle_get_32();
        CHECK(zarc_native_run_next(&dispatch_queue)==ZARC_OK);
        CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0);
        const uint32_t end_cycles=k_cycle_get_32();
        const uint32_t elapsed=k_uptime_get_32()-observation.tick;
        const uint64_t response_us=(k_cyc_to_ns_floor64(end_cycles-release_cycles)+999u)/1000u;
        const uint64_t execution_us=(k_cyc_to_ns_floor64(end_cycles-dispatch_cycles)+999u)/1000u;
        CHECK(response_us<=UINT32_MAX && execution_us<=UINT32_MAX);
        CHECK(zarc_schedule_observe(&local_budget,&local_evidence,runtime.epoch,
            (uint32_t)response_us,(uint32_t)execution_us)==ZARC_OK);
        if (elapsed>max_elapsed) max_elapsed=elapsed;
        CHECK(elapsed<=1000u);
        if (!i) CHECK(k_sem_take(&host_waiting,K_SECONDS(1))==0);
    }
    CHECK(runtime.delivered==baseline+6 && runtime.timing.misses==prior_misses);
    CHECK(local_evidence.samples==6 && !local_evidence.deadline_misses && !local_evidence.execution_overruns);
    printk("ZARC-RT-004 independent function=%u epoch=%u response_us=%u bracket_us=%u samples=%u virtual fixture\n",
        (unsigned)local_evidence.id,(unsigned)local_evidence.epoch,
        (unsigned)local_evidence.maximum_response,(unsigned)local_evidence.maximum_execution,
        (unsigned)local_evidence.samples);
    CHECK(host_outbox.offered==6 && host_outbox.accepted==4 && host_outbox.dropped==2);
    CHECK(k_msgq_num_used_get(&host_events)==3);
    /* Only after all local work has completed does the host become available. */
    k_sem_give(&host_available);
    CHECK(k_thread_join(&host_thread,K_SECONDS(2))==0);
    host_thread_created=false;
    CHECK(host_worker_ok && host_count==4 && !k_msgq_num_used_get(&host_events));
    for (uint32_t i=0;i<4;++i)
        CHECK(host_received[i].generation==9+i && host_received[i].epoch==runtime.epoch);
    host_export_enabled=false;
    printk("ZARC-RT-004 local=%u host_dropped=%u max_local_ms=%u virtual fixture\n",
        (unsigned)(runtime.delivered-baseline),(unsigned)host_outbox.dropped,(unsigned)max_elapsed);
    return 0;
}
/* Two actual native contexts, bounded handoff using the kernel queue.
 * No physical core placement or hardware lockstep claim. */
struct replica_sample { uint8_t slot; uint32_t value; };
K_MSGQ_DEFINE(replica_events,sizeof(struct replica_sample),2,_Alignof(struct replica_sample));
K_THREAD_STACK_DEFINE(replica_stack_a,1024);
K_THREAD_STACK_DEFINE(replica_stack_b,1024);
static struct k_thread replica_thread_a,replica_thread_b;
static bool replica_a_created,replica_b_created;
static atomic_t replica_submit_failed;
static void replica_worker(void *arg,void *unused1,void *unused2)
{
    (void)unused1; (void)unused2;
    const uint8_t slot=*(const uint8_t *)arg;
    volatile uint32_t input=42;
    const struct replica_sample sample={slot,input*256u};
    if (k_msgq_put(&replica_events,&sample,K_NO_WAIT)!=0) {
        atomic_set(&replica_submit_failed,1);
        printk("ZARC-NATIVE-APP replica handoff FAIL slot=%u\n",(unsigned)slot);
    }
}
static int native_replica_and_path(void)
{
    static uint8_t ids[]={0,1};
    atomic_clear(&replica_submit_failed);
    struct zarc_replica_pair pair={0};
    struct zarc_redundant_receiver receiver={0};
    uint32_t result=0;
    const uint32_t started=k_uptime_get_32();
    CHECK(started<=UINT32_MAX-2000u);
    CHECK(zarc_replica_open(&pair,1,true)==ZARC_OK);
    CHECK(zarc_replica_begin(&pair,1,started,started+2000u)==ZARC_OK);
    k_thread_create(&replica_thread_a,replica_stack_a,K_THREAD_STACK_SIZEOF(replica_stack_a),
        replica_worker,&ids[0],NULL,NULL,K_PRIO_PREEMPT(1),0,K_NO_WAIT);
    replica_a_created=true;
    k_thread_create(&replica_thread_b,replica_stack_b,K_THREAD_STACK_SIZEOF(replica_stack_b),
        replica_worker,&ids[1],NULL,NULL,K_PRIO_PREEMPT(1),0,K_NO_WAIT);
    replica_b_created=true;
    for (unsigned i=0;i<2;++i) {
        struct replica_sample sample;
        CHECK(k_msgq_get(&replica_events,&sample,K_SECONDS(1))==0);
        CHECK(zarc_replica_submit(&pair,sample.slot,1,1,sample.value,k_uptime_get_32())==ZARC_OK);
    }
    CHECK(k_thread_join(&replica_thread_a,K_SECONDS(1))==0);
    replica_a_created=false;
    CHECK(k_thread_join(&replica_thread_b,K_SECONDS(1))==0);
    replica_b_created=false;
    CHECK(!atomic_get(&replica_submit_failed));
    const uint32_t now=k_uptime_get_32();
    CHECK(zarc_replica_finish(&pair,now,&result)==ZARC_OK && result==10752u);
    CHECK(zarc_redundant_open(&receiver,1,1000,true)==ZARC_OK);
    CHECK(zarc_redundant_path(&receiver,0,true)==ZARC_OK);
    CHECK(zarc_redundant_path(&receiver,1,true)==ZARC_OK);
    struct zarc_path_observation observation={1,1,now,result},out={0};
    bool deliver=false;
    CHECK(zarc_redundant_receive(&receiver,0,&observation,now,true,&deliver)==ZARC_OK && deliver);
    CHECK(zarc_redundant_receive(&receiver,1,&observation,now,true,&deliver)==ZARC_OK && !deliver);
    CHECK(zarc_redundant_path(&receiver,0,false)==ZARC_OK);
    CHECK(zarc_redundant_read(&receiver,now,&out)==ZARC_OK && out.value==result);
    CHECK(zarc_redundant_path(&receiver,1,false)==ZARC_OK);
    CHECK(zarc_redundant_read(&receiver,now,&out)==ZARC_UNAVAILABLE);
    printk("ZARC-NATIVE-APP replica and path observation PASS\n");
    return 0;
}
/* All resources belong to this isolated fixture. Retain static storage if a
 * cleanup operation refuses; never claim an unsuccessful stop as complete. */
static void fixture_cleanup(const struct zarc_native_lifecycle_policy *policy)
{
    k_timer_stop(&release_timer);
    k_timer_stop(&supervision_timer);
    host_export_enabled=false;
    k_sem_give(&host_available);
    k_sem_give(&buffer_blocker_release);
    if (host_thread_created && k_thread_join(&host_thread,K_SECONDS(6)))
        printk("ZARC-NATIVE-APP CLEANUP-FAIL host\n");
    if (replica_a_created && k_thread_join(&replica_thread_a,K_SECONDS(1)))
        printk("ZARC-NATIVE-APP CLEANUP-FAIL replica-a\n");
    if (replica_b_created && k_thread_join(&replica_thread_b,K_SECONDS(1)))
        printk("ZARC-NATIVE-APP CLEANUP-FAIL replica-b\n");
    if (buffer_blocker_submitted) {
        (void)k_work_flush(&buffer_blocker,&buffer_blocker_sync);
        buffer_blocker_submitted=false;
    }
    if (buffer_executor.queue) {
        for (uint8_t i=0;i<ZARC_WORK_BUFFER_COUNT;++i) {
            const struct zarc_work_buffer_slot *slot=&buffer_executor.pool.slots[i];
            if (slot->state==ZARC_BUFFER_FREE) continue;
            const struct zarc_buffer_ticket ticket={slot->generation,i};
            struct zarc_buffer_completion completion;
            const enum zarc_result result=slot->state==ZARC_BUFFER_RESERVED ?
                zarc_zephyr_buffer_release_reserved(&buffer_executor,ticket) :
                zarc_zephyr_buffer_finish(&buffer_executor,ticket,true,&completion);
            if (result!=ZARC_OK)
                printk("ZARC-NATIVE-APP CLEANUP-FAIL buffer %u\n",(unsigned)i);
        }
    }
    if (runtime.running || runtime.started) {
        if (zarc_native_queue_cancel(&dispatch_queue)!=ZARC_OK)
            printk("ZARC-NATIVE-APP CLEANUP-FAIL dispatch\n");
        if (zarc_native_stop_checked(&runtime,policy,&transitions)!=ZARC_OK)
            printk("ZARC-NATIVE-APP CLEANUP-FAIL runtime\n");
    }
}
#undef CHECK
#define CHECK(x) do { if (!(x)) { printk("ZARC-NATIVE-APP FAIL %u\n",(unsigned)__LINE__); goto fail; } } while (0)
int main(void) {
    const struct zarc_native_descriptor source={ZARC_GENERATED_SOURCE_DESCRIPTOR,
        .context=&source_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    const struct zarc_native_descriptor sink={ZARC_GENERATED_SINK_DESCRIPTOR,
        .context=&sink_id,.start=start,.stop=stop,.pause=change,.resume=change,.event=event};
    /* Reuse the existing fixture budget; this is not a product allocation. */
    const struct zarc_native_transition_limits limits[]={
        {source.id,source.deadline_ms,source.deadline_ms,source.deadline_ms,source.deadline_ms},
        {sink.id,sink.deadline_ms,sink.deadline_ms,sink.deadline_ms,sink.deadline_ms}};
    const struct zarc_native_lifecycle_policy policy={limits,2,ZARC_NATIVE_FAIL_STOP};
    const struct zarc_native_selection_entry entries[]={
        {.descriptor=sink,ZARC_GENERATED_SINK_SELECTION},
        {.descriptor=source,ZARC_GENERATED_SOURCE_SELECTION}};
    struct zarc_native_allocation totals={0};
    CHECK(native_replica_and_path()==0);
    CHECK(test_independent_supervision()==0);
    /* This fixture's test oracle is tied to these two logical identities. */
    CHECK(source.id==source_id && sink.id==sink_id && source.resources==1 && sink.resources==2);
    CHECK(ZARC_GENERATED_COUNT==2 && ZARC_GENERATED_ALLOWED==3 && ZARC_GENERATED_ROUTE_COUNT==1);
    CHECK(zarc_native_init(&runtime,ZARC_GENERATED_COUNT,ZARC_GENERATED_ALLOWED,NULL,clock_ms,broker)==ZARC_OK);
    CHECK(zarc_native_select_placed(&runtime,&zarc_generated_target,entries,ZARC_GENERATED_COUNT,
        zarc_generated_routes,ZARC_GENERATED_ROUTE_COUNT,
        ZARC_GENERATED_KNOWN_CONTROLLERS,ZARC_GENERATED_LOCAL_CONTROLLER,
        zarc_generated_placements,ZARC_GENERATED_PLACEMENT_COUNT,&totals)==ZARC_OK);
    printk("ZARC-NATIVE-APP configuration=%s ram=%u flash=%u cpu_permille=%u declared fixture\n",
        ZARC_GENERATED_CONFIGURATION_SHA256,(unsigned)totals.ram_bytes,
        (unsigned)totals.flash_bytes,(unsigned)totals.cpu_permille);
    CHECK(zarc_native_queue_init(&dispatch_queue,&runtime,4,4,&policy,&transitions)==ZARC_OK);
    CHECK(zarc_native_start_checked(&runtime,&policy,&transitions)==ZARC_OK && starts==12);
    CHECK(transitions.count==2 && !transitions.omitted && transitions.records[0].service==1 && transitions.records[1].service==2);
    CHECK(zarc_native_access(&runtime,1,1,42)==ZARC_DENIED && k_sem_take(&sink_resource,K_NO_WAIT)!=0);
    struct envelope item={0};
    for (unsigned i=0;i<4;++i) CHECK(k_msgq_put(&events,&item,K_NO_WAIT)==0);
    CHECK(k_msgq_num_used_get(&events)==4 && k_msgq_put(&events,&item,K_NO_WAIT)!=0);
    /* Saturated ingress must refuse immediately in the native timer ISR.
     * The zero-initialized release envelope is never dispatched in this case. */
    k_timer_start(&release_timer,K_MSEC(10),K_NO_WAIT);
    CHECK(k_sem_take(&release_sample_ready,K_SECONDS(1))==0);
    CHECK(atomic_get(&release_in_isr) && atomic_get(&release_count)==1 &&
        atomic_get(&enqueue_failed) && k_msgq_num_used_get(&events)==4);
    const uint32_t saturated_cycles=(uint32_t)atomic_get(&release_ingress_cycles);
    k_msgq_purge(&events);
    /* Harness-supplied constant, not a sensor reading: declared INJECTED so no
     * consumer of this record can read it as a measurement. */
    struct zarc_native_observation observation={.version=1,.epoch=runtime.epoch,.generation=1,
        .tick=k_uptime_get_32(),.value=42,.quality=ZARC_OBSERVATION_GOOD,.producer="source",
        .origin=ZARC_OBSERVATION_ORIGIN_INJECTED};
    release_event.source=1; release_event.destination=2; release_event.resource=0;
    CHECK(zarc_native_observation_encode(&observation,release_event.wire,sizeof release_event.wire,&release_event.length)==ZARC_OK);
    k_timer_start(&release_timer,K_MSEC(10),K_NO_WAIT);
    CHECK(k_sem_take(&release_sample_ready,K_SECONDS(1))==0);
    CHECK(atomic_get(&release_in_isr) && atomic_get(&release_count)==2 && !atomic_get(&enqueue_failed));
    CHECK(k_msgq_get(&events,&item,K_NO_WAIT)==0);
    /* The 10 ms fixture observation limit is not a production ISR budget.
     * Endpoints bracket only the native nonblocking ingress submission. */
    const uint64_t saturated_ns=k_cyc_to_ns_floor64(saturated_cycles);
    const uint32_t accepted_cycles=(uint32_t)atomic_get(&release_ingress_cycles);
    const uint64_t accepted_ns=k_cyc_to_ns_floor64(accepted_cycles);
    CHECK(saturated_ns<=UINT64_C(10000000) && accepted_ns<=UINT64_C(10000000));
    printk("ZARC-NATIVE-APP ISR ingress cycles saturated=%u accepted=%u frequency_hz=%u\n",
        (unsigned)saturated_cycles,(unsigned)accepted_cycles,(unsigned)sys_clock_hw_cycles_per_sec());
    CHECK(zarc_native_enqueue(&dispatch_queue,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_OK);
    CHECK(zarc_native_run_next(&dispatch_queue)==ZARC_OK && dispatch_queue.high_water==1);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0 && runtime.delivered==1 && runtime.timing.samples==1);
    CHECK(zarc_native_dispatch_checked(&runtime,item.source,item.destination,item.resource,item.wire,item.length,&policy,&transitions)==ZARC_UNKNOWN);
    CHECK(zarc_native_enqueue(&dispatch_queue,item.source,item.destination,item.resource,item.wire,item.length)==ZARC_CONFLICT);
    /* Exercise the actual owner queue separately from the ISR ingress queue. */
    observation.tick=k_uptime_get_32();
    for (uint32_t generation=2;generation<=6;++generation) {
        observation.generation=generation;
        CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
        CHECK(zarc_native_enqueue(&dispatch_queue,1,2,0,item.wire,item.length)==(generation==6?ZARC_FULL:ZARC_OK));
    }
    CHECK(dispatch_queue.high_water==4 && dispatch_queue.count==4);
    CHECK(zarc_native_run_next(&dispatch_queue)==ZARC_OK && k_sem_take(&sink_resource,K_NO_WAIT)==0);
    CHECK(zarc_native_enqueue(&dispatch_queue,1,2,0,item.wire,item.length)==ZARC_OK);
    while (dispatch_queue.count) {
        CHECK(zarc_native_run_next(&dispatch_queue)==ZARC_OK && k_sem_take(&sink_resource,K_NO_WAIT)==0);
    }
    CHECK(runtime.delivered==6);
    observation.generation=8; observation.tick=k_uptime_get_32();
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_enqueue(&dispatch_queue,1,2,0,item.wire,item.length)==ZARC_UNKNOWN);
    observation.generation=7;
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&dispatch_queue,1,2,0,item.wire,item.length)==ZARC_UNKNOWN);
    observation.generation=8;
    CHECK(zarc_native_observation_encode(&observation,item.wire,sizeof item.wire,&item.length)==ZARC_OK);
    CHECK(zarc_native_queue_snapshot(&dispatch_queue,1,2,0,item.wire,item.length)==ZARC_OK);
    CHECK(k_sem_take(&sink_resource,K_NO_WAIT)==0 && runtime.delivered==7);
    CHECK(local_during_host_outage(observation)==0);
    CHECK(zarc_native_pause_checked(&runtime,1,&policy,&transitions)==ZARC_CONFLICT && zarc_native_pause_checked(&runtime,2,&policy,&transitions)==ZARC_OK);
    CHECK(zarc_native_resume_checked(&runtime,2,&policy,&transitions)==ZARC_OK);
    CHECK(zarc_native_queue_cancel(&dispatch_queue)==ZARC_OK);
    CHECK(zarc_native_stop_checked(&runtime,&policy,&transitions)==ZARC_OK && stops==21 && runtime.epoch==2);
    CHECK(transitions.count==2 && !transitions.omitted && transitions.records[0].service==2 && transitions.records[1].service==1);
    printk("ZARC-NATIVE-APP transition_report_bytes=%u\n",(unsigned)sizeof transitions);
    printk("ZARC-NATIVE-APP runtime_bytes=%u queue_capacity=4 elapsed_ms=%u\n",(unsigned)sizeof runtime,(unsigned)runtime.timing.max_elapsed_ms);
    printk("ZARC-NATIVE-APP dispatch_queue_bytes=%u high_water=%u refused=%u\n",
        (unsigned)sizeof dispatch_queue,(unsigned)dispatch_queue.high_water,(unsigned)dispatch_queue.refused);
    size_t unused=0;
    if (k_thread_stack_space_get(k_current_get(),&unused)==0) printk("ZARC-NATIVE-APP stack_unused=%u\n",(unsigned)unused);
    CHECK(native_buffer_test()==0);
    printk("ZARC-NATIVE-APP PASS\n"); return 0;
fail:
    fixture_cleanup(&policy);
    return 1;
}
