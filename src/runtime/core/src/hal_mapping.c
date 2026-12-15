/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/hal_mapping.h"

#include <string.h>

static const uint32_t state_bit[ZARC_HAL_POWER_STATES] = {
    1u << ZARC_HAL_POWER_ON,
    1u << ZARC_HAL_POWER_SLEEP,
    1u << ZARC_HAL_POWER_OFF
};

static struct zarc_hal_property *find_property(struct zarc_hal_binding *binding,
    uint32_t id)
{
    size_t i;
    for (i = 0; i < binding->property_count && i < ZARC_HAL_PROPERTIES; i++)
        if (binding->properties[i].id == id) return &binding->properties[i];
    return NULL;
}

enum zarc_result zarc_hal_pin(struct zarc_hal_binding *binding,
    const struct zarc_hal_pin *pin)
{
    if (binding == NULL || pin == NULL) return ZARC_INVALID;
    /* Every identifier here is a pinned fixture; a zero is a missing pin. */
    if (pin->release == 0u || pin->backend == 0u || pin->interface == 0u ||
        pin->service == 0u || pin->instance == 0u || pin->method == 0u ||
        pin->event == 0u || pin->major == 0u)
        return ZARC_INVALID;
    /* The permitted mask names requestable states only; cancel and postpone are
     * operations, not states. */
    if (pin->power_mask == 0u ||
        (pin->power_mask & ~(state_bit[0] | state_bit[1] | state_bit[2])) != 0u)
        return ZARC_INVALID;
    if (binding->pinned) {
        binding->conflicts++;
        return ZARC_CONFLICT;
    }
    binding->pin = *pin;
    binding->pinned = true;
    return ZARC_OK;
}

enum zarc_result zarc_hal_property(struct zarc_hal_binding *binding, uint32_t id,
    uint32_t access, enum zarc_hal_direction direction)
{
    struct zarc_hal_property *slot;
    if (binding == NULL) return ZARC_INVALID;
    if (!binding->pinned) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (id == 0u || access == 0u) return ZARC_INVALID;
    if ((access & ~(ZARC_HAL_READ | ZARC_HAL_WRITE)) != 0u) return ZARC_INVALID;
    if (direction == ZARC_HAL_NONE ||
        (unsigned)direction > (unsigned)ZARC_HAL_REPORT)
        return ZARC_INVALID;
    /* The declared direction has to be possible for the access mode. */
    if (access == ZARC_HAL_WRITE && direction != ZARC_HAL_REQUEST) return ZARC_INVALID;
    if (access == ZARC_HAL_READ && direction != ZARC_HAL_REPORT) return ZARC_INVALID;
    if (find_property(binding, id) != NULL) {
        binding->conflicts++;
        return ZARC_CONFLICT;
    }
    if (binding->property_count >= ZARC_HAL_PROPERTIES) return ZARC_FULL;
    slot = &binding->properties[binding->property_count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->access = access;
    slot->direction = direction;
    slot->state = ZARC_HAL_AVAILABLE;
    binding->property_count++;
    return ZARC_OK;
}

enum zarc_result zarc_hal_withdraw(struct zarc_hal_binding *binding, uint32_t id)
{
    struct zarc_hal_property *property;
    if (binding == NULL) return ZARC_INVALID;
    if (id == 0u) return ZARC_INVALID;
    property = find_property(binding, id);
    if (property == NULL) {
        binding->refusals++;
        return ZARC_UNKNOWN;
    }
    property->state = ZARC_HAL_UNAVAILABLE;
    return ZARC_OK;
}

enum zarc_result zarc_hal_resolve(struct zarc_hal_binding *binding, uint32_t id,
    uint32_t access, enum zarc_hal_state *state)
{
    const struct zarc_hal_property *property;
    if (binding == NULL || state == NULL) return ZARC_INVALID;
    if (access != ZARC_HAL_READ && access != ZARC_HAL_WRITE) return ZARC_INVALID;
    if (!binding->pinned) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    property = find_property(binding, id);
    /* An undeclared property is rejected explicitly, never mapped to a value. */
    if (property == NULL) {
        *state = ZARC_HAL_UNSUPPORTED;
        binding->refusals++;
        return ZARC_UNKNOWN;
    }
    if (property->state == ZARC_HAL_UNAVAILABLE) {
        *state = ZARC_HAL_UNAVAILABLE;
        return ZARC_UNAVAILABLE;
    }
    if ((property->access & access) == 0u) {
        *state = ZARC_HAL_AVAILABLE;
        binding->denials++;
        return ZARC_DENIED;
    }
    *state = ZARC_HAL_AVAILABLE;
    return ZARC_OK;
}

enum zarc_result zarc_hal_power(struct zarc_hal_binding *binding,
    enum zarc_hal_power power, enum zarc_hal_direction direction)
{
    uint32_t bit;
    if (binding == NULL) return ZARC_INVALID;
    if ((unsigned)power > (unsigned)ZARC_HAL_POWER_POSTPONE) return ZARC_INVALID;
    if (direction == ZARC_HAL_NONE ||
        (unsigned)direction > (unsigned)ZARC_HAL_REPORT)
        return ZARC_INVALID;
    if (!binding->pinned) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A report states what happened; it cannot cancel or postpone. */
    if (direction == ZARC_HAL_REPORT &&
        ((unsigned)power >= (unsigned)ZARC_HAL_POWER_CANCEL)) {
        binding->denials++;
        return ZARC_DENIED;
    }
    if (direction == ZARC_HAL_REPORT) {
        /* A report answers an outstanding request for that exact state. */
        if (!binding->pending_request || binding->pending != power) {
            binding->denials++;
            return ZARC_DENIED;
        }
        binding->pending_request = false;
        binding->reports++;
        return ZARC_OK;
    }
    if ((unsigned)power < (unsigned)ZARC_HAL_POWER_CANCEL) {
        bit = state_bit[power];
        if ((binding->pin.power_mask & bit) == 0u) {
            binding->denials++;
            return ZARC_DENIED;
        }
        binding->pending = power;
        binding->pending_request = true;
        binding->requests++;
        return ZARC_OK;
    }
    /* Cancel and postpone only have meaning against an outstanding request. */
    if (!binding->pending_request) {
        binding->denials++;
        return ZARC_DENIED;
    }
    if (power == ZARC_HAL_POWER_CANCEL) {
        binding->pending_request = false;
        binding->cancels++;
        return ZARC_OK;
    }
    binding->postpones++;
    return ZARC_OK;
}

enum zarc_result zarc_hal_ready(struct zarc_hal_binding *binding, bool service,
    bool physical)
{
    if (binding == NULL) return ZARC_INVALID;
    if (!binding->pinned) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    binding->service_up = service;
    binding->physical_up = physical;
    return ZARC_OK;
}

enum zarc_result zarc_hal_ready_state(const struct zarc_hal_binding *binding)
{
    if (binding == NULL) return ZARC_INVALID;
    if (!binding->service_up) return ZARC_UNAVAILABLE;
    /* Reachable is not ready: without a ready physical backend the consumer is
     * told unavailable rather than given a service-only success. */
    if (!binding->physical_up) return ZARC_UNAVAILABLE;
    return ZARC_OK;
}
