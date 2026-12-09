/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RESOURCE_FEEDBACK_H
#define ZARC_RESOURCE_FEEDBACK_H
#include "zarc/resource_provider.h"

/* Single-owner adapter for synchronous, independently sampled feedback.
 * The selected target supplies an actual measurement callback, monotonic
 * clock and an approved tolerance. A callback acknowledgement is not proof
 * of physical effect. Provider generations must increase for this lifetime. */
struct zarc_resource_measurement {
    uint32_t generation,tick_ms,value;
    bool valid;
};
struct zarc_verified_resource {
    struct zarc_resource_provider native;
    int (*sample)(void *,struct zarc_resource_measurement *);
    uint32_t (*clock_ms)(void *);
    uint32_t tolerance,limit_ms,last_generation,last_clock;
    struct zarc_resource_measurement measurement;
    bool configured,attempted,ready,busy;
    bool require_initial;
    uint32_t initial_value;
};

static inline bool zarc_verified_sample(struct zarc_verified_resource *r,uint32_t begin)
{
    struct zarc_resource_measurement m={0,0,0,false};
    const int status=r->sample(r->native.context,&m);
    const uint32_t end=r->clock_ms(r->native.context);
    const bool monotonic=end>=begin && begin>=r->last_clock;
    if (monotonic) r->last_clock=end;
    r->measurement.valid=false;
    if (status || !monotonic || end-begin>r->limit_ms ||
        !m.valid || !m.generation || m.generation<=r->last_generation ||
        m.tick_ms<begin || m.tick_ms>end ||
        m.value<r->native.minimum || m.value>r->native.maximum) return false;
    r->last_generation=m.generation;
    r->measurement=m;
    return true;
}
static inline int zarc_verified_acquire(void *context)
{
    struct zarc_verified_resource *r=(struct zarc_verified_resource *)context;
    if (!r || !r->configured || r->busy || r->attempted) return 1;
    r->busy=true; r->ready=false; r->measurement.valid=false;
    const uint32_t begin=r->clock_ms(r->native.context);
    if (begin>=r->last_clock) {
        r->attempted=true;
        if (!r->native.acquire(r->native.context)) {
            const uint32_t initialized=r->clock_ms(r->native.context);
            /* Feedback must follow completed initialization, not merely
             * the beginning of the acquisition attempt. Bound the total. */
            if (initialized>=begin && initialized-begin<=r->limit_ms &&
                zarc_verified_sample(r,initialized) &&
                r->last_clock-begin<=r->limit_ms) {
                r->ready=true;
                if (r->require_initial) {
                    const uint32_t actual=r->measurement.value, expected=r->initial_value;
                    const uint32_t difference=actual>expected?actual-expected:expected-actual;
                    r->ready=difference<=r->tolerance;
                }
            }
            if (!r->ready) r->measurement.valid=false;
        }
    }
    r->busy=false;
    return !r->ready;
}
static inline int zarc_verified_release(void *context)
{
    struct zarc_verified_resource *r=(struct zarc_verified_resource *)context;
    if (!r || !r->configured || r->busy) return 1;
    r->ready=false; r->measurement.valid=false;
    if (!r->attempted) return 0;
    r->busy=true;
    const int result=r->native.release(r->native.context);
    if (!result) r->attempted=false;
    r->busy=false;
    return result;
}
static inline int zarc_verified_write(void *context,uint32_t value)
{
    struct zarc_verified_resource *r=(struct zarc_verified_resource *)context;
    if (!r || !r->configured || r->busy || !r->ready ||
        value<r->native.minimum || value>r->native.maximum) return 1;
    r->busy=true; r->ready=false; r->measurement.valid=false;
    const uint32_t begin=r->clock_ms(r->native.context);
    if (begin>=r->last_clock && !r->native.write(r->native.context,value)) {
        const uint32_t after_write=r->clock_ms(r->native.context);
        if (after_write>=begin && zarc_verified_sample(r,after_write) &&
            r->last_clock-begin<=r->limit_ms) {
            const uint32_t actual=r->measurement.value;
            const uint32_t difference=actual>value?actual-value:value-actual;
            r->ready=difference<=r->tolerance;
        }
    }
    if (!r->ready) r->measurement.valid=false;
    r->busy=false;
    return !r->ready;
}

/* Build a provider with the same logical semantics and identity. Storage
 * must remain valid while the bank is configured. The wrapper must not be
 * nested; zero initialize once and replace only after verified release of the
 * bank and an explicit deinitialization of this wrapper. */
static inline enum zarc_result zarc_verified_provider_init(
    struct zarc_verified_resource *r,const struct zarc_resource_provider *p,
    int (*sample)(void *,struct zarc_resource_measurement *),
    uint32_t (*clock_ms)(void *),uint32_t tolerance,uint32_t limit_ms,
    struct zarc_resource_provider *out)
{
    if (!r || !p || !out || p==out || !sample || !clock_ms || !limit_ms ||
        p->abi!=ZARC_RESOURCE_PROVIDER_ABI || !p->provider_id ||
        !p->provider_revision || !p->physical_id || !p->semantics_id ||
        !zarc_resource_bit(p->resource) || p->minimum>p->maximum ||
        tolerance>p->maximum-p->minimum || !p->acquire || !p->release || !p->write ||
        p->acquire==zarc_verified_acquire || p->release==zarc_verified_release ||
        p->write==zarc_verified_write) return ZARC_INVALID;
    if (r->configured) return ZARC_CONFLICT;
    struct zarc_resource_provider wrapper=*p;
    r->native=*p; r->sample=sample; r->clock_ms=clock_ms;
    r->tolerance=tolerance; r->limit_ms=limit_ms; r->configured=true;
    wrapper.context=r; wrapper.acquire=zarc_verified_acquire;
    wrapper.release=zarc_verified_release; wrapper.write=zarc_verified_write;
    *out=wrapper;
    return ZARC_OK;
}

/* Deliberate replacement and recovery lifecycle. The owning bank must have
 * been deconfigured and every acquisition released before this call; the
 * wrapper itself must be idle with no retained feedback. Deinitialization
 * clears the remembered generation sequence, clock, tolerance and policy, so
 * a restarted measurement provider whose generation counter begins again can
 * be installed by a fresh init. A provider that restarts without this step is
 * refused by the monotonic generation check, which cannot tell a reset from a
 * replay. Retained measurements belong to the caller and are not copied. */
static inline enum zarc_result zarc_verified_provider_deinit(
    struct zarc_verified_resource *r)
{
    if (!r || !r->configured) return ZARC_INVALID;
    if (r->busy || r->attempted || r->ready || r->measurement.valid)
        return ZARC_CONFLICT;
    *r=(struct zarc_verified_resource){0};
    return ZARC_OK;
}

/* For a target whose initialization contract includes an expected value.
 * Validate the policy before creating the wrapper. Every acquire (including
 * resume) must observe this value within tolerance before becoming ready. */
static inline enum zarc_result zarc_verified_provider_init_expected(
    struct zarc_verified_resource *r,const struct zarc_resource_provider *p,
    int (*sample)(void *,struct zarc_resource_measurement *),
    uint32_t (*clock_ms)(void *),uint32_t tolerance,uint32_t limit_ms,
    uint32_t initial_value,struct zarc_resource_provider *out)
{
    if (!p || initial_value<p->minimum || initial_value>p->maximum) return ZARC_INVALID;
    const enum zarc_result result=zarc_verified_provider_init(r,p,sample,clock_ms,tolerance,limit_ms,out);
    if (result==ZARC_OK) {
        r->require_initial=true;
        r->initial_value=initial_value;
    }
    return result;
}

/* Local owner only. A pause/stop must invalidate feedback by releasing the
 * associated bank; resuming must acquire and sample again. A provider restart
 * with a reset generation sequence requires deinit plus a fresh init. */
static inline enum zarc_result zarc_verified_read(struct zarc_verified_resource *r,
    uint32_t maximum_age_ms,struct zarc_resource_measurement *out)
{
    if (!r || !out || !r->configured || !maximum_age_ms) return ZARC_INVALID;
    if (r->busy) return ZARC_CONFLICT;
    r->busy=true;
    const uint32_t now=r->clock_ms(r->native.context);
    if (now<r->last_clock || !r->ready || !r->measurement.valid ||
        now<r->measurement.tick_ms || now-r->measurement.tick_ms>maximum_age_ms) {
        r->ready=false; r->measurement.valid=false; r->busy=false;
        return ZARC_UNAVAILABLE;
    }
    r->last_clock=now; *out=r->measurement; r->busy=false;
    return ZARC_OK;
}
#endif
