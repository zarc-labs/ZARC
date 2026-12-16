/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/printk.h>
#include "zarc/native_app.h"
#include "zarc/zephyr_gpio_provider.h"
#include "zarc/resource_feedback.h"

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static struct zarc_resource_bank bank;
static struct zarc_zephyr_gpio_output gpio_output;
static struct zarc_verified_resource verified_output;
static uint32_t feedback_generation;
static struct zarc_native_app runtime;
static struct zarc_native_transition_report transitions;
static bool button_attempted,original_attempted;
static const struct zarc_native_transition_limits limits[]={
    {1,1000,1000,1000,1000},{2,1000,1000,1000,1000}};
static const struct zarc_native_lifecycle_policy policy={limits,2,ZARC_NATIVE_FAIL_STOP};

/* Independent fixture provider: the existing direct GPIO implementation
 * is used through the same provider contract, then replaced while stopped. */
static int original_acquire(void *p)
{
    const struct gpio_dt_spec *pin=p;
    if (!gpio_is_ready_dt(pin)) return -1;
    original_attempted=true;
    return gpio_pin_configure_dt(pin,GPIO_OUTPUT_INACTIVE);
}
static int original_release(void *p)
{
    const struct gpio_dt_spec *pin=p;
    if (!original_attempted) return 0;
    int result=gpio_pin_set_dt(pin,0);
    if (!result) result=gpio_pin_configure_dt(pin,GPIO_DISCONNECTED);
    if (!result) original_attempted=false;
    return result;
}
static int original_write(void *p,uint32_t value)
{
    return gpio_pin_set_dt((const struct gpio_dt_spec *)p,(int)value);
}
static int source_start(void *p)
{
    (void)p;
    if (!gpio_is_ready_dt(&button)) return -1;
    button_attempted=true;
    if (gpio_pin_configure_dt(&button,GPIO_INPUT)) return -1;
    /* Do not publish readiness until a fresh input sample succeeds. */
    const int value=gpio_pin_get_dt(&button);
    return value<0 || value>1;
}
static int source_stop(void *p)
{
    (void)p;
    if (!button_attempted) return 0;
    int result=gpio_pin_configure_dt(&button,GPIO_DISCONNECTED);
    if (!result) button_attempted=false;
    return result;
}
static int sink_start(void *p)
{
    (void)p; return zarc_resource_bank_start(&bank)!=ZARC_OK;
}
static int sink_stop(void *p)
{
    (void)p; return zarc_resource_bank_stop(&bank)!=ZARC_OK;
}
static uint32_t clock_ms(void *p) { (void)p; return k_uptime_get_32(); }
/* GPIO pin readback is a driver-level observation, not an electrical
 * measurement of the LED. The separate Renode LED oracle remains required. */
static int sample_output(void *p,struct zarc_resource_measurement *m)
{
    const struct zarc_zephyr_gpio_output *g=p;
    if (!zarc_zephyr_gpio_authorized(g) || !g->ready || feedback_generation==UINT32_MAX) return -1;
    const int value=gpio_pin_get_dt(&g->pin);
    if (value<0 || value>1) return -1;
    *m=(struct zarc_resource_measurement){++feedback_generation,k_uptime_get_32(),(uint32_t)value,true};
    return 0;
}
static int broker(void *p,uint8_t resource,uint32_t value)
{
    (void)p; return zarc_resource_bank_write(&bank,resource,value)!=ZARC_OK;
}
static int source_event(void *p,const struct zarc_native_observation *o)
{
    (void)p; (void)o; return -1;
}
static int sink_event(void *p,const struct zarc_native_observation *o)
{
    (void)p;
    if (o->value<0 || o->value>1) return -1;
    return zarc_native_access(&runtime,2,1,(uint32_t)o->value)!=ZARC_OK;
}
static bool compose(void)
{
    const struct zarc_native_descriptor source={.id=1,.abi=1,.deadline_ms=1000,
        .producer="button",.resources=1,.mandatory=true,
        .start=source_start,.stop=source_stop,.pause=source_stop,.resume=source_start,.event=source_event};
    const struct zarc_native_descriptor sink={.id=2,.abi=1,.deadline_ms=1000,
        .producer="led",.resources=2,.mandatory=true,.dependency_count=1,.dependencies={1},
        .start=sink_start,.stop=sink_stop,.pause=sink_stop,.resume=sink_start,.event=sink_event};
    return zarc_native_init(&runtime,2,3,NULL,clock_ms,broker)==ZARC_OK &&
        zarc_native_register(&runtime,&sink)==ZARC_OK &&
        zarc_native_register(&runtime,&source)==ZARC_OK &&
        zarc_native_route_add(&runtime,1,2,0)==ZARC_OK &&
        zarc_native_compose(&runtime)==ZARC_OK;
}
static bool dispatch_value(int value,uint32_t generation)
{
    if (!runtime.running || runtime.faulted || !zarc_ready(&runtime.logical) ||
        value<0 || value>1 || !generation) return false;
    struct zarc_native_observation observation={.version=1,.epoch=runtime.epoch,
        .generation=generation,.tick=k_uptime_get_32(),.value=value,.quality=1,.producer="button"};
    uint8_t bytes[72]; size_t size=0;
    return zarc_native_observation_encode(&observation,bytes,sizeof bytes,&size)==ZARC_OK &&
        zarc_native_dispatch_checked(&runtime,1,2,0,bytes,size,&policy,&transitions)==ZARC_OK;
}
static bool start_and_replace(void)
{
    const struct zarc_resource_provider original={.resource=1,.abi=ZARC_RESOURCE_PROVIDER_ABI,
        .provider_id=1,.provider_revision=1,.physical_id=1,.semantics_id=1,.maximum=1,
        .context=(void *)&led,.acquire=original_acquire,.release=original_release,.write=original_write};
    struct zarc_resource_provider replacement,verified;
    if (!compose() || zarc_resource_bank_configure(&bank,2,&original,1)!=ZARC_OK ||
        zarc_zephyr_gpio_provider_init(&gpio_output,&led,k_current_get(),1,2,1,1,1,&replacement)!=ZARC_OK ||
        zarc_verified_provider_init_expected(&verified_output,&replacement,sample_output,clock_ms,0,1000,0,&verified)!=ZARC_OK ||
        zarc_native_start_checked_timed(&runtime,&policy,&transitions,2000)!=ZARC_OK ||
        !dispatch_value(gpio_pin_get_dt(&button),1)) return false;
    /* Swap implementation, not the application descriptor or portable core. */
    if (zarc_native_stop_checked(&runtime,&policy,&transitions)!=ZARC_OK ||
        bank.acquired || original_attempted || button_attempted ||
        zarc_resource_bank_configure(&bank,2,&verified,1)!=ZARC_OK ||
        zarc_native_start_checked_timed(&runtime,&policy,&transitions,2000)!=ZARC_OK ||
        !zarc_native_ready(&runtime)) return false;
    struct zarc_resource_measurement before,after;
    if (zarc_verified_read(&verified_output,1000,&before)!=ZARC_OK ||
        zarc_native_pause_checked(&runtime,2,&policy,&transitions)!=ZARC_OK ||
        zarc_native_ready(&runtime) || bank.acquired ||
        zarc_verified_read(&verified_output,1000,&after)!=ZARC_UNAVAILABLE ||
        zarc_native_pause_checked(&runtime,1,&policy,&transitions)!=ZARC_OK ||
        button_attempted ||
        zarc_native_resume_checked(&runtime,2,&policy,&transitions)!=ZARC_UNAVAILABLE ||
        zarc_native_resume_checked(&runtime,1,&policy,&transitions)!=ZARC_OK ||
        zarc_native_resume_checked(&runtime,2,&policy,&transitions)!=ZARC_OK ||
        !zarc_native_ready(&runtime) ||
        zarc_verified_read(&verified_output,1000,&after)!=ZARC_OK ||
        after.generation<=before.generation || after.value!=0 || before.value!=0) return false;
    return zarc_native_access(&runtime,1,1,1)==ZARC_DENIED;
}
static void cleanup(void)
{
    if (runtime.running || runtime.started) {
        if (zarc_native_stop_checked(&runtime,&policy,&transitions)!=ZARC_OK)
            printk("ZARC-GPIO CLEANUP FAIL runtime\n");
    }
}
int main(void)
{
    if (!start_and_replace()) {
        cleanup();
        printk("ZARC-GPIO FAIL init\n");
        return 1;
    }
    int previous=-1;
    unsigned int seq=0;
    printk("ZARC-GPIO READY\n");
    while (1) {
        int value=gpio_pin_get_dt(&button);
        if (value<0 || (value!=previous && !dispatch_value(value,seq+1u))) {
            cleanup();
            printk("ZARC-GPIO FAIL io\n");
            return 1;
        }
        if (value!=previous) {
            struct zarc_resource_measurement actual;
            if (zarc_verified_read(&verified_output,1000,&actual)!=ZARC_OK || actual.value!=(uint32_t)value) {
                cleanup();
                printk("ZARC-GPIO FAIL feedback\n");
                return 1;
            }
            /* Driver-level readback, not a copy of the requested value.
             * Renode LED oracle independently checks the modeled effect. */
            printk("ZARC-GPIO %u button=%d led=%d\n",seq++,value,(int)actual.value);
            previous=value;
        }
        k_msleep(10);
    }
}
