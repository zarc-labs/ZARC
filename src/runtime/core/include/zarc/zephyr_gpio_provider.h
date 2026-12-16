/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_GPIO_PROVIDER_H
#define ZARC_ZEPHYR_GPIO_PROVIDER_H
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include "zarc/resource_provider.h"

/* Stable target-owned GPIO binding. Logical 0 is inactive, 1 active.
 * Device identity and pin allocation are supplied by reviewed composition.
 * Thread gating applies to this adapter; direct driver access must be
 * controlled by the target protection and integration policy. */
struct zarc_zephyr_gpio_output {
    struct gpio_dt_spec pin;
    k_tid_t owner;
    bool configured,attempted,ready;
};
static inline bool zarc_zephyr_gpio_authorized(const struct zarc_zephyr_gpio_output *g)
{
    return g && g->configured && !k_is_in_isr() && g->owner==k_current_get();
}
static inline int zarc_zephyr_gpio_acquire(void *context)
{
    struct zarc_zephyr_gpio_output *g=(struct zarc_zephyr_gpio_output *)context;
    if (!zarc_zephyr_gpio_authorized(g) || g->attempted || !gpio_is_ready_dt(&g->pin)) return -1;
    g->attempted=true;
    int result=gpio_pin_configure_dt(&g->pin,GPIO_OUTPUT_INACTIVE);
    g->ready=result==0;
    return result;
}
static inline int zarc_zephyr_gpio_release(void *context)
{
    struct zarc_zephyr_gpio_output *g=(struct zarc_zephyr_gpio_output *)context;
    if (!zarc_zephyr_gpio_authorized(g)) return -1;
    g->ready=false;
    if (!g->attempted) return 0;
    /* Inactivate first; disconnect only after successful safe command.
     * Failure retains ownership for explicit cleanup retry. */
    int result=gpio_pin_set_dt(&g->pin,0);
    if (!result) result=gpio_pin_configure_dt(&g->pin,GPIO_DISCONNECTED);
    if (!result) g->attempted=false;
    return result;
}
static inline int zarc_zephyr_gpio_write(void *context,uint32_t value)
{
    struct zarc_zephyr_gpio_output *g=(struct zarc_zephyr_gpio_output *)context;
    if (!zarc_zephyr_gpio_authorized(g) || !g->ready || value>1u) return -1;
    int result=gpio_pin_set_dt(&g->pin,(int)value);
    if (result) g->ready=false;
    return result;
}
static inline enum zarc_result zarc_zephyr_gpio_provider_init(
    struct zarc_zephyr_gpio_output *g,const struct gpio_dt_spec *pin,k_tid_t owner,
    uint8_t logical,uint32_t provider,uint32_t revision,uint32_t physical,
    uint32_t semantics,struct zarc_resource_provider *out)
{
    if (!g || !pin || !pin->port || !owner || !out ||
        !zarc_resource_bit(logical) || !provider || !revision || !physical || !semantics)
        return ZARC_INVALID;
    if (g->configured) return ZARC_CONFLICT;
    g->pin=*pin; g->owner=owner; g->configured=true;
    struct zarc_resource_provider p;
    memset(&p,0,sizeof p);
    p.resource=logical; p.abi=ZARC_RESOURCE_PROVIDER_ABI;
    p.provider_id=provider; p.provider_revision=revision;
    p.physical_id=physical; p.semantics_id=semantics;
    p.maximum=1; p.context=g;
    p.acquire=zarc_zephyr_gpio_acquire; p.release=zarc_zephyr_gpio_release;
    p.write=zarc_zephyr_gpio_write;
    *out=p;
    return ZARC_OK;
}
#endif
