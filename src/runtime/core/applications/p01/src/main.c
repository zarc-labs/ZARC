/* SPDX-License-Identifier: Apache-2.0 */
/* P01 low-voltage benign reference controller; no vehicle actuation approval.
 * One serialized runtime owner; native board GPIO and PWM, no simulator API.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/sys/printk.h>
#include <stdint.h>
#include "zarc/native_queue.h"

enum { SOURCE = 1, SINK = 2, INPUT_RESOURCE = 0, OUTPUT_RESOURCE = 1 };
#define PERIOD PWM_MSEC(20)
#define DEADLINE_MS 100u
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct pwm_dt_spec pwm = PWM_DT_SPEC_GET(DT_ALIAS(pwm_led0));
static struct zarc_native_app runtime;
static struct zarc_native_queue queue;
static struct zarc_native_transition_report transitions;
static const struct zarc_native_transition_limits limits[] = {
    {SOURCE, DEADLINE_MS, DEADLINE_MS, DEADLINE_MS, DEADLINE_MS},
    {SINK, DEADLINE_MS, DEADLINE_MS, DEADLINE_MS, DEADLINE_MS}
};
static const struct zarc_native_lifecycle_policy policy = {
    limits, 2, ZARC_NATIVE_FAIL_STOP
};
static uint32_t clock_ms(void *context)
{
    (void)context;
    return k_uptime_get_32();
}
static int output(uint32_t value)
{
    if (value > 1u) { return -1; }
    int gpio_status = gpio_pin_set_dt(&led, (int)value);
    int pwm_status = pwm_set_dt(&pwm, PERIOD, value ? PERIOD / 2u : 0u);
    /* Both commands are attempted; a driver failure leaves the physical
     * effect unknown. The runtime failure path owns bench deassertion. */
    if (gpio_status || pwm_status)
        printk("ZARC-P01 OUTPUT-FAIL gpio=%d pwm=%d\n",gpio_status,pwm_status);
    return gpio_status || pwm_status ? -1 : 0;
}
static int source_start(void *context)
{
    (void)context;
    return !gpio_is_ready_dt(&button) ? -1 :
        gpio_pin_configure_dt(&button, GPIO_INPUT);
}
static int idle(void *context) { (void)context; return 0; }
static int source_event(void *context, const struct zarc_native_observation *o)
{
    (void)context; (void)o;
    return -1; /* No inbound route is configured for the input service. */
}
static int sink_start(void *context)
{
    (void)context;
    if (!gpio_is_ready_dt(&led) || !pwm_is_ready_dt(&pwm) ||
        gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE)) { return -1; }
    return output(0);
}
static int sink_stop(void *context)
{
    (void)context;
    return output(0);
}
static int broker(void *context, uint8_t resource, uint32_t value)
{
    (void)context;
    return resource == OUTPUT_RESOURCE ? output(value) : -1;
}
static int sink_event(void *context, const struct zarc_native_observation *o)
{
    (void)context;
    if (o->value != 0 && o->value != 1) { return -1; }
    /* Runtime checks destination authority before invoking native outputs. */
    return zarc_native_access(&runtime, SINK, OUTPUT_RESOURCE,
                              (uint32_t)o->value) == ZARC_OK ? 0 : -1;
}
static const struct zarc_native_descriptor source = {
    .id = SOURCE, .abi = ZARC_NATIVE_APP_ABI, .deadline_ms = DEADLINE_MS,
    .producer = "switch", .resources = 1u << INPUT_RESOURCE, .mandatory = true,
    .start = source_start, .stop = idle, .pause = idle, .resume = source_start,
    .event = source_event
};
static const struct zarc_native_descriptor sink = {
    .id = SINK, .abi = ZARC_NATIVE_APP_ABI, .deadline_ms = DEADLINE_MS,
    .producer = "lighting", .resources = 1u << OUTPUT_RESOURCE, .mandatory = true,
    .dependency_count = 1, .dependencies = {SOURCE},
    .start = sink_start, .stop = sink_stop, .pause = sink_stop,
    .resume = sink_start, .event = sink_event
};
static int publish(uint32_t generation, int value)
{
    struct zarc_native_observation o = {
        .version = 1, .epoch = runtime.epoch, .generation = generation,
        .tick = clock_ms(NULL), .value = value, .quality = ZARC_OBSERVATION_GOOD,
        .producer = "switch",
        /* The value comes from gpio_pin_get_dt() on the button above, so the
         * producer path is a target device driver read. The field states what
         * this path did, not what the platform underneath is: the same image on
         * an emulator reports the driver read it performs. */
        .origin = ZARC_OBSERVATION_ORIGIN_HARDWARE
    };
    uint8_t wire[ZARC_NATIVE_OBSERVATION_MAX];
    size_t size = 0;
    if (zarc_native_observation_encode(&o, wire, sizeof wire, &size) != ZARC_OK ||
        zarc_native_enqueue(&queue, SOURCE, SINK, INPUT_RESOURCE, wire, size) != ZARC_OK ||
        zarc_native_run_next(&queue) != ZARC_OK) { return -1; }
    return 0;
}
int main(void)
{
    const char *failure = "composition";
    if (zarc_native_init(&runtime, 2, 3, NULL, clock_ms, broker) != ZARC_OK ||
        zarc_native_register(&runtime, &sink) != ZARC_OK ||
        zarc_native_register(&runtime, &source) != ZARC_OK ||
        zarc_native_route_add(&runtime, SOURCE, SINK, INPUT_RESOURCE) != ZARC_OK ||
        zarc_native_compose(&runtime) != ZARC_OK ||
        zarc_native_queue_init(&queue, &runtime, 4, 4, &policy, &transitions) != ZARC_OK) {
        goto fault;
    }
    failure = "start";
    if (zarc_native_start_checked(&runtime, &policy, &transitions) != ZARC_OK ||
        !zarc_native_ready(&runtime) || transitions.count != 2 ||
        transitions.omitted || transitions.records[0].service != SOURCE ||
        transitions.records[1].service != SINK) { goto fault; }
    failure = "authority";
    if (zarc_native_access(&runtime, SOURCE, OUTPUT_RESOURCE, 1) != ZARC_DENIED) {
        goto fault;
    }
    printk("ZARC-P01 READY runtime=1 services=2\n");
    int previous = -1;
    uint32_t generation = 0;
    for (;;) {
        int value = gpio_pin_get_dt(&button);
        failure = "input";
        if (value < 0 || value > 1) { goto fault; }
        if (value != previous) {
            failure = "dispatch";
            if (generation == UINT32_MAX || publish(++generation, value) ||
                runtime.delivered != generation || !zarc_native_ready(&runtime)) {
                goto fault;
            }
            previous = value;
            printk("ZARC-P01 STATE %u input=%d delivered=%u\n",
                   (unsigned)generation, value, (unsigned)runtime.delivered);
        }
        k_msleep(10);
    }
fault:
    /* Best effort benign output deassertion; not a qualified safe state. */
    if (runtime.running || runtime.started) {
        if (zarc_native_queue_cancel(&queue)!=ZARC_OK)
            printk("ZARC-P01 CLEANUP FAIL queue\n");
        if (zarc_native_stop_checked(&runtime, &policy, &transitions) != ZARC_OK)
            printk("ZARC-P01 CLEANUP FAIL runtime\n");
    }
    if (gpio_is_ready_dt(&led) && pwm_is_ready_dt(&pwm) && sink_stop(NULL))
        printk("ZARC-P01 CLEANUP FAIL output\n");
    printk("ZARC-P01 FAIL %s\n", failure);
    return 1;
}
