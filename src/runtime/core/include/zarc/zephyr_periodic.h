/* SPDX-License-Identifier: MIT */
#ifndef ZARC_ZEPHYR_PERIODIC_H
#define ZARC_ZEPHYR_PERIODIC_H
#include <zephyr/kernel.h>
#include "zarc/periodic_supervision.h"

/* Stable, zero-initialized storage; one designated worker owns begin and
 * completion. Timer expiry independently samples monotonic native ticks.
 * Period/deadline/slack are allocated in native ticks. Never move a live
 * object or destroy it while the timer callback can access it. */
struct zarc_zephyr_periodic {
    struct k_timer timer;
    struct k_sem release;
    struct k_spinlock lock;
    struct zarc_periodic monitor;
    k_tid_t owner;
    bool running;
};
static inline uint32_t zarc_zephyr_periodic_now(void)
{
    return (uint32_t)k_uptime_ticks();
}
static inline void zarc_zephyr_periodic_expiry(struct k_timer *timer)
{
    struct zarc_zephyr_periodic *p=CONTAINER_OF(timer,struct zarc_zephyr_periodic,timer);
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    bool running=p->running;
    if (running) (void)zarc_periodic_poll(&p->monitor,zarc_zephyr_periodic_now());
    k_spin_unlock(&p->lock,key);
    if (running) k_sem_give(&p->release);
}
static inline enum zarc_result zarc_zephyr_periodic_start(
    struct zarc_zephyr_periodic *p,uint32_t epoch,uint32_t period,
    uint32_t slack,uint32_t deadline)
{
    if (!p || k_is_in_isr() || p->monitor.configured) return ZARC_INVALID;
    enum zarc_result result=zarc_periodic_init(&p->monitor,epoch,
        zarc_zephyr_periodic_now(),period,slack,deadline);
    if (result!=ZARC_OK) return result;
    p->owner=k_current_get();
    k_sem_init(&p->release,0,1);
    k_timer_init(&p->timer,zarc_zephyr_periodic_expiry,NULL);
    p->running=true;
    k_timer_start(&p->timer,K_TICKS(period),K_TICKS(period));
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_periodic_begin(
    struct zarc_zephyr_periodic *p,k_timeout_t timeout)
{
    if (!p || k_is_in_isr() || p->owner!=k_current_get()) return ZARC_DENIED;
    if (k_sem_take(&p->release,timeout)!=0) return ZARC_UNAVAILABLE;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    enum zarc_result result=p->running ?
        zarc_periodic_begin(&p->monitor,p->monitor.epoch,zarc_zephyr_periodic_now()) :
        ZARC_UNAVAILABLE;
    k_spin_unlock(&p->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_periodic_complete(
    struct zarc_zephyr_periodic *p,bool logical_ok)
{
    if (!p || k_is_in_isr() || p->owner!=k_current_get()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    enum zarc_result result=p->running ?
        zarc_periodic_complete(&p->monitor,p->monitor.epoch,zarc_zephyr_periodic_now(),logical_ok) :
        ZARC_UNAVAILABLE;
    k_spin_unlock(&p->lock,key);
    return result;
}
/* Coherent observation; also checks the time at the observation boundary. */
static inline enum zarc_result zarc_zephyr_periodic_snapshot(
    struct zarc_zephyr_periodic *p,struct zarc_periodic *out)
{
    if (!p || !out) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    enum zarc_result result=p->running ?
        zarc_periodic_poll(&p->monitor,zarc_zephyr_periodic_now()) : ZARC_UNAVAILABLE;
    *out=p->monitor;
    k_spin_unlock(&p->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_periodic_stop(struct zarc_zephyr_periodic *p)
{
    if (!p || k_is_in_isr() || p->owner!=k_current_get()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    p->running=false;
    k_spin_unlock(&p->lock,key);
    k_timer_stop(&p->timer);
    /* Terminal stop: the object stays allocated; no restart/reinit. */
    return ZARC_OK;
}
#endif
