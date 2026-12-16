/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ZEPHYR_PERIODIC_H
#define ZARC_ZEPHYR_PERIODIC_H
#include <zephyr/kernel.h>
#include "zarc/periodic_supervision.h"
#include "zarc/campaign_capture.h"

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
    uint64_t full_tick;
    struct zarc_campaign_capture *capture;
    int (*marker_write)(void *, bool);
    void *marker_context;
    bool marker_high;
};
static inline uint32_t zarc_zephyr_periodic_now(void)
{
    return (uint32_t)k_uptime_ticks();
}
/* Check the native 64-bit time base before narrowing for the portable
 * wrap-aware monitor. A complete lost wrap cannot look like fresh time. */
static inline enum zarc_result zarc_zephyr_periodic_poll_full(
    struct zarc_zephyr_periodic *p,uint64_t tick)
{
    if (tick<p->full_tick || tick-p->full_tick>=UINT64_C(0x80000000)) {
        p->monitor.clock_fault=true; return ZARC_UNAVAILABLE;
    }
    p->full_tick=tick;
    return zarc_periodic_poll(&p->monitor,(uint32_t)tick);
}
static inline void zarc_zephyr_periodic_expiry(struct k_timer *timer)
{
    struct zarc_zephyr_periodic *p=CONTAINER_OF(timer,struct zarc_zephyr_periodic,timer);
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    bool running=p->running;
    if (running) {
        if (p->capture) {
            if (p->marker_write && !p->capture->fault) {
                if (p->marker_high || p->marker_write(p->marker_context,true))
                    zarc_campaign_loss(p->capture);
                else p->marker_high=true;
            }
            zarc_campaign_release(p->capture, (uint64_t)k_uptime_ticks());
        }
        (void)zarc_zephyr_periodic_poll_full(p,(uint64_t)k_uptime_ticks());
    }
    k_spin_unlock(&p->lock,key);
    if (running) k_sem_give(&p->release);
}
/* Attach zero-initialized, dedicated capture storage before starting the timer.
 * The capture must outlive the periodic object. Drain only through the locked
 * reader below. Internal clock observations are not independent instrument data. */
static inline enum zarc_result zarc_zephyr_periodic_attach_capture(
    struct zarc_zephyr_periodic *p,struct zarc_campaign_capture *capture)
{
    if (!p || !capture || k_is_in_isr() || p->monitor.configured || p->capture ||
        capture->released || capture->completed || capture->lost || capture->fault)
        return ZARC_INVALID;
    p->capture=capture;
    return ZARC_OK;
}
/* Lab-only marker provider, installed before start and after capture.
 * Provider must already drive inactive and be bounded, nonblocking,
 * ISR-safe, exclusively allocated and safe under this spinlock.
 * Failure invalidates evidence, not the existing control policy. */
static inline enum zarc_result zarc_zephyr_periodic_attach_marker(
    struct zarc_zephyr_periodic *p,int (*write)(void *,bool),void *context)
{
    if (!p || !p->capture || !write || !context || k_is_in_isr() ||
        p->monitor.configured || p->marker_write) return ZARC_INVALID;
    p->marker_write=write;
    p->marker_context=context;
    return ZARC_OK;
}
static inline enum zarc_result zarc_zephyr_periodic_capture_read(
    struct zarc_zephyr_periodic *p,struct zarc_campaign_sample *out,
    struct zarc_campaign_status *status)
{
    if (!p || !p->capture || !out || !status || k_is_in_isr()) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    bool available=zarc_campaign_read(p->capture,out);
    *status=zarc_campaign_status_get(p->capture);
    k_spin_unlock(&p->lock,key);
    return available ? ZARC_OK : ZARC_UNAVAILABLE;
}
static inline enum zarc_result zarc_zephyr_periodic_start(
    struct zarc_zephyr_periodic *p,uint32_t epoch,uint32_t period,
    uint32_t slack,uint32_t deadline)
{
    if (!p || k_is_in_isr() || p->monitor.configured) return ZARC_INVALID;
    p->full_tick=(uint64_t)k_uptime_ticks();
    enum zarc_result result=zarc_periodic_init(&p->monitor,epoch,
        (uint32_t)p->full_tick,period,slack,deadline);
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
    const uint64_t tick=(uint64_t)k_uptime_ticks();
    enum zarc_result result=p->running ? zarc_zephyr_periodic_poll_full(p,tick) : ZARC_UNAVAILABLE;
    if (result==ZARC_OK) result=zarc_periodic_begin(&p->monitor,p->monitor.epoch,(uint32_t)tick);
    k_spin_unlock(&p->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_periodic_complete(
    struct zarc_zephyr_periodic *p,bool logical_ok)
{
    if (!p || k_is_in_isr() || p->owner!=k_current_get()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    const uint64_t tick=(uint64_t)k_uptime_ticks();
    enum zarc_result result=ZARC_UNAVAILABLE;
    if (p->running) {
        (void)zarc_zephyr_periodic_poll_full(p,tick);
        result=zarc_periodic_complete(&p->monitor,p->monitor.epoch,(uint32_t)tick,logical_ok);
    }
    if (p->capture && p->running) {
        if (p->marker_write && p->marker_high) {
            if (p->marker_write(p->marker_context,false))
                zarc_campaign_loss(p->capture);
            else p->marker_high=false;
        }
        zarc_campaign_complete(p->capture,(uint64_t)k_uptime_ticks(),result==ZARC_OK && logical_ok);
    }
    k_spin_unlock(&p->lock,key);
    return result;
}
/* Coherent observation; also checks the time at the observation boundary. */
static inline enum zarc_result zarc_zephyr_periodic_snapshot_at(
    struct zarc_zephyr_periodic *p,struct zarc_periodic *out,uint64_t *observed_tick)
{
    if (!p || !out || !observed_tick) return ZARC_INVALID;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    const uint64_t tick=(uint64_t)k_uptime_ticks();
    enum zarc_result result=p->running ?
        zarc_zephyr_periodic_poll_full(p,tick) : ZARC_UNAVAILABLE;
    *out=p->monitor;
    *observed_tick=tick;
    k_spin_unlock(&p->lock,key);
    return result;
}
static inline enum zarc_result zarc_zephyr_periodic_snapshot(
    struct zarc_zephyr_periodic *p,struct zarc_periodic *out)
{
    uint64_t observed_tick;
    return zarc_zephyr_periodic_snapshot_at(p,out,&observed_tick);
}
static inline enum zarc_result zarc_zephyr_periodic_stop(struct zarc_zephyr_periodic *p)
{
    if (!p || k_is_in_isr() || p->owner!=k_current_get()) return ZARC_DENIED;
    k_spinlock_key_t key=k_spin_lock(&p->lock);
    p->running=false;
    bool marker_ok=true;
    if (p->capture && (p->capture->active || p->marker_high)) {
        zarc_campaign_loss(p->capture);
        /* Cleanup transition is not a valid completion. */
        p->capture->active=false;
        if (p->marker_high && p->marker_write) {
            marker_ok=p->marker_write(p->marker_context,false)==0;
            if (marker_ok) p->marker_high=false;
        }
    }
    k_spin_unlock(&p->lock,key);
    k_timer_stop(&p->timer);
    /* Terminal stop: the object stays allocated; no restart/reinit.
     * Explicit stop retry can finish an unsuccessful marker cleanup. */
    return marker_ok?ZARC_OK:ZARC_UNAVAILABLE;
}
#endif
