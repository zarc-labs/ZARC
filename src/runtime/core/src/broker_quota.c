/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/broker_quota.h"

#include <string.h>

static struct zarc_broker_capacity *find_service(
    struct zarc_broker_accounting *accounting, uint32_t service)
{
    size_t i;
    for (i = 0; i < accounting->service_count && i < ZARC_BROKER_SERVICES; i++)
        if (accounting->services[i].service == service)
            return &accounting->services[i];
    return NULL;
}

static const struct zarc_broker_capacity *find_service_const(
    const struct zarc_broker_accounting *accounting, uint32_t service)
{
    size_t i;
    for (i = 0; i < accounting->service_count && i < ZARC_BROKER_SERVICES; i++)
        if (accounting->services[i].service == service)
            return &accounting->services[i];
    return NULL;
}

static struct zarc_broker_grant *find_grant(
    struct zarc_broker_accounting *accounting, uint32_t principal,
    uint32_t service)
{
    size_t i;
    for (i = 0; i < accounting->grant_count && i < ZARC_BROKER_CLIENTS; i++)
        if (accounting->grants[i].principal == principal &&
            accounting->grants[i].service == service)
            return &accounting->grants[i];
    return NULL;
}

enum zarc_result zarc_broker_reserve(struct zarc_broker_accounting *accounting,
    uint32_t service, uint16_t capacity, uint16_t reserved)
{
    struct zarc_broker_capacity *slot;
    if (accounting == NULL) return ZARC_INVALID;
    if (service == 0u || capacity == 0u) return ZARC_INVALID;
    /* A service whose whole capacity is reserved admits no client, which is
     * not a quota but a mistake. */
    if (reserved >= capacity) return ZARC_INVALID;
    if (accounting->sealed) {
        accounting->conflicts++;
        return ZARC_CONFLICT;
    }
    if (find_service(accounting, service) != NULL) {
        accounting->conflicts++;
        return ZARC_CONFLICT;
    }
    if (accounting->service_count >= ZARC_BROKER_SERVICES) return ZARC_FULL;
    slot = &accounting->services[accounting->service_count];
    memset(slot, 0, sizeof(*slot));
    slot->service = service;
    slot->capacity = capacity;
    slot->reserved = reserved;
    accounting->service_count++;
    return ZARC_OK;
}

enum zarc_result zarc_broker_delegate(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t grant)
{
    struct zarc_broker_grant *slot;
    if (accounting == NULL) return ZARC_INVALID;
    if (principal == 0u || service == 0u || grant == 0u) return ZARC_INVALID;
    if (accounting->sealed) {
        accounting->conflicts++;
        return ZARC_CONFLICT;
    }
    /* Delegation names a broker service; an unknown one cannot be scoped. */
    if (find_service(accounting, service) == NULL) {
        accounting->refusals++;
        return ZARC_UNKNOWN;
    }
    if (find_grant(accounting, principal, service) != NULL) {
        accounting->conflicts++;
        return ZARC_CONFLICT;
    }
    if (accounting->grant_count >= ZARC_BROKER_CLIENTS) return ZARC_FULL;
    slot = &accounting->grants[accounting->grant_count];
    memset(slot, 0, sizeof(*slot));
    slot->principal = principal;
    slot->service = service;
    slot->grant = grant;
    accounting->grant_count++;
    return ZARC_OK;
}

enum zarc_result zarc_broker_seal(struct zarc_broker_accounting *accounting)
{
    if (accounting == NULL) return ZARC_INVALID;
    if (accounting->service_count == 0u || accounting->grant_count == 0u)
        return ZARC_INVALID;
    if (accounting->sealed) {
        accounting->conflicts++;
        return ZARC_CONFLICT;
    }
    /* Sealing freezes the reviewed capacities and grants. The aggregate demand
     * is deliberately not pre-summed here: each grant is reviewed on its own,
     * and the shared client share is enforced at admission, where the reserved
     * capacity is actually at risk. */
    accounting->sealed = true;
    return ZARC_OK;
}

enum zarc_result zarc_broker_admit(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t units)
{
    struct zarc_broker_grant *grant;
    struct zarc_broker_capacity *capacity;
    uint32_t client_capacity;
    if (accounting == NULL) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    if (!accounting->sealed) return ZARC_UNAVAILABLE;
    grant = find_grant(accounting, principal, service);
    capacity = find_service(accounting, service);
    /* An undelegated principal has no authority here, whatever it asks for. */
    if (grant == NULL || capacity == NULL) {
        accounting->denials++;
        return ZARC_DENIED;
    }
    if ((uint32_t)grant->used + (uint32_t)units > (uint32_t)grant->grant) {
        accounting->denials++;
        return ZARC_DENIED;
    }
    client_capacity = (uint32_t)capacity->capacity - (uint32_t)capacity->reserved;
    /* Reserved capacity is never reached by client load. */
    if ((uint32_t)capacity->committed + (uint32_t)units > client_capacity) {
        accounting->refusals++;
        return ZARC_FULL;
    }
    grant->used = (uint16_t)(grant->used + units);
    capacity->committed = (uint16_t)(capacity->committed + units);
    return ZARC_OK;
}

enum zarc_result zarc_broker_reclaim(struct zarc_broker_accounting *accounting,
    uint32_t principal, uint32_t service, uint16_t units)
{
    struct zarc_broker_grant *grant;
    struct zarc_broker_capacity *capacity;
    if (accounting == NULL) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    if (!accounting->sealed) return ZARC_UNAVAILABLE;
    grant = find_grant(accounting, principal, service);
    capacity = find_service(accounting, service);
    if (grant == NULL || capacity == NULL) {
        accounting->refusals++;
        return ZARC_UNKNOWN;
    }
    /* Releasing more than was admitted would invent capacity. */
    if ((uint32_t)grant->used < (uint32_t)units ||
        (uint32_t)capacity->committed < (uint32_t)units) {
        accounting->refusals++;
        return ZARC_INVALID;
    }
    grant->used = (uint16_t)(grant->used - units);
    capacity->committed = (uint16_t)(capacity->committed - units);
    return ZARC_OK;
}

enum zarc_result zarc_broker_core_admit(struct zarc_broker_accounting *accounting,
    uint32_t service, uint16_t units)
{
    struct zarc_broker_capacity *capacity;
    if (accounting == NULL) return ZARC_INVALID;
    if (units == 0u) return ZARC_INVALID;
    if (!accounting->sealed) return ZARC_UNAVAILABLE;
    capacity = find_service(accounting, service);
    if (capacity == NULL) {
        accounting->refusals++;
        return ZARC_UNKNOWN;
    }
    /* Core admission is bounded by the reserved share, which client load cannot
     * consume. */
    if ((uint32_t)capacity->core + (uint32_t)units > (uint32_t)capacity->reserved) {
        accounting->refusals++;
        return ZARC_FULL;
    }
    capacity->core = (uint16_t)(capacity->core + units);
    return ZARC_OK;
}

uint32_t zarc_broker_scope(const struct zarc_broker_accounting *accounting,
    uint32_t principal)
{
    uint32_t mask = 0u;
    size_t i;
    if (accounting == NULL || principal == 0u) return 0u;
    for (i = 0; i < accounting->grant_count && i < ZARC_BROKER_CLIENTS; i++) {
        const struct zarc_broker_capacity *service;
        size_t index;
        if (accounting->grants[i].principal != principal) continue;
        service = find_service_const(accounting, accounting->grants[i].service);
        if (service == NULL) continue;
        index = (size_t)(service - accounting->services);
        if (index < 32u) mask |= 1u << index;
    }
    return mask;
}
