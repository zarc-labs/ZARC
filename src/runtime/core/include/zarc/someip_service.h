/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_SOMEIP_SERVICE_H
#define ZARC_SOMEIP_SERVICE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate SOME/IP service-discovery state for the admitted profile
 * (ZARC-CON-021). The module tracks versioned service instances, their
 * availability window and consumer subscriptions with independent lifetimes.
 * It does not encode the wire format and owns no socket or timer: the caller
 * feeds offers, stop-offers and subscriptions with its monotonic clock.
 *
 * Availability is never inferred: a stopped, expired or version-mismatched
 * instance reports unavailable, and an expired subscription is invalid even
 * while the service is still offered. A re-offer after a stop restores an
 * unexpired subscription, which is the selected restart behaviour. */
#define ZARC_SOMEIP_SERVICES 8u
#define ZARC_SOMEIP_SUBSCRIPTIONS 8u

struct zarc_someip_config {
    uint32_t max_ttl_ms;
};

struct zarc_someip_service {
    uint16_t service;
    uint16_t instance;
    uint8_t major;
    uint32_t minor;
    uint32_t expiry_ms;
    uint32_t offers;
    bool offered;
};

struct zarc_someip_subscription {
    uint16_t service;
    uint16_t instance;
    uint16_t consumer;
    uint8_t major;
    uint32_t expiry_ms;
    bool active;
};

struct zarc_someip {
    struct zarc_someip_config config;
    struct zarc_someip_service services[ZARC_SOMEIP_SERVICES];
    struct zarc_someip_subscription subscriptions[ZARC_SOMEIP_SUBSCRIPTIONS];
    uint32_t offers, stops, expired_services;
    uint32_t subscriptions_made, expired_subscriptions, version_mismatches;
    bool configured;
};

enum zarc_result zarc_someip_init(struct zarc_someip *node,
    const struct zarc_someip_config *config);
enum zarc_result zarc_someip_offer(struct zarc_someip *node, uint16_t service,
    uint16_t instance, uint8_t major, uint32_t minor, uint32_t ttl_ms,
    uint32_t now_ms);
enum zarc_result zarc_someip_stop_offer(struct zarc_someip *node,
    uint16_t service, uint16_t instance, uint8_t major, uint32_t now_ms);
enum zarc_result zarc_someip_subscribe(struct zarc_someip *node,
    uint16_t consumer, uint16_t service, uint16_t instance, uint8_t major,
    uint32_t ttl_ms, uint32_t now_ms);
/* Looks up a versioned instance. available is false on expiry, stop-offer or
 * a major version mismatch; ZARC_INCOMPATIBLE reports the mismatch. */
enum zarc_result zarc_someip_status(const struct zarc_someip *node,
    uint16_t service, uint16_t instance, uint8_t major, uint32_t now_ms,
    bool *available);
/* Reports whether a consumer subscription is currently usable. */
enum zarc_result zarc_someip_subscription_status(const struct zarc_someip *node,
    uint16_t consumer, uint16_t service, uint16_t instance, uint32_t now_ms,
    bool *available);
/* Expires offers and subscriptions; the caller runs this independently of
 * incoming traffic. */
enum zarc_result zarc_someip_poll(struct zarc_someip *node, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif
