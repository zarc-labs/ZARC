/* SPDX-License-Identifier: MIT */
#ifndef ZARC_RESOURCE_PROVIDER_H
#define ZARC_RESOURCE_PROVIDER_H
#include "zarc/core.h"
#include <string.h>

/* Single-owner, statically bounded platform adapter. Provider callbacks must
 * return and release must tolerate a failed acquisition attempt. A physical
 * identity is a trusted platform declaration, not hardware discovery. The
 * native application runtime remains responsible for service ownership. */
#define ZARC_RESOURCE_PROVIDER_ABI 1u
struct zarc_resource_provider {
    uint8_t resource;
    uint32_t abi, provider_id, provider_revision, physical_id, semantics_id;
    uint32_t minimum, maximum;
    void *context;
    int (*acquire)(void *), (*release)(void *);
    int (*write)(void *,uint32_t);
};
struct zarc_resource_bank {
    struct zarc_resource_provider providers[ZARC_MAX_RESOURCES];
    uint16_t selected,acquired,unavailable;
    bool configured,running,busy;
    bool acquisition_failed,rollback_failed;
};

static inline uint16_t zarc_resource_bit(uint8_t resource)
{
    return resource<ZARC_MAX_RESOURCES?(uint16_t)(1u<<resource):0;
}

/* Zero initialize before first configuration. Exact logical resource mask;
 * duplicate resource or declared physical identity is rejected. Once
 * configured, substitution must preserve the logical semantics and range.
 * It is only allowed after every previous acquisition has been released.
 * A different logical allocation requires a fresh bank after every old
 * reference is removed and the stopped bank's evidence is retained. */
static inline enum zarc_result zarc_resource_bank_configure(struct zarc_resource_bank *bank,
    uint16_t selected,const struct zarc_resource_provider *providers,size_t count)
{
    if (!bank || !selected || !providers || !count || count>ZARC_MAX_RESOURCES) return ZARC_INVALID;
    if (bank->busy || bank->running || bank->acquired) return ZARC_CONFLICT;
    if (bank->configured && selected!=bank->selected) return ZARC_INCOMPATIBLE;
    struct zarc_resource_bank candidate;
    memset(&candidate,0,sizeof candidate);
    candidate.selected=selected;
    for (size_t i=0;i<count;++i) {
        const struct zarc_resource_provider *p=&providers[i];
        const uint16_t bit=zarc_resource_bit(p->resource);
        if (!bit || !(selected&bit) || p->abi!=ZARC_RESOURCE_PROVIDER_ABI ||
            !p->provider_id || !p->provider_revision || !p->physical_id || !p->semantics_id ||
            p->minimum>p->maximum || !p->acquire || !p->release || !p->write) return ZARC_INVALID;
        if (candidate.acquired&bit) return ZARC_CONFLICT;
        for (size_t j=0;j<i;++j)
            if (providers[j].physical_id==p->physical_id) return ZARC_CONFLICT;
        if (bank->configured) {
            const struct zarc_resource_provider *old=&bank->providers[p->resource];
            if (old->abi!=p->abi || old->semantics_id!=p->semantics_id ||
                old->minimum!=p->minimum || old->maximum!=p->maximum) return ZARC_INCOMPATIBLE;
        }
        candidate.providers[p->resource]=*p;
        candidate.acquired|=bit; /* Inventory only until validation completes. */
    }
    if (candidate.acquired!=selected) return ZARC_INVALID;
    candidate.acquired=0;
    candidate.configured=true;
    *bank=candidate;
    return ZARC_OK;
}

/* Release the whole configuration. Substitution through configure preserves the
 * logical resource mask; deliberately replacing the mask requires this explicit
 * deconfiguration first. Refused while anything is running or owned. */
static inline enum zarc_result zarc_resource_bank_deconfigure(struct zarc_resource_bank *bank)
{
    if (!bank || !bank->configured) return ZARC_INVALID;
    if (bank->busy || bank->running || bank->acquired) return ZARC_CONFLICT;
    *bank=(struct zarc_resource_bank){0};
    return ZARC_OK;
}

/* Reverse-order cleanup. A failed release remains acquired and prevents
 * releasing earlier resources until a deliberate later stop retry. */
static inline enum zarc_result zarc_resource_bank_stop(struct zarc_resource_bank *bank)
{
    if (!bank || !bank->configured) return ZARC_INVALID;
    if (bank->busy) return ZARC_CONFLICT;
    bank->running=false;
    bank->busy=true;
    for (unsigned index=ZARC_MAX_RESOURCES;index>0;--index) {
        const uint8_t id=(uint8_t)(index-1);
        const uint16_t bit=zarc_resource_bit(id);
        if (!(bank->acquired&bit)) continue;
        struct zarc_resource_provider *p=&bank->providers[id];
        if (p->release(p->context)!=0) {
            bank->busy=false;
            return ZARC_UNAVAILABLE;
        }
        bank->acquired&=(uint16_t)~bit;
    }
    bank->unavailable=0;
    bank->busy=false;
    return ZARC_OK;
}

static inline enum zarc_result zarc_resource_bank_start(struct zarc_resource_bank *bank)
{
    if (!bank || !bank->configured) return ZARC_INVALID;
    if (bank->busy || bank->running || bank->acquired) return ZARC_CONFLICT;
    bank->busy=true;
    bank->unavailable=0;
    bank->acquisition_failed=false; bank->rollback_failed=false;
    for (uint8_t id=0;id<ZARC_MAX_RESOURCES;++id) {
        const uint16_t bit=zarc_resource_bit(id);
        if (!(bank->selected&bit)) continue;
        struct zarc_resource_provider *p=&bank->providers[id];
        bank->acquired|=bit; /* The attempt may acquire resources before failing. */
        if (p->acquire(p->context)!=0) {
            bank->busy=false;
            bank->acquisition_failed=true;
            bank->rollback_failed=zarc_resource_bank_stop(bank)!=ZARC_OK;
            return ZARC_UNAVAILABLE;
            enum zarc_result cleanup=zarc_resource_bank_stop(bank);
            /* Acquisition failed. UNAVAILABLE means every earlier acquisition
             * was released; CONFLICT means at least one could not be released
             * and remains owned, so the caller must not treat the bank as clean. */
            return cleanup==ZARC_OK ? ZARC_UNAVAILABLE : ZARC_CONFLICT;
        }
    }
    bank->running=true;
    bank->busy=false;
    return ZARC_OK;
}

/* Trusted broker entry, not an alternative to zarc_native_access.
 * A failed callback invalidates that resource until stop/start. Independent
 * resources remain usable. Success means callback success, not feedback or
 * verified physical effect. No implicit retry of a failed write. */
static inline enum zarc_result zarc_resource_bank_write(struct zarc_resource_bank *bank,uint8_t id,uint32_t value)
{
    if (!bank || !bank->configured) return ZARC_INVALID;
    if (bank->busy) return ZARC_CONFLICT;
    const uint16_t bit=zarc_resource_bit(id);
    if (!bit || !(bank->selected&bit)) return ZARC_DENIED;
    if (!bank->running || !(bank->acquired&bit) || (bank->unavailable&bit)) return ZARC_UNAVAILABLE;
    struct zarc_resource_provider *p=&bank->providers[id];
    if (value<p->minimum || value>p->maximum) return ZARC_INVALID;
    bank->busy=true;
    const int result=p->write(p->context,value);
    bank->busy=false;
    if (result) {
        bank->unavailable|=bit;
        return ZARC_UNAVAILABLE;
    }
    return ZARC_OK;
}
#endif
