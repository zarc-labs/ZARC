/* SPDX-License-Identifier: Apache-2.0 */
/* P01 benign bench, no vehicle control authorization. One serialized owner.
 * The two physical CAN segments are independent. HPC telemetry cannot command outputs. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>
#include <stdint.h>
#include "protocol.h"
#include "feedback.h"
#include "recovery.h"
#include "zarc/native_queue.h"
#include "zarc/native_log_wire.h"
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
#include "zarc/zephyr_diagnostic_flash.h"
#include <zephyr/sys/atomic.h>
#endif
#if P01_ROLE <= 2
#include <zephyr/net/socket.h>
#include <errno.h>
#endif

#define ZONE (P01_ROLE <= 2)
#define PEER (P01_ROLE==1 ? P01_BODY : P01_POWER)
#define BUS_ID (P01_ROLE==1 || P01_ROLE==3 ? 0x321u : 0x322u)
#define PERIOD PWM_MSEC(20)
BUILD_ASSERT(CONFIG_ZARC_P01_PWM_PERMILLE==250 || CONFIG_ZARC_P01_PWM_PERMILLE==500);
#define ACTIVE_PULSE ((PERIOD/1000u)*CONFIG_ZARC_P01_PWM_PERMILLE)
#define LIMIT 100u
enum { SOURCE=1, SINK=2, INPUT=0, OUTPUT=1 };
static const char *const names[]={"invalid","front","rear","body","power"};
/* Every name is selected by the build-time role: the table must cover each
 * selectable P01_ROLE, and the role must stay inside the table. */
BUILD_ASSERT(P01_ROLE>=P01_FRONT && P01_ROLE<=P01_POWER);
BUILD_ASSERT((size_t)P01_ROLE<sizeof names/sizeof names[0]);
BUILD_ASSERT(P01_FRONT==1 && P01_POWER==4);
static const struct device *const bus=DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
#if P01_ROLE <= 2
static const struct gpio_dt_spec led=GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct pwm_dt_spec pwm=PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));
CAN_MSGQ_DEFINE(rx, 16);
static int sock=-1;
static struct sockaddr_in hpc, peer;
static struct zarc_native_app peer_runtime;
static struct zarc_native_queue peer_queue;
static struct zarc_native_transition_report peer_transitions;
static uint32_t peer_received, peer_generation;
static int peer_value=-1;
static uint32_t received, state_start, acknowledged;
static int current=-1, ack_value=-1;
static bool inhibited, held;
static uint32_t last_rx;
static struct p01_peer_cursor can_peer;
static const struct gpio_dt_spec maintenance=GPIO_DT_SPEC_GET(DT_ALIAS(sw0),gpios);
static uint16_t thermal_counts;
static const struct device *const adc=DEVICE_DT_GET(DT_NODELABEL(adc1));
#else
static const struct gpio_dt_spec button=GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static uint32_t transmitted;
#endif
static struct zarc_native_app runtime;
static struct zarc_native_queue queue;
static struct zarc_native_transition_report transitions;
static struct zarc_records records;
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
static struct zarc_diag_flash diagnostic_flash;
static struct zarc_diag_journal diagnostic_journal;
static uint32_t diagnostic_epoch;
static uint64_t diagnostic_sequence;
static atomic_t diagnostic_failed,diagnostic_stopping;
static bool diagnostic_started;
K_MSGQ_DEFINE(diagnostic_pending,sizeof(struct zarc_record),16,4);
K_THREAD_STACK_DEFINE(diagnostic_stack,2048);
static struct k_thread diagnostic_thread;
static void diagnostic_consumer(void *a,void *b,void *c)
{
    (void)a; (void)b; (void)c;
    for (;;) {
        struct zarc_record record;
        if (k_msgq_get(&diagnostic_pending,&record,K_MSEC(20))) {
            if (atomic_get(&diagnostic_stopping)) break;
            continue;
        }
        if (diagnostic_sequence==UINT64_MAX) {
            atomic_set(&diagnostic_failed,1);
            break;
        }
        record.epoch=diagnostic_epoch;
        record.sequence=diagnostic_sequence+1u;
        if (zarc_diag_append(&diagnostic_journal,&record)!=ZARC_DIAG_OK) {
            atomic_set(&diagnostic_failed,1);
            break;
        }
        ++diagnostic_sequence;
    }
}
static int diagnostic_open(void)
{
    struct zarc_diag_backend backend;
    /* Explicit dedicated partition, never an inferred address. */
    if (!zarc_diag_flash_open(&diagnostic_flash,FIXED_PARTITION_ID(zarc_diag_partition),&backend)||
        zarc_diag_open(&diagnostic_journal,&backend)!=ZARC_DIAG_OK||
        zarc_diag_begin_epoch(&diagnostic_journal,&diagnostic_epoch,&diagnostic_sequence)!=ZARC_DIAG_OK)
        return -1;
    k_thread_create(&diagnostic_thread,diagnostic_stack,K_THREAD_STACK_SIZEOF(diagnostic_stack),
        diagnostic_consumer,NULL,NULL,NULL,K_LOWEST_APPLICATION_THREAD_PRIO,0,K_NO_WAIT);
    diagnostic_started=true;
    return 0;
}
static int diagnostic_submit(const struct zarc_record *record)
{
    if (!diagnostic_started || atomic_get(&diagnostic_failed) ||
        k_msgq_put(&diagnostic_pending,record,K_NO_WAIT)) {
        atomic_set(&diagnostic_failed,1);
        return -1;
    }
    return 0;
}
static int diagnostic_close(void)
{
    if (diagnostic_started) {
        atomic_set(&diagnostic_stopping,1);
        /* Never release flash ownership while a driver call is in progress. */
        if (k_thread_join(&diagnostic_thread,K_SECONDS(2))) return -1;
        diagnostic_started=false;
    }
    const unsigned pending=(unsigned)k_msgq_num_used_get(&diagnostic_pending);
    if (pending) {
        printk("ZARC-P01-DIAG %s STORAGE-PENDING %u\n",names[P01_ROLE],pending);
        atomic_set(&diagnostic_failed,1);
    }
    zarc_diag_flash_close(&diagnostic_flash);
    return atomic_get(&diagnostic_failed)?-1:0;
}
#endif
static const struct zarc_native_record_policy record_policy[]={
    {8,1,false},{8,1,false},{8,1,true},{8,1,true}
};
static uint32_t generation;
static const struct zarc_native_transition_limits limits[]={
    {SOURCE,LIMIT,LIMIT,LIMIT,LIMIT},{SINK,LIMIT,LIMIT,LIMIT,LIMIT}
};
static const struct zarc_native_lifecycle_policy policy={limits,2,ZARC_NATIVE_FAIL_STOP};
static uint32_t clock_ms(void *p) { (void)p; return k_uptime_get_32(); }
static int idle(void *p) { (void)p; return 0; }
static int no_event(void *p,const struct zarc_native_observation *o)
{ (void)p; (void)o; return -1; }
#if P01_ROLE <= 2
static int output(uint32_t value)
{
    if (value>1) return -1;
    int a=gpio_pin_set_dt(&led,(int)value);
    int b=pwm_set_dt(&pwm,PERIOD,value?ACTIVE_PULSE:0);
    /* Driver completion is not physical readback or an atomic transaction. */
    if (a||b)
        printk("ZARC-P01-NET %s OUTPUT-FAIL gpio=%d pwm=%d\n",names[P01_ROLE],a,b);
    return a||b?-1:0;
}
static int source_start(void *p)
{
    (void)p;
    struct adc_channel_cfg cfg={.gain=ADC_GAIN_1,.reference=ADC_REF_INTERNAL,
        .acquisition_time=ADC_ACQ_TIME_DEFAULT,.channel_id=15};
    if (!device_is_ready(adc)||!gpio_is_ready_dt(&maintenance)||
        gpio_pin_configure_dt(&maintenance,GPIO_INPUT)) return -1;
    return adc_channel_setup(adc,&cfg);
}
static int sample_thermal(void)
{
    struct adc_sequence seq={.channels=BIT(15),.buffer=&thermal_counts,
        .buffer_size=sizeof thermal_counts,.resolution=16};
    if (adc_read(adc,&seq)) return -1;
    inhibited=p01_feedback_inhibit(CONFIG_ZARC_P01_FEEDBACK_PROFILE,inhibited,thermal_counts);
    return 0;
}
static int sink_start(void *p)
{
    (void)p;
    if (!gpio_is_ready_dt(&led)||!pwm_is_ready_dt(&pwm)||
        gpio_pin_configure_dt(&led,GPIO_OUTPUT_INACTIVE)) return -1;
    return output(0);
}
static int sink_stop(void *p) { (void)p; return output(0); }
#else
static int source_start(void *p)
{ (void)p; return gpio_is_ready_dt(&button)?gpio_pin_configure_dt(&button,GPIO_INPUT):-1; }
static int sink_start(void *p) { return idle(p); }
static int sink_stop(void *p) { return idle(p); }
#endif
static int broker(void *p,uint8_t resource,uint32_t value)
{
    (void)p;
    if (resource!=OUTPUT || value>1) return -1;
#if P01_ROLE <= 2
    return output(value);
#else
    if (transmitted==UINT32_MAX) return -1;
    struct can_frame f={.id=BUS_ID,.dlc=P01_CAN_DLC,.flags=CAN_FRAME_FDF|CAN_FRAME_BRS};
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
    const uint32_t epoch=diagnostic_epoch;
#else
    /* Without durable storage, restart cannot grant a new peer epoch. */
    const uint32_t epoch=1;
#endif
    p01_can_encode(f.data,P01_ROLE,epoch,++transmitted,(uint8_t)value);
    int sent=can_send(bus,&f,K_MSEC(50),NULL,NULL);
    if (!sent)
        printk("ZARC-P01-CAN-TX %s epoch=%u seq=%u demand=%u\n",
               names[P01_ROLE],(unsigned)epoch,(unsigned)transmitted,(unsigned)value);
    return sent;
#endif
}
static int event(void *p,const struct zarc_native_observation *o)
{
    (void)p;
    if (o->value!=0&&o->value!=1) return -1;
    uint32_t value=(uint32_t)o->value;
#if P01_ROLE <= 2
    if (sample_thermal()) return -1;
    if (inhibited) value=0;
#endif
    return zarc_native_access(&runtime,SINK,OUTPUT,value)==ZARC_OK ? 0 : -1;
}
static const struct zarc_native_descriptor source={
    .id=SOURCE,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=LIMIT,.producer="input",
    .resources=1u<<INPUT,.mandatory=true,.start=source_start,.stop=idle,
    .pause=idle,.resume=source_start,.event=no_event
};
static const struct zarc_native_descriptor sink={
    .id=SINK,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=LIMIT,.producer="output",
    .resources=1u<<OUTPUT,.mandatory=true,.dependency_count=1,.dependencies={SOURCE},
    .start=sink_start,.stop=sink_stop,.pause=sink_stop,.resume=sink_start,.event=event
};
static int diagnostic(enum zarc_record_class kind,uint32_t code,uint32_t value)
{
    return zarc_records_offer(&records,kind,runtime.epoch,clock_ms(NULL),
        SINK,code,value)==ZARC_OK?0:-1;
}
static int drain_records(void)
{
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
    if (atomic_get(&diagnostic_failed)) return -1;
#endif
    struct zarc_record r;
    for (unsigned i=0;i<32 && zarc_records_take(&records,&r)==ZARC_OK;++i) {
        char line[256];
        if (!zarc_native_log_format(P01_ROLE,&r,line,sizeof line)) return -1;
        printk("%s",line);
        if (r.kind==ZARC_RECORD_FAULT || r.kind==ZARC_RECORD_LOG) {
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
            if (diagnostic_submit(&r)) {
                printk("ZARC-P01-DIAG %s STORAGE-FAIL kind=%u code=%u tick=%u\n",
                    names[P01_ROLE],(unsigned)r.kind,(unsigned)r.code,(unsigned)r.tick);
                return -1;
            }
#endif
            printk("ZARC-P01-DIAG %s kind=%u code=%u value=%u tick=%u epoch=%u\n",
                names[P01_ROLE],(unsigned)r.kind,(unsigned)r.code,(unsigned)r.value,
                (unsigned)r.tick,(unsigned)r.epoch);
        }
    }
    return 0;
}
static int publish(int value)
{
    if (generation==UINT32_MAX) return -1;
    /* Relayed from a received CAN FD frame (p01_can_decode). The frame carries
     * no origin field, so this node must not present the value as its own
     * measurement: UNKNOWN travels onward on the wire. */
    struct zarc_native_observation o={.version=1,.epoch=runtime.epoch,
        .generation=++generation,.tick=clock_ms(NULL),.value=value,
        .quality=ZARC_OBSERVATION_GOOD,.producer="input",
        .origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN};
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX];
    size_t n=0;
    if (zarc_native_observation_encode(&o,wire,sizeof wire,&n)!=ZARC_OK ||
        zarc_native_enqueue(&queue,SOURCE,SINK,INPUT,wire,n)!=ZARC_OK ||
        zarc_native_run_next(&queue)!=ZARC_OK ||
        runtime.delivered!=generation || !zarc_native_ready(&runtime)) return -1;
    uint32_t elapsed=clock_ms(NULL)-o.tick;
    struct zarc_native_queue_metrics metrics;
    size_t stack_free=0;
    /* Selected low-voltage bench budgets, not physical WCET claims. */
    if (zarc_native_queue_metrics_read(&queue,&metrics)!=ZARC_OK ||
        k_thread_stack_space_get(k_current_get(),&stack_free)!=0 ||
        elapsed>LIMIT || metrics.pending!=0 || metrics.capacity!=4 ||
        metrics.lifetime_peak<1 || metrics.lifetime_peak>metrics.capacity ||
        stack_free<256 || stack_free>CONFIG_MAIN_STACK_SIZE) return -1;
    if (generation==1 || generation%8u==0)
        printk("ZARC-P01-METRIC %s generation=%u elapsed_ms=%u pending=%u peak=%u capacity=%u stack_free=%u refused=%u expired=%u dropped=%u\n",
            names[P01_ROLE],(unsigned)generation,(unsigned)elapsed,(unsigned)metrics.pending,
            (unsigned)metrics.lifetime_peak,(unsigned)metrics.capacity,(unsigned)stack_free,
            (unsigned)metrics.refused,(unsigned)metrics.expired,(unsigned)metrics.dropped);
    return 0;
}
#if P01_ROLE <= 2
static int peer_broker(void *p,uint8_t resource,uint32_t value)
{
    (void)p;
    if (resource!=OUTPUT||value>1) return -1;
    peer_value=(int)value; return 0;
}
static int peer_event(void *p,const struct zarc_native_observation *o)
{
    (void)p;
    return (o->value==0||o->value==1)&&
        zarc_native_access(&peer_runtime,SINK,OUTPUT,(uint32_t)o->value)==ZARC_OK?0:-1;
}
static int peer_setup(void)
{
    const struct zarc_native_descriptor s={
        .id=SOURCE,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=LIMIT,.producer="remote",
        .resources=1u<<INPUT,.mandatory=true,.start=idle,.stop=idle,.pause=idle,.resume=idle,.event=no_event
    };
    const struct zarc_native_descriptor d={
        .id=SINK,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=LIMIT,.producer="observer",
        .resources=1u<<OUTPUT,.mandatory=true,.dependency_count=1,.dependencies={SOURCE},
        .start=idle,.stop=idle,.pause=idle,.resume=idle,.event=peer_event
    };
    return zarc_native_init(&peer_runtime,2,3,NULL,clock_ms,peer_broker)==ZARC_OK&&
        zarc_native_register(&peer_runtime,&d)==ZARC_OK&&zarc_native_register(&peer_runtime,&s)==ZARC_OK&&
        zarc_native_route_add(&peer_runtime,SOURCE,SINK,INPUT)==ZARC_OK&&zarc_native_compose(&peer_runtime)==ZARC_OK&&
        zarc_native_queue_init(&peer_queue,&peer_runtime,4,4,&policy,&peer_transitions)==ZARC_OK&&
        zarc_native_start_checked(&peer_runtime,&policy,&peer_transitions)==ZARC_OK&&
        zarc_native_ready(&peer_runtime)?0:-1;
}
static int peer_publish(uint8_t value)
{
    if (peer_generation==UINT32_MAX) return -1;
    /* Relayed from a received UDP telemetry packet (p01_decode), which carries
     * no provenance; see publish() above for the same CAN FD case. */
    struct zarc_native_observation o={.version=1,.epoch=peer_runtime.epoch,
        .generation=++peer_generation,.tick=clock_ms(NULL),.value=value,
        .quality=ZARC_OBSERVATION_GOOD,.producer="remote",
        .origin=ZARC_OBSERVATION_ORIGIN_UNKNOWN};
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX]; size_t n=0;
    return zarc_native_observation_encode(&o,wire,sizeof wire,&n)==ZARC_OK&&
        zarc_native_enqueue(&peer_queue,SOURCE,SINK,INPUT,wire,n)==ZARC_OK&&
        zarc_native_run_next(&peer_queue)==ZARC_OK&&
        peer_runtime.delivered==peer_generation&&peer_value==value?0:-1;
}
static int network_start(void)
{
    sock=zsock_socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    if (sock<0) return -1;
    struct sockaddr_in local={.sin_family=AF_INET,.sin_port=htons(P01_PORT)};
    hpc.sin_family=AF_INET; hpc.sin_port=htons(P01_PORT);
    peer.sin_family=AF_INET; peer.sin_port=htons(P01_PORT);
    if (peer_setup() || zsock_inet_pton(AF_INET,P01_ROLE==1?"192.0.2.12":"192.0.2.11",&peer.sin_addr)!=1 ||
        zsock_inet_pton(AF_INET,"192.0.2.10",&hpc.sin_addr)!=1 ||
        zsock_bind(sock,(struct sockaddr *)&local,sizeof local)<0) return -1;
    return 0;
}
static void telemetry(uint32_t seq,uint8_t value)
{
    uint8_t p[P01_SIZE];
    p01_encode(p,P01_ROLE,seq,value);
    /* Best effort; no HPC response is needed for the local function.
     * Account for each destination separately without changing local admission. */
    static uint32_t hpc_failures, peer_failures;
    if (zsock_sendto(sock,p,sizeof p,ZSOCK_MSG_DONTWAIT,(struct sockaddr *)&hpc,sizeof hpc)!=(int)sizeof p) {
        if (hpc_failures<UINT32_MAX) ++hpc_failures;
        printk("ZARC-P01-NET %s HPC-TX-ERR count=%u\n",names[P01_ROLE],(unsigned)hpc_failures);
    }
    if (zsock_sendto(sock,p,sizeof p,ZSOCK_MSG_DONTWAIT,(struct sockaddr *)&peer,sizeof peer)!=(int)sizeof p) {
        if (peer_failures<UINT32_MAX) ++peer_failures;
        printk("ZARC-P01-NET %s PEER-TX-ERR count=%u\n",names[P01_ROLE],(unsigned)peer_failures);
    }
}
static int enter_hold(enum p01_hold hold)
{
    if (held) return 0;
    if (zarc_native_queue_cancel(&queue)!=ZARC_OK) return -1;
    if (zarc_native_pause_checked(&runtime,SINK,&policy,&transitions)!=ZARC_OK ||
        diagnostic(ZARC_RECORD_FAULT,100,(uint32_t)hold)) return -1;
    held=true; current=0;
    if (received==UINT32_MAX) return -1;
    /* Publish a new local observation rather than reusing a stale CAN sequence. */
    state_start=++received;
    telemetry(received,0);
    printk("ZARC-P01-LIFE %s HOLD reason=%u\n",names[P01_ROLE],(unsigned)hold);
    return 0;
}
static int observe_network(void)
{
    /* Last reported non-benign errno: this runs on the main thread only, and a
     * persistent stall is reported once rather than on every poll. */
    static int reported;
    for (unsigned i=0;i<4;i++) {
        uint8_t p[P01_SIZE+1],v; uint32_t seq;
        struct sockaddr_in from={0}; socklen_t len=sizeof from;
        int n=zsock_recvfrom(sock,p,sizeof p,ZSOCK_MSG_DONTWAIT,(struct sockaddr *)&from,&len);
        if (n<0) {
            /* Keep the errno distinction instead of collapsing every failure
             * into one code: EAGAIN/EWOULDBLOCK is the expected empty-queue
             * result of a nonblocking poll and EINTR an interrupted wait, so
             * neither is a transport fault. Any other errno is reported once
             * with its value; the local CAN path stays authoritative, so the
             * observer does not fail the run over an ethernet stall. */
            const int err=errno;
            if (err!=EAGAIN && err!=EWOULDBLOCK && err!=EINTR && err!=reported) {
                reported=err;
                printk("ZARC-P01-NET %s RECV-ERR %d\n",names[P01_ROLE],err);
            }
            return 0;
        }
        reported=0; /* A successful receive ends the previous error episode. */
        if (len!=sizeof from||from.sin_family!=AF_INET||from.sin_port!=hpc.sin_port) continue;
        if (from.sin_addr.s_addr==peer.sin_addr.s_addr) {
            if (!p01_decode(p,(size_t)n,P01_ROLE==1?P01_REAR:P01_FRONT,&seq,&v)||seq<=peer_received) continue;
            int old=peer_value;
            if (peer_publish(v)) return -1;
            peer_received=seq;
            if (old!=v) printk("ZARC-P01-NET %s PEER %u seq=%u delivered=%u\n",
                names[P01_ROLE],v,(unsigned)seq,(unsigned)peer_runtime.delivered);
            continue;
        }
        if (from.sin_addr.s_addr!=hpc.sin_addr.s_addr||
            !p01_decode(p,(size_t)n,P01_ROLE,&seq,&v)||seq<=acknowledged||
            seq<state_start||seq>received||v!=current) continue;
        acknowledged=seq;
        if (ack_value!=v) {
            ack_value=v;
            printk("ZARC-P01-NET %s HPC ACK %u seq=%u\n",names[P01_ROLE],v,(unsigned)seq);
        }
    }
    return 0;
}
#endif
int main(void)
{
    const char *reason="can";
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
    reason="diagnostic-storage";
    if (diagnostic_open()) goto fail;
    reason="can";
#endif
    if (!device_is_ready(bus)||can_set_mode(bus,CAN_MODE_FD)||can_set_bitrate_data(bus,2000000)) goto fail;
#if P01_ROLE <= 2
    const struct can_filter filter={.id=BUS_ID,.mask=CAN_STD_ID_MASK};
    if (can_add_rx_filter_msgq(bus,&rx,&filter)<0) goto fail;
#endif
    if (can_start(bus)) goto fail;
    reason="runtime";
    if (zarc_records_init(&records,record_policy,ZARC_RECORD_CLASSES)!=ZARC_OK||
        zarc_native_init(&runtime,2,3,NULL,clock_ms,broker)!=ZARC_OK||
        zarc_native_attach_records(&runtime,&records)!=ZARC_OK||
        zarc_native_register(&runtime,&sink)!=ZARC_OK||
        zarc_native_register(&runtime,&source)!=ZARC_OK||
        zarc_native_route_add(&runtime,SOURCE,SINK,INPUT)!=ZARC_OK||
        zarc_native_compose(&runtime)!=ZARC_OK||
        zarc_native_queue_init(&queue,&runtime,4,4,&policy,&transitions)!=ZARC_OK||
        zarc_native_start_checked(&runtime,&policy,&transitions)!=ZARC_OK||
        !zarc_native_ready(&runtime)||transitions.count!=2||transitions.omitted||
        transitions.records[0].service!=SOURCE||transitions.records[1].service!=SINK||
        zarc_native_access(&runtime,SOURCE,OUTPUT,1)!=ZARC_DENIED) goto fail;
#if P01_ROLE <= 2
    reason="ethernet";
    if (network_start()) goto fail;
#endif
    if (diagnostic(ZARC_RECORD_LOG,1,0) || drain_records()) goto fail;
    printk("ZARC-P01-NET %s READY runtime=1\n",names[P01_ROLE]);
#if P01_ROLE <= 2
    for (;;) {
        int m=gpio_pin_get_dt(&maintenance);
        reason="maintenance-input";
        if (m<0) goto fail;
        enum p01_hold hold=p01_hold_reason(m!=0,can_peer.epoch!=0,clock_ms(NULL),last_rx);
        if (hold!=P01_HOLD_NONE) {
            reason="hold";
            if (enter_hold(hold)) goto fail;
        }
        reason="diagnostic-storage";
        if (drain_records()) goto fail;
        struct can_frame frame;
        if (k_msgq_get(&rx,&frame,K_MSEC(10))==0) {
            /* Recheck the deadline and maintenance after the blocking receive. */
            m=gpio_pin_get_dt(&maintenance);
            reason="maintenance-input";
            if (m<0) goto fail;
            hold=p01_hold_reason(m!=0,can_peer.epoch!=0,clock_ms(NULL),last_rx);
            if (hold!=P01_HOLD_NONE) {
                reason="hold";
                if (enter_hold(hold)) goto fail;
            }
            uint32_t epoch,remote_seq; uint8_t v;
            enum p01_peer_result peer_status=P01_PEER_REFUSED;
            const uint32_t prior=can_peer.sequence;
            if (frame.id==BUS_ID && (frame.flags&CAN_FRAME_FDF) &&
                !(frame.flags&(CAN_FRAME_IDE|CAN_FRAME_RTR)) &&
                frame.dlc==P01_CAN_DLC &&
                p01_can_decode(frame.data,P01_CAN_SIZE,PEER,&epoch,&remote_seq,&v))
                peer_status=p01_peer_observe(&can_peer,epoch,remote_seq);
            if (peer_status==P01_PEER_REFUSED) {
                printk("ZARC-P01-NET %s REJECT\n",names[P01_ROLE]);
                if (diagnostic(ZARC_RECORD_FAULT,101,0)) goto fail;
                continue;
            }
            last_rx=clock_ms(NULL);
            if (peer_status==P01_PEER_RESTART) {
                reason="restart";
                if (enter_hold(P01_HOLD_RESTART)) goto fail;
                printk("ZARC-P01-LIFE %s PEER-EPOCH %u\n",names[P01_ROLE],(unsigned)epoch);
                /* The first frame of a new epoch cannot itself rearm. */
                if (received==UINT32_MAX) goto fail;
                telemetry(++received,0);
                continue;
            }
            reason="observation-sequence";
            if (received==UINT32_MAX) goto fail;
            uint32_t seq=++received;
            if (held) {
                bool rearm=p01_may_rearm(m!=0,v,remote_seq,prior);
                if (!rearm) { telemetry(seq,0); continue; }
                reason="resume";
                if (zarc_native_resume_checked(&runtime,SINK,&policy,&transitions)!=ZARC_OK ||
                    !zarc_native_ready(&runtime)||diagnostic(ZARC_RECORD_LOG,102,seq)) goto fail;
                held=false;
                printk("ZARC-P01-LIFE %s REARM seq=%u\n",names[P01_ROLE],(unsigned)seq);
            }
            reason="dispatch";
            if (publish(v)) goto fail;
            uint8_t actual=inhibited?0:v;
            if (current!=actual) {
                current=actual; state_start=seq;
                printk("ZARC-P01-NET %s STATE %u seq=%u delivered=%u\n",
                       names[P01_ROLE],actual,(unsigned)seq,(unsigned)runtime.delivered);
            }
            printk("ZARC-P01-CAN-RX %s epoch=%u tx_seq=%u rx_seq=%u demand=%u\n",
                names[P01_ROLE],(unsigned)epoch,(unsigned)remote_seq,(unsigned)seq,(unsigned)v);
            printk("ZARC-P01-PLANT %s adc=%u demand=%u output=%u seq=%u\n",
                names[P01_ROLE],(unsigned)thermal_counts,v,actual,(unsigned)seq);
            telemetry(seq,actual);
        }
        reason="peer-observation";
        if (observe_network()) goto fail;
    }
#else
    int prior=-1;
    uint32_t last=0;
    /* Allow the selected receiving node to start before the first CAN send. */
    k_msleep(1000);
    for (;;) {
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
        reason="diagnostic-storage";
        if (atomic_get(&diagnostic_failed)) goto fail;
#endif
        int value=gpio_pin_get_dt(&button);
        reason="input";
        if (value<0||value>1) goto fail;
        uint32_t now=clock_ms(NULL);
        if (value!=prior||now-last>=250u) {
            reason="dispatch";
            if (publish(value)) goto fail;
            reason="diagnostic-storage";
            if (drain_records()) goto fail;
            if (value!=prior) printk("ZARC-P01-NET %s STATE %d seq=%u delivered=%u\n",
                names[P01_ROLE],value,(unsigned)transmitted,(unsigned)runtime.delivered);
            prior=value; last=now;
        }
        k_msleep(10);
    }
#endif
fail:
    if (runtime.running || runtime.started) {
        if (zarc_native_queue_cancel(&queue)!=ZARC_OK)
            printk("ZARC-P01-NET %s CLEANUP-FAIL queue\n",names[P01_ROLE]);
        if (zarc_native_stop_checked(&runtime,&policy,&transitions)!=ZARC_OK)
            printk("ZARC-P01-NET %s CLEANUP-FAIL runtime\n",names[P01_ROLE]);
    }
#if P01_ROLE <= 2
    if (gpio_is_ready_dt(&led)&&pwm_is_ready_dt(&pwm)&&output(0))
        printk("ZARC-P01-NET %s CLEANUP-FAIL output\n",names[P01_ROLE]);
    if (peer_runtime.running || peer_runtime.started) {
        if (zarc_native_queue_cancel(&peer_queue)!=ZARC_OK)
            printk("ZARC-P01-NET %s CLEANUP-FAIL peer-queue\n",names[P01_ROLE]);
        if (zarc_native_stop_checked(&peer_runtime,&policy,&peer_transitions)!=ZARC_OK)
            printk("ZARC-P01-NET %s CLEANUP-FAIL peer-runtime\n",names[P01_ROLE]);
    }
    if (sock>=0 && zsock_close(sock))
        printk("ZARC-P01-NET %s CLEANUP-FAIL socket\n",names[P01_ROLE]);
#endif
    if (drain_records())
        printk("ZARC-P01-NET %s CLEANUP-FAIL diagnostic-drain\n",names[P01_ROLE]);
#if defined(CONFIG_ZARC_P01_DIAG_FLASH)
    if (diagnostic_close()) printk("ZARC-P01-DIAG %s STORAGE-CLOSE-FAIL\n",names[P01_ROLE]);
#endif
    printk("ZARC-P01-NET %s FAIL %s\n",names[P01_ROLE],reason);
    return 1;
}
