/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/redundant_observation.h"

enum zarc_result zarc_redundant_open(struct zarc_redundant_receiver *r,
    uint32_t epoch, uint32_t max_age_ms, bool admitted)
{
    if (!r || !epoch || !max_age_ms) return ZARC_INVALID;
    if (!admitted) return ZARC_DENIED;
    if (r->configured && epoch <= r->epoch) return ZARC_CONFLICT;
    *r = (struct zarc_redundant_receiver){.epoch=epoch,
        .max_age_ms=max_age_ms,.configured=true};
    return ZARC_OK;
}

enum zarc_result zarc_redundant_path(struct zarc_redundant_receiver *r,
    uint8_t path, bool up)
{
    if (!r || !r->configured || path >= 2u) return ZARC_INVALID;
    const uint8_t bit = (uint8_t)(1u << path);
    if (up) r->available |= bit;
    else {
        r->available &= (uint8_t)~bit;
        r->seen_paths &= (uint8_t)~bit;
    }
    return ZARC_OK;
}

static enum zarc_result check_time(struct zarc_redundant_receiver *r,uint32_t now)
{
    if (now < r->clock_ms) {
        r->conflict = true;
        return ZARC_CONFLICT;
    }
    r->clock_ms = now;
    return r->conflict ? ZARC_CONFLICT : ZARC_OK;
}

enum zarc_result zarc_redundant_receive(struct zarc_redundant_receiver *r,
    uint8_t path, const struct zarc_path_observation *o,
    uint32_t now, bool trusted, bool *deliver)
{
    if (!r || !r->configured || !o || !deliver || path >= 2u || !o->sequence)
        return ZARC_INVALID;
    *deliver = false;
    if (!trusted || o->epoch != r->epoch) return ZARC_DENIED;
    if (check_time(r,now) != ZARC_OK) return ZARC_CONFLICT;
    const uint8_t bit = (uint8_t)(1u << path);
    if (!(r->available & bit)) return ZARC_UNAVAILABLE;
    if (o->timestamp_ms > now || now-o->timestamp_ms > r->max_age_ms)
        return ZARC_EXPIRED;
    if (r->seen && o->sequence < r->last.sequence) return ZARC_EXPIRED;
    if (r->seen && o->sequence == r->last.sequence) {
        if (o->timestamp_ms != r->last.timestamp_ms || o->value != r->last.value) {
            r->conflict = true;
            return ZARC_CONFLICT;
        }
        /* An exact duplicate may add path provenance, never delivery. */
        r->seen_paths |= bit;
        return ZARC_OK;
    }
    if (r->seen && o->timestamp_ms < r->last.timestamp_ms) return ZARC_EXPIRED;
    r->last = *o;
    r->seen = true;
    r->seen_paths = bit;
    *deliver = true;
    return ZARC_OK;
}

enum zarc_result zarc_redundant_read(struct zarc_redundant_receiver *r,
    uint32_t now, struct zarc_path_observation *out)
{
    if (!r || !r->configured || !out) return ZARC_INVALID;
    if (check_time(r,now) != ZARC_OK) return ZARC_CONFLICT;
    if (!r->seen || !(r->seen_paths & r->available)) return ZARC_UNAVAILABLE;
    if (now-r->last.timestamp_ms > r->max_age_ms) return ZARC_EXPIRED;
    *out = r->last;
    return ZARC_OK;
}
