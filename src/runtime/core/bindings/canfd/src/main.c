/* SPDX-License-Identifier: MIT */
/* Isolated laboratory message binding. Never connects to a physical vehicle. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>
#include "zarc/core.h"

#define REQUEST_ID 0x321
#define RESPONSE_ID 0x322
#define REQUEST_DLC 11 /* CAN FD DLC 11 encodes exactly 20 bytes. */
#define RESPONSE_DLC 8
#define CASES 8
static const struct device *const bus=DEVICE_DT_GET(DT_CHOSEN(zephyr_canbus));
CAN_MSGQ_DEFINE(rx,4);

static int failure(const char *reason)
{
    printk("ZARC-BIND FAIL %s\n",reason);return 1;
}
static void metrics(void)
{
    size_t unused=0;
    int err=k_thread_stack_space_get(k_current_get(),&unused);
    if(!err) printk("ZARC-BIND MAIN STACK UNUSED %u\n",(unsigned int)unused);
    else printk("ZARC-BIND STACK UNAVAILABLE %d\n",err);
}
static int client(void)
{
    const enum zarc_result expected[]={ZARC_OK,ZARC_OK,ZARC_CONFLICT,ZARC_INCOMPATIBLE,
                                      ZARC_EXPIRED,ZARC_DENIED,ZARC_INVALID,ZARC_OK};
    k_msleep(1000);
    for(unsigned int i=0;i<CASES;i++){
        struct zarc_request r={1,1,50,0,7,1,10000,11};
        if(i==2) r.value=25;
        if(i>=4) r.id=2;
        if(i==4) r.valid_until_ms=0;
        if(i==5) r.principal=13;
        if(i==7) r.value=25;
        struct can_frame tx={.id=REQUEST_ID,.dlc=REQUEST_DLC,.flags=CAN_FRAME_FDF|CAN_FRAME_BRS};
        if(zarc_encode(&r,tx.data,ZARC_WIRE_SIZE)!=ZARC_OK) return failure("encode");
        if(i==3) tx.data[0]=2;
        if(i==6) tx.dlc=10;
        uint32_t released=k_uptime_get_32();
        if(can_send(bus,&tx,K_MSEC(500),NULL,NULL)) return failure("send");
        struct can_frame response;
        if(k_msgq_get(&rx,&response,K_SECONDS(2))) return failure("response-timeout");
        uint32_t elapsed=k_uptime_get_32()-released;
        uint32_t expected_id=(i==3||i==6)?0:r.id;
        if(response.id!=RESPONSE_ID || response.dlc!=RESPONSE_DLC ||
           !(response.flags&CAN_FRAME_FDF) || response.data[0]!=1 ||
           response.data[1]!=(uint8_t)expected[i] || response.data[2]!=(i==1) ||
           response.data[3]!=0 || sys_get_le32(response.data+4)!=expected_id)
            return failure("response-oracle");
        printk("ZARC-BIND CASE %u RESULT %u REPEAT %u LATENCY_MS %u\n",
               i,response.data[1],response.data[2],elapsed);
    }
    metrics();printk("ZARC-BIND CLIENT PASS\n");return 0;
}
/* Virtual desired state only; no physical operation or feedback claim. */
struct local_handler { unsigned calls; uint8_t desired; };
static enum zarc_result handle_request(void *context,const struct zarc_request *request)
{
    struct local_handler *local=context;
    ++local->calls; local->desired=request->value; return ZARC_OK;
}
static int receiver(void)
{
    struct zarc_dispatcher dispatch={0};
    struct local_handler local={0};
    if(zarc_dispatch_open(&dispatch,7,11)!=ZARC_OK) return failure("session-open");
    struct zarc_queue audit={0};
    for(unsigned int i=0;i<CASES;i++){
        struct can_frame request;
        if(k_msgq_get(&rx,&request,K_SECONDS(15))) return failure("request-timeout");
        struct zarc_request r={0};
        bool repeat=false;
        enum zarc_result result=ZARC_INVALID, outcome=ZARC_UNKNOWN;
        uint32_t id=0;
        if(request.id==REQUEST_ID && request.dlc==REQUEST_DLC && (request.flags&CAN_FRAME_FDF)){
            result=zarc_decode(request.data,ZARC_WIRE_SIZE,&r);
            if(result==ZARC_OK){
                id=r.id;
                /* Fixed test principal; not inferred from wire bytes. A real
                 * binding needs an admitted identity/security provider. */
                result=zarc_dispatch_request(&dispatch,&r,true,k_uptime_get_32(),handle_request,&local,&repeat,&outcome);
                if(result==ZARC_OK && outcome!=ZARC_OK) return failure("handler-result");
            }
        }
        struct zarc_event event={1,i,k_uptime_get_32(),(uint16_t)result};
        if(zarc_push(&audit,&event)!=ZARC_OK) return failure("audit");
        struct can_frame response={.id=RESPONSE_ID,.dlc=RESPONSE_DLC,.flags=CAN_FRAME_FDF|CAN_FRAME_BRS,
                                   .data={1,(uint8_t)result,(uint8_t)repeat,0}};
        sys_put_le32(id,response.data+4);
        if(can_send(bus,&response,K_MSEC(500),NULL,NULL)) return failure("reply");
        printk("ZARC-BIND RX %u RESULT %u REPEAT %u\n",i,result,repeat);
    }
    if(local.calls!=2 || local.desired!=25 || zarc_dispatch_close(&dispatch)!=ZARC_OK)
        return failure("handler-oracle");
    printk("ZARC-BIND HANDLER CALLS %u DESIRED %u\n",local.calls,(unsigned)local.desired);
    /* A read-only local diagnostic observation; never a remote actuator. */
    printk("ZARC-BIND AUDIT COUNT %u HIGH_WATER %u DROPPED %u\n",
           audit.count,audit.high_water,audit.dropped);
    struct zarc_event e;
    for(unsigned int i=0;i<CASES;i++){
        if(zarc_pop(&audit,&e)!=ZARC_OK || e.sequence!=i || e.epoch!=1)
            return failure("audit-order");
    }
    metrics();printk("ZARC-BIND RECEIVER PASS\n");return 0;
}
int main(void)
{
    const struct can_filter filter={.id=ZARC_ROLE?REQUEST_ID:RESPONSE_ID,.mask=CAN_STD_ID_MASK};
    if(!device_is_ready(bus)||can_set_mode(bus,CAN_MODE_FD)||can_set_bitrate_data(bus,2000000)||
       can_add_rx_filter_msgq(bus,&rx,&filter)<0||can_start(bus)) return failure("init");
    printk("ZARC-BIND READY %u\n",ZARC_ROLE);
    return ZARC_ROLE?receiver():client();
}
