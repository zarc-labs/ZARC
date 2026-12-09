/* SPDX-License-Identifier: MIT */
#include "zarc/replica_observation.h"

enum zarc_result zarc_replica_open(struct zarc_replica_pair *p,uint32_t epoch,bool admitted)
{
    if (!p || !epoch) return ZARC_INVALID;
    if (!admitted) return ZARC_DENIED;
    if (p->configured && epoch <= p->epoch) return ZARC_CONFLICT;
    *p = (struct zarc_replica_pair){.epoch=epoch,.configured=true};
    return ZARC_OK;
}

static enum zarc_result clock_check(struct zarc_replica_pair *p,uint32_t now)
{
    if (now < p->last_clock) p->fault = true;
    else p->last_clock = now;
    if (p->fault) return ZARC_CONFLICT;
    if (p->pending && now >= p->deadline_ms) {
        p->pending = false;
        p->fault = true;
        return ZARC_EXPIRED;
    }
    return ZARC_OK;
}

enum zarc_result zarc_replica_begin(struct zarc_replica_pair *p,uint32_t grant,
    uint32_t now,uint32_t deadline)
{
    if (!p || !p->configured || !grant || deadline<=now) return ZARC_INVALID;
    /* Propagate the clock/deadline result exactly as submit and finish do; a
     * regressed clock must not be reported as a generic conflict here. */
    enum zarc_result rc=clock_check(p,now);
    if (rc!=ZARC_OK) return rc;
    if (p->pending || grant<=p->grant) return ZARC_CONFLICT;
    p->grant=grant;
    p->deadline_ms=deadline;
    p->received=0;
    p->pending=true;
    return ZARC_OK;
}

enum zarc_result zarc_replica_submit(struct zarc_replica_pair *p,uint8_t slot,
    uint32_t epoch,uint32_t grant,uint32_t value,uint32_t now)
{
    if (!p || !p->configured || slot>=2u) return ZARC_INVALID;
    if (epoch!=p->epoch || grant!=p->grant) return ZARC_DENIED;
    enum zarc_result rc=clock_check(p,now);
    if (rc!=ZARC_OK) return rc;
    if (!p->pending) return ZARC_UNAVAILABLE;
    const uint8_t bit=(uint8_t)(1u<<slot);
    if (p->received&bit) {
        if (p->result[slot]!=value) {
            p->fault=true;
            return ZARC_CONFLICT;
        }
        return ZARC_OK;
    }
    p->received|=bit;
    p->result[slot]=value;
    if (p->received==3u && p->result[0]!=p->result[1]) {
        p->fault=true;
        return ZARC_CONFLICT;
    }
    return ZARC_OK;
}

enum zarc_result zarc_replica_finish(struct zarc_replica_pair *p,uint32_t now,uint32_t *out)
{
    if (!p || !p->configured || !out) return ZARC_INVALID;
    enum zarc_result rc=clock_check(p,now);
    if (rc!=ZARC_OK) return rc;
    if (!p->pending || p->received!=3u) return ZARC_UNAVAILABLE;
    *out=p->result[0];
    p->pending=false;
    return ZARC_OK;
}
