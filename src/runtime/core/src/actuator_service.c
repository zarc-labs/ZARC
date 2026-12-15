/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/actuator_service.h"

#include <string.h>

static struct zarc_actuator *find(struct zarc_actuators *actuators, uint16_t id)
{
    size_t i;
    for (i = 0; i < actuators->count && i < ZARC_ACTUATORS; i++)
        if (actuators->items[i].id == id) return &actuators->items[i];
    return NULL;
}

static int32_t distance(int32_t a, int32_t b)
{
    int64_t delta = (int64_t)a - (int64_t)b;
    if (delta < 0) delta = -delta;
    return (int32_t)delta;
}

enum zarc_result zarc_actuator_register(struct zarc_actuators *actuators,
    uint16_t id, int32_t min, int32_t max, int32_t tolerance,
    enum zarc_actuator_fallback fallback)
{
    struct zarc_actuator *slot;
    if (actuators == NULL) return ZARC_INVALID;
    if (id == 0u) return ZARC_INVALID;
    if (min >= max) return ZARC_INVALID;
    if (tolerance <= 0) return ZARC_INVALID;
    if ((unsigned)fallback > (unsigned)ZARC_FALLBACK_DISABLED) return ZARC_INVALID;
    /* A zero fallback that is outside the bounds would command the service
     * out of its own admitted range. */
    if (fallback == ZARC_FALLBACK_ZERO && (min > 0 || max < 0)) return ZARC_INVALID;
    if (find(actuators, id) != NULL) return ZARC_CONFLICT;
    if (actuators->count >= ZARC_ACTUATORS) return ZARC_FULL;
    slot = &actuators->items[actuators->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->min = min;
    slot->max = max;
    slot->tolerance = tolerance;
    slot->fallback = fallback;
    slot->registered = true;
    actuators->count++;
    return ZARC_OK;
}

enum zarc_result zarc_actuator_command(struct zarc_actuators *actuators,
    uint16_t id, int32_t value)
{
    struct zarc_actuator *actuator;
    if (actuators == NULL) return ZARC_INVALID;
    actuator = find(actuators, id);
    if (actuator == NULL) { actuators->refusals++; return ZARC_UNAVAILABLE; }
    if (value < actuator->min || value > actuator->max) {
        actuators->refusals++;
        return ZARC_INVALID;
    }
    actuator->command = value;
    actuator->applied = value;
    actuator->command_valid = true;
    actuator->active = true;
    return ZARC_OK;
}

enum zarc_result zarc_actuator_feedback(struct zarc_actuators *actuators,
    uint16_t id, int32_t value, bool independent)
{
    struct zarc_actuator *actuator;
    if (actuators == NULL) return ZARC_INVALID;
    actuator = find(actuators, id);
    if (actuator == NULL) { actuators->refusals++; return ZARC_UNAVAILABLE; }
    /* Feedback taken from the command path would confirm itself. */
    if (!independent) { actuators->refusals++; return ZARC_DENIED; }
    if (value < actuator->min || value > actuator->max) {
        actuators->refusals++;
        return ZARC_INVALID;
    }
    actuator->feedback = value;
    actuator->feedback_valid = true;
    return ZARC_OK;
}

enum zarc_result zarc_actuator_confirm(struct zarc_actuators *actuators,
    uint16_t id, bool *confirmed)
{
    struct zarc_actuator *actuator;
    if (actuators == NULL || confirmed == NULL) return ZARC_INVALID;
    actuator = find(actuators, id);
    if (actuator == NULL) return ZARC_UNAVAILABLE;
    *confirmed = false;
    if (!actuator->command_valid || !actuator->feedback_valid) {
        return ZARC_UNAVAILABLE;
    }
    if (distance(actuator->applied, actuator->feedback) > actuator->tolerance) {
        actuator->mismatches++;
        return ZARC_CONFLICT;
    }
    *confirmed = true;
    actuator->confirmations++;
    return ZARC_OK;
}

enum zarc_result zarc_actuator_withdraw(struct zarc_actuators *actuators,
    uint16_t id, int32_t *value, bool *active)
{
    struct zarc_actuator *actuator;
    if (actuators == NULL || value == NULL || active == NULL) return ZARC_INVALID;
    actuator = find(actuators, id);
    if (actuator == NULL) { actuators->refusals++; return ZARC_UNAVAILABLE; }
    if (!actuator->command_valid) return ZARC_CONFLICT;
    actuator->command_valid = false;
    switch (actuator->fallback) {
    case ZARC_FALLBACK_ZERO:
        actuator->applied = 0;
        actuator->active = true;
        break;
    case ZARC_FALLBACK_DISABLED:
        actuator->applied = 0;
        actuator->active = false;
        break;
    case ZARC_FALLBACK_HOLD:
    default:
        /* The last applied value is retained and remains reportable. */
        break;
    }
    *value = actuator->applied;
    *active = actuator->active;
    return ZARC_OK;
}
