/* SPDX-License-Identifier: Apache-2.0 */
/* Board-independent ZARC runtime smoke application for Zephyr. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "zarc/native_queue.h"

enum { SOURCE=1, SINK=2, INPUT=0, OUTPUT=1 };
static struct zarc_native_app runtime;
static struct zarc_native_queue queue;
static struct zarc_native_transition_report report;
static uint32_t observed;
static uint32_t now_ms(void *p) { (void)p; return k_uptime_get_32(); }
static int resource(void *p,uint8_t id,uint32_t value)
{
    (void)p;
    if (id!=OUTPUT || value>1) return -1;
    observed=value;
    return 0;
}
static int lifecycle(void *p) { (void)p; return 0; }
static int unused(void *p,const struct zarc_native_observation *o)
{ (void)p; (void)o; return -1; }
static int consume(void *p,const struct zarc_native_observation *o)
{
    (void)p;
    if (o->value<0 || o->value>1) return -1;
    return zarc_native_access(&runtime,SINK,OUTPUT,(uint32_t)o->value)==ZARC_OK?0:-1;
}
static const struct zarc_native_descriptor source={
    .id=SOURCE,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=100,.producer="input",
    .resources=1u<<INPUT,.mandatory=true,.start=lifecycle,.stop=lifecycle,
    .pause=lifecycle,.resume=lifecycle,.event=unused
};
static const struct zarc_native_descriptor sink={
    .id=SINK,.abi=ZARC_NATIVE_APP_ABI,.deadline_ms=100,.producer="output",
    .resources=1u<<OUTPUT,.mandatory=true,.dependency_count=1,.dependencies={SOURCE},
    .start=lifecycle,.stop=lifecycle,.pause=lifecycle,.resume=lifecycle,.event=consume
};
static const struct zarc_native_transition_limits limits[]={
    {SOURCE,100,100,100,100},{SINK,100,100,100,100}
};
static const struct zarc_native_lifecycle_policy policy={limits,2,ZARC_NATIVE_FAIL_STOP};
int main(void)
{
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX];
    size_t size=0;
    struct zarc_native_observation observation={.version=1,.epoch=1,.generation=1,
        .tick=k_uptime_get_32(),.value=1,.quality=ZARC_OBSERVATION_GOOD,
        .producer="input",.origin=ZARC_OBSERVATION_ORIGIN_SIMULATED};
    if (zarc_native_init(&runtime,2,3,NULL,now_ms,resource)!=ZARC_OK ||
        zarc_native_register(&runtime,&source)!=ZARC_OK ||
        zarc_native_register(&runtime,&sink)!=ZARC_OK ||
        zarc_native_route_add(&runtime,SOURCE,SINK,INPUT)!=ZARC_OK ||
        zarc_native_compose(&runtime)!=ZARC_OK ||
        zarc_native_queue_init(&queue,&runtime,4,4,&policy,&report)!=ZARC_OK ||
        zarc_native_start_checked(&runtime,&policy,&report)!=ZARC_OK ||
        !zarc_native_ready(&runtime)) goto fail;
    observation.epoch=runtime.epoch;
    observation.tick=k_uptime_get_32();
    if (zarc_native_observation_encode(&observation,wire,sizeof wire,&size)!=ZARC_OK ||
        zarc_native_enqueue(&queue,SOURCE,SINK,INPUT,wire,size)!=ZARC_OK ||
        zarc_native_run_next(&queue)!=ZARC_OK || observed!=1 ||
        zarc_native_stop_checked(&runtime,&policy,&report)!=ZARC_OK) goto fail;
    printk("ZARC-ZEPHYR-SMOKE PASS\n");
    return 0;
fail:
    printk("ZARC-ZEPHYR-SMOKE FAIL\n");
    return 1;
}
