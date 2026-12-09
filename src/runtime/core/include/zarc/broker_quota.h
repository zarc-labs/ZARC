/* SPDX-License-Identifier: MIT */
#ifndef ZARC_BROKER_QUOTA_H
#define ZARC_BROKER_QUOTA_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Broker quota accounting and reviewed identity delegation (ZARC-HOST-003,
 * ZARC-HOST-010).
 *
 * Each brokered service declares its capacity and the share of that capacity
 * reserved for core admission. Delegation is a separate, reviewed act that maps
 * one authenticated principal to one service and one unit grant; a principal's
 * scope is exactly the services it was delegated, and it never widens by asking.
 *
 * Client admission is bounded by the principal's own grant *and* by the capacity
 * left after the reserved share is set aside, so an agreed benign client load
 * can never consume core admission. Core admission draws only from the reserved
 * share. Nothing is derived from a request payload. No I/O. */

#define ZARC_BROKER_SERVICES 4u
#define ZARC_BROKER_CLIENTS 4u

struct zarc_broker_capacity {
    uint32_t service;
    uint16_t capacity;
    uint16_t reserved;
    uint16_t committed;
    uint16_t core;
};

struct zarc_broker_grant {
    uint32_t principal;
    uint32_t service;
    uint16_t grant;
    uint16_t used;
};

struct zarc_broker_accounting {
    struct zarc_broker_capacity services[ZARC_BROKER_SERVICES];
    struct zarc_broker_grant grants[ZARC_BROKER_CLIENTS];
    uint8_t service_count;
    uint8_t grant_count;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t denials;
    bool sealed;
};

/* Declares a service capacity and the share reserved for core admission. A
 * service whose whole capacity is reserved admits no client at all. */
enum zarc_result zarc_broker_reserve(struct zarc_broker_accounting *accounting,
    uint32_t service, uint16_t capacity, uint16_t reserved);
/* Delegates one reviewed (principal, service, units) grant. */
enum zarc_result zarc_broker_delegate(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t grant);
/* Fixes the accounting so reviewed capacities and grants cannot change after
 * review. Aggregate demand is enforced at admission, not pre-summed here. */
enum zarc_result zarc_broker_seal(struct zarc_broker_accounting *accounting);
/* Admits `units` for a delegated principal. The principal's grant and the
 * service's shared client capacity both have to cover it, so one principal's
 * load cannot consume another's admission or the reserved share. */
enum zarc_result zarc_broker_admit(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t units);
/* Returns units to both the grant and the service. Named `reclaim` so it does
 * not collide with the link-lease `zarc_broker_release` in broker_lease.h. */
enum zarc_result zarc_broker_reclaim(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t units);
/* Core admission draws from the reserved share only. */
enum zarc_result zarc_broker_core_admit(struct zarc_broker_accounting *accounting,
    uint32_t service, uint16_t units);
/* The services a principal is delegated, as a bit per service index. */
uint32_t zarc_broker_scope(const struct zarc_broker_accounting *accounting,
    uint32_t principal);
#ifdef __cplusplus
}
#endif
#endif
