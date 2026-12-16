/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/broker_lease.h"

static bool elapsed(uint32_t now_ms, uint32_t deadline_ms)
{
    return (int32_t)(now_ms - deadline_ms) >= 0;
}

static void clear_owner(struct zarc_broker *broker)
{
    broker->held = false;
    broker->owner = 0;
    broker->expiry_ms = 0;
}

static void expire_if_needed(struct zarc_broker *broker, uint32_t now_ms)
{
    if (broker->held && elapsed(now_ms, broker->expiry_ms)) {
        clear_owner(broker);
        ++broker->expiries;
    }
}

enum zarc_result zarc_broker_init(struct zarc_broker *broker,
    const struct zarc_broker_config *config)
{
    if (!broker || !config) return ZARC_INVALID;
    if (!config->lease_ms || config->lease_ms > ZARC_BROKER_TIME_MAX)
        return ZARC_INVALID;
    if (config->max_lease_ms < config->lease_ms ||
        config->max_lease_ms > ZARC_BROKER_TIME_MAX)
        return ZARC_INVALID;
    if (broker->configured) return ZARC_CONFLICT;
    struct zarc_broker next = {0};
    next.lease_ms = config->lease_ms;
    next.max_lease_ms = config->max_lease_ms;
    next.configured = true;
    *broker = next;
    return ZARC_OK;
}

enum zarc_result zarc_broker_acquire(struct zarc_broker *broker, uint32_t guest,
    uint32_t now_ms, uint32_t *token)
{
    if (!broker || !broker->configured || !token) return ZARC_INVALID;
    if (!guest) return ZARC_INVALID;
    expire_if_needed(broker, now_ms);
    if (broker->held) {
        ++broker->denials;
        return ZARC_CONFLICT;
    }
    if (broker->token == UINT32_MAX) {
        ++broker->denials;
        return ZARC_FULL;
    }
    ++broker->token;
    broker->owner = guest;
    broker->granted_ms = now_ms;
    broker->expiry_ms = now_ms + broker->lease_ms;
    broker->held = true;
    ++broker->acquisitions;
    *token = broker->token;
    return ZARC_OK;
}

enum zarc_result zarc_broker_renew(struct zarc_broker *broker, uint32_t guest,
    uint32_t token, uint32_t now_ms)
{
    if (!broker || !broker->configured) return ZARC_INVALID;
    if (!broker->held || broker->owner != guest || broker->token != token) {
        ++broker->denials;
        return ZARC_DENIED;
    }
    if (elapsed(now_ms, broker->expiry_ms)) {
        clear_owner(broker);
        ++broker->expiries;
        return ZARC_EXPIRED;
    }
    /* Hard ceiling from the original grant. */
    if (elapsed(now_ms, broker->granted_ms + broker->max_lease_ms)) {
        clear_owner(broker);
        ++broker->expiries;
        return ZARC_EXPIRED;
    }
    const uint32_t limit = broker->granted_ms + broker->max_lease_ms;
    const uint32_t remaining = limit - now_ms;
    broker->expiry_ms = now_ms + (broker->lease_ms > remaining ? remaining : broker->lease_ms);
    ++broker->renewals;
    return ZARC_OK;
}

enum zarc_result zarc_broker_release(struct zarc_broker *broker, uint32_t guest,
    uint32_t token)
{
    if (!broker || !broker->configured) return ZARC_INVALID;
    if (!broker->held || broker->owner != guest || broker->token != token) {
        ++broker->denials;
        return ZARC_DENIED;
    }
    clear_owner(broker);
    ++broker->releases;
    return ZARC_OK;
}

bool zarc_broker_owned(const struct zarc_broker *broker, uint32_t guest,
    uint32_t token, uint32_t now_ms)
{
    if (!broker || !broker->configured || !broker->held) return false;
    if (!guest || broker->owner != guest || broker->token != token) return false;
    return !elapsed(now_ms, broker->expiry_ms);
}

enum zarc_result zarc_broker_poll(struct zarc_broker *broker, uint32_t now_ms)
{
    if (!broker || !broker->configured) return ZARC_INVALID;
    expire_if_needed(broker, now_ms);
    return ZARC_OK;
}
