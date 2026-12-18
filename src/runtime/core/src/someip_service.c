/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/someip_service.h"

static bool elapsed(uint32_t now_ms, uint32_t deadline_ms)
{
    return (int32_t)(now_ms - deadline_ms) >= 0;
}

static struct zarc_someip_service *find_service(struct zarc_someip *node,
    uint16_t service, uint16_t instance)
{
    for (size_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index) {
        struct zarc_someip_service *entry = &node->services[index];
        if (entry->service == service && entry->instance == instance)
            return entry;
    }
    return NULL;
}

static struct zarc_someip_subscription *find_subscription(
    struct zarc_someip *node, uint16_t consumer, uint16_t service,
    uint16_t instance)
{
    for (size_t index = 0; index < ZARC_SOMEIP_SUBSCRIPTIONS; ++index) {
        struct zarc_someip_subscription *entry = &node->subscriptions[index];
        if (entry->consumer == consumer && entry->service == service &&
            entry->instance == instance)
            return entry;
    }
    return NULL;
}

static bool has_live_subscription(const struct zarc_someip *node,
    uint16_t service, uint16_t instance, uint32_t now_ms)
{
    for (size_t i = 0; i < ZARC_SOMEIP_SUBSCRIPTIONS; ++i) {
        const struct zarc_someip_subscription *s = &node->subscriptions[i];
        if (s->active && s->service == service && s->instance == instance &&
            !elapsed(now_ms, s->expiry_ms)) return true;
    }
    return false;
}

static bool ttl_valid(const struct zarc_someip *node, uint32_t ttl_ms)
{
    return ttl_ms && ttl_ms <= node->config.max_ttl_ms;
}

/* Issue #1212: elapsed() compares in the signed 32-bit half-space, so an
 * expiry instant at or beyond 0x80000000 would compare as already expired
 * (or, worse, wrap a fresh deadline into the past). The expiry instant is
 * therefore required to stay inside that half-space; an offer or subscription
 * whose deadline would leave it is refused, never wrapped. */
static bool expiry_representable(uint32_t now_ms, uint32_t ttl_ms)
{
    return now_ms <= 0x7FFFFFFFu && ttl_ms <= 0x7FFFFFFFu - now_ms;
}

static bool service_available(const struct zarc_someip_service *entry,
    uint32_t now_ms)
{
    return entry->offered && !elapsed(now_ms, entry->expiry_ms);
}

enum zarc_result zarc_someip_init(struct zarc_someip *node,
    const struct zarc_someip_config *config)
{
    if (!node || !config) return ZARC_INVALID;
    if (!config->max_ttl_ms || config->max_ttl_ms > 0x7FFFFFFFu)
        return ZARC_INVALID;
    if (node->configured) return ZARC_CONFLICT;
    struct zarc_someip next = {0};
    next.config = *config;
    next.configured = true;
    *node = next;
    return ZARC_OK;
}

enum zarc_result zarc_someip_offer(struct zarc_someip *node, uint16_t service,
    uint16_t instance, uint8_t major, uint32_t minor, uint32_t ttl_ms,
    uint32_t now_ms)
{
    if (!node || !node->configured) return ZARC_INVALID;
    if (!service || !instance || !major) return ZARC_INVALID;
    if (!ttl_valid(node, ttl_ms)) return ZARC_INVALID;
    if (!expiry_representable(now_ms, ttl_ms)) return ZARC_INVALID;
    struct zarc_someip_service *entry = find_service(node, service, instance);
    if (entry) {
        if (entry->offered && elapsed(now_ms, entry->expiry_ms)) {
            entry->offered = false;
            ++node->expired_services;
        }
        /* A different major version is a different service; it requires an
         * explicit stop-offer before a restart. */
        if (entry->offered && entry->major != major) return ZARC_CONFLICT;
        entry->major = major;
        entry->minor = minor;
        entry->offered = true;
        entry->expiry_ms = now_ms + ttl_ms;
        ++entry->offers;
        ++node->offers;
        return ZARC_OK;
    }
    for (size_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index) {
        struct zarc_someip_service *free_entry = &node->services[index];
        if (free_entry->service && (service_available(free_entry, now_ms) ||
            has_live_subscription(node, free_entry->service, free_entry->instance, now_ms))) continue;
        if (free_entry->offered) ++node->expired_services;
        *free_entry = (struct zarc_someip_service){0};
        free_entry->service = service;
        free_entry->instance = instance;
        free_entry->major = major;
        free_entry->minor = minor;
        free_entry->offered = true;
        free_entry->expiry_ms = now_ms + ttl_ms;
        free_entry->offers = 1u;
        ++node->offers;
        return ZARC_OK;
    }
    return ZARC_FULL;
}

enum zarc_result zarc_someip_stop_offer(struct zarc_someip *node,
    uint16_t service, uint16_t instance, uint8_t major, uint32_t now_ms)
{
    if (!node || !node->configured) return ZARC_INVALID;
    (void)now_ms;
    struct zarc_someip_service *entry = find_service(node, service, instance);
    if (!entry || !entry->offered) return ZARC_UNKNOWN;
    if (entry->major != major) return ZARC_INCOMPATIBLE;
    entry->offered = false;
    entry->expiry_ms = 0;
    ++node->stops;
    return ZARC_OK;
}

enum zarc_result zarc_someip_subscribe(struct zarc_someip *node,
    uint16_t consumer, uint16_t service, uint16_t instance, uint8_t major,
    uint32_t ttl_ms, uint32_t now_ms)
{
    if (!node || !node->configured) return ZARC_INVALID;
    if (!consumer || !service || !instance || !major) return ZARC_INVALID;
    if (!ttl_valid(node, ttl_ms)) return ZARC_INVALID;
    if (!expiry_representable(now_ms, ttl_ms)) return ZARC_INVALID;
    const struct zarc_someip_service *entry = find_service(node, service,
        instance);
    if (!entry || !service_available(entry, now_ms)) return ZARC_UNAVAILABLE;
    if (entry->major != major) {
        ++node->version_mismatches;
        return ZARC_INCOMPATIBLE;
    }
    struct zarc_someip_subscription *subscription = find_subscription(node,
        consumer, service, instance);
    if (subscription) {
        if (subscription->active && !elapsed(now_ms, subscription->expiry_ms) &&
            subscription->major != major) return ZARC_CONFLICT;
        if (subscription->active && elapsed(now_ms, subscription->expiry_ms))
            ++node->expired_subscriptions;
        subscription->major = major;
        subscription->expiry_ms = now_ms + ttl_ms;
        subscription->active = true;
        ++node->subscriptions_made;
        return ZARC_OK;
    }
    for (size_t index = 0; index < ZARC_SOMEIP_SUBSCRIPTIONS; ++index) {
        struct zarc_someip_subscription *free_entry = &node->subscriptions[index];
        if (free_entry->active && !elapsed(now_ms, free_entry->expiry_ms)) continue;
        if (free_entry->active) ++node->expired_subscriptions;
        *free_entry = (struct zarc_someip_subscription){0};
        free_entry->consumer = consumer;
        free_entry->service = service;
        free_entry->instance = instance;
        free_entry->major = major;
        free_entry->expiry_ms = now_ms + ttl_ms;
        free_entry->active = true;
        ++node->subscriptions_made;
        return ZARC_OK;
    }
    return ZARC_FULL;
}

enum zarc_result zarc_someip_status(const struct zarc_someip *node,
    uint16_t service, uint16_t instance, uint8_t major, uint32_t now_ms,
    bool *available)
{
    if (!node || !node->configured || !available) return ZARC_INVALID;
    if (!service || !instance || !major) return ZARC_INVALID;
    *available = false;
    for (size_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index) {
        const struct zarc_someip_service *entry = &node->services[index];
        if (entry->service != service || entry->instance != instance) continue;
        if (!service_available(entry, now_ms)) return ZARC_OK;
        if (entry->major != major) return ZARC_INCOMPATIBLE;
        *available = true;
        return ZARC_OK;
    }
    return ZARC_UNKNOWN;
}

enum zarc_result zarc_someip_subscription_status(const struct zarc_someip *node,
    uint16_t consumer, uint16_t service, uint16_t instance, uint32_t now_ms,
    bool *available)
{
    if (!node || !node->configured || !available) return ZARC_INVALID;
    if (!consumer || !service || !instance) return ZARC_INVALID;
    *available = false;
    const struct zarc_someip_subscription *subscription = NULL;
    for (size_t index = 0; index < ZARC_SOMEIP_SUBSCRIPTIONS; ++index) {
        const struct zarc_someip_subscription *entry = &node->subscriptions[index];
        if (entry->consumer == consumer && entry->service == service &&
            entry->instance == instance) {
            subscription = entry;
            break;
        }
    }
    if (!subscription || !subscription->active) return ZARC_UNKNOWN;
    if (elapsed(now_ms, subscription->expiry_ms)) return ZARC_OK;
    for (size_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index) {
        const struct zarc_someip_service *entry = &node->services[index];
        if (entry->service != service || entry->instance != instance) continue;
        if (!service_available(entry, now_ms)) return ZARC_OK;
        if (entry->major != subscription->major) return ZARC_INCOMPATIBLE;
        *available = true;
        return ZARC_OK;
    }
    return ZARC_OK;
}

enum zarc_result zarc_someip_poll(struct zarc_someip *node, uint32_t now_ms)
{
    if (!node || !node->configured) return ZARC_INVALID;
    for (size_t index = 0; index < ZARC_SOMEIP_SERVICES; ++index) {
        struct zarc_someip_service *entry = &node->services[index];
        if (entry->offered && elapsed(now_ms, entry->expiry_ms)) {
            entry->offered = false;
            entry->expiry_ms = 0;
            ++node->expired_services;
        }
    }
    for (size_t index = 0; index < ZARC_SOMEIP_SUBSCRIPTIONS; ++index) {
        struct zarc_someip_subscription *entry = &node->subscriptions[index];
        if (entry->active && elapsed(now_ms, entry->expiry_ms)) {
            entry->active = false;
            ++node->expired_subscriptions;
        }
    }
    return ZARC_OK;
}
