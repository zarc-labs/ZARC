/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-016)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Held progress-gated watchdog adapter awaiting the actual
 * driver binding and approved independent response; obligations are recorded
 * in docs/design/engineering-services/candidate-implementation-links.json.
 * It includes zarc/zephyr_health.h; nothing includes it. */
#ifndef ZARC_ZEPHYR_PROGRESS_WATCHDOG_H
#define ZARC_ZEPHYR_PROGRESS_WATCHDOG_H
#include <zephyr/drivers/watchdog.h>
#include "zarc/zephyr_health.h"

/* Designated independent native owner; a preconfigured watchdog channel
 * belongs exclusively to this binding. No setup, reset policy, fallback
 * feed or clock substitution. The hardware window must accommodate the
 * allocated observation and service interval. */
struct zarc_progress_watchdog {
    const struct device *device;
    int channel;
    k_tid_t owner;
    struct zarc_health_context contexts[ZARC_MAX_SERVICES];
    uint32_t epochs[ZARC_MAX_SERVICES],completed[ZARC_MAX_SERVICES];
    size_t count;
    uint64_t feeds,last_feed_tick,max_gap_ticks;
    int last_driver_status;
    bool bound,fault;
};
static inline enum zarc_result zarc_progress_watchdog_bind(
    struct zarc_progress_watchdog *w,const struct device *device,int channel,
    const struct zarc_health_context *contexts,size_t count,uint64_t max_gap_ticks)
{
    if (!w || !device || !device_is_ready(device) || channel<0 || !contexts ||
        !count || count>ZARC_MAX_SERVICES || !max_gap_ticks || k_is_in_isr())
        return ZARC_INVALID;
    if (w->bound) return ZARC_CONFLICT;
    struct zarc_health_report report;
    if (zarc_zephyr_health_report(contexts,count,&report)!=ZARC_OK || report.degraded)
        return ZARC_UNAVAILABLE;
    const k_tid_t owner=k_current_get();
    for (size_t i=0;i<count;++i)
        if (!contexts[i].periodic->owner || contexts[i].periodic->owner==owner ||
            !report.entries[i].epoch) return ZARC_DENIED;
    w->device=device; w->channel=channel; w->owner=owner;
    w->count=count; w->max_gap_ticks=max_gap_ticks;
    for (size_t i=0;i<count;++i) {
        w->contexts[i]=contexts[i];
        w->epochs[i]=report.entries[i].epoch;
        w->completed[i]=report.entries[i].completed;
    }
    w->last_feed_tick=(uint64_t)k_uptime_ticks(); w->bound=true;
    return ZARC_OK;
}
static inline enum zarc_result zarc_progress_watchdog_service(struct zarc_progress_watchdog *w)
{
    if (!w || !w->bound || k_is_in_isr() || w->owner!=k_current_get())
        return ZARC_DENIED;
    if (w->fault) return ZARC_UNAVAILABLE;
    struct zarc_health_report report;
    if (zarc_zephyr_health_report(w->contexts,w->count,&report)!=ZARC_OK || report.degraded) {
        w->fault=true; return ZARC_UNAVAILABLE;
    }
    bool fresh=true;
    for (size_t i=0;i<w->count;++i) {
        if (report.entries[i].epoch!=w->epochs[i] ||
            report.entries[i].completed<w->completed[i]) {
            w->fault=true; return ZARC_UNAVAILABLE;
        }
        if (report.entries[i].completed==w->completed[i]) fresh=false;
    }
    const uint64_t now=(uint64_t)k_uptime_ticks();
    if (now<w->last_feed_tick || now-w->last_feed_tick>w->max_gap_ticks ||
        w->feeds==UINT64_MAX) { w->fault=true; return ZARC_EXPIRED; }
    if (!fresh) return ZARC_UNAVAILABLE;
    /* Consume the observed progress before the driver call; an uncertain
     * feed result is not retried. No shared lock held across the driver. */
    for (size_t i=0;i<w->count;++i) w->completed[i]=report.entries[i].completed;
    w->last_driver_status=wdt_feed(w->device,w->channel);
    if (w->last_driver_status) { w->fault=true; return ZARC_UNAVAILABLE; }
    ++w->feeds; w->last_feed_tick=now;
    return ZARC_OK;
}
#endif
