/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/device_binding.h"

#include <string.h>

static struct zarc_device_binding *find(struct zarc_device_set *set, uint16_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_DEVICES; i++)
        if (set->devices[i].id == id) return &set->devices[i];
    return NULL;
}

static const struct zarc_device_binding *find_const(const struct zarc_device_set *set,
    uint16_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_DEVICES; i++)
        if (set->devices[i].id == id) return &set->devices[i];
    return NULL;
}

static bool any_bound(const struct zarc_device_set *set)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_DEVICES; i++)
        if (set->devices[i].bound) return true;
    return false;
}

enum zarc_result zarc_device_capabilities(struct zarc_device_set *set, uint32_t mask)
{
    const uint32_t known = (1u << ZARC_DEVICE_INTERFACES) - 1u;
    if (set == NULL) return ZARC_INVALID;
    /* An interface outside the enumerated set has no conformance contract, and
     * an empty mask advertises nothing at all. */
    if (mask == 0u || (mask & ~known) != 0u) return ZARC_INVALID;
    if (set->declared) return ZARC_CONFLICT;
    set->capabilities = mask;
    set->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_device_declare(struct zarc_device_set *set, uint16_t id,
    enum zarc_device_interface interface, enum zarc_device_role role)
{
    struct zarc_device_binding *slot;
    if (set == NULL) return ZARC_INVALID;
    if (!set->declared) return ZARC_UNAVAILABLE;
    if (id == 0u) return ZARC_INVALID;
    if ((unsigned)interface >= ZARC_DEVICE_INTERFACES) return ZARC_INVALID;
    if ((unsigned)role > (unsigned)ZARC_DEVICE_CONTROLLER) return ZARC_INVALID;
    /* Only an advertised, physically conformant interface is usable. */
    if ((set->capabilities & ZARC_DEVICE_INTERFACE_BIT(interface)) == 0u) {
        set->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (find(set, id) != NULL) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    if (set->count >= ZARC_DEVICES) return ZARC_FULL;
    slot = &set->devices[set->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->interface = interface;
    slot->role = role;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_device_bind(struct zarc_device_set *set, uint16_t id,
    uint32_t principal)
{
    struct zarc_device_binding *device;
    if (set == NULL) return ZARC_INVALID;
    if (principal == 0u) return ZARC_INVALID;
    device = find(set, id);
    if (device == NULL) { set->refusals++; return ZARC_UNAVAILABLE; }
    /* A device has one owner: a second principal is not a shared handle. */
    if (device->bound) { set->conflicts++; return ZARC_CONFLICT; }
    device->owner = principal;
    device->bound = true;
    return ZARC_OK;
}

enum zarc_result zarc_device_release(struct zarc_device_set *set, uint16_t id,
    uint32_t principal)
{
    struct zarc_device_binding *device;
    if (set == NULL) return ZARC_INVALID;
    if (principal == 0u) return ZARC_INVALID;
    device = find(set, id);
    if (device == NULL) { set->refusals++; return ZARC_UNAVAILABLE; }
    if (!device->bound) { set->conflicts++; return ZARC_CONFLICT; }
    /* Only the owner may give the device up. */
    if (device->owner != principal) { set->refusals++; return ZARC_DENIED; }
    device->owner = 0u;
    device->bound = false;
    device->status_valid = false;
    memset(&device->status, 0, sizeof(device->status));
    return ZARC_OK;
}

enum zarc_result zarc_device_report(struct zarc_device_set *set, uint16_t id,
    const struct zarc_device_status *status)
{
    struct zarc_device_binding *device;
    if (set == NULL || status == NULL) return ZARC_INVALID;
    device = find(set, id);
    if (device == NULL) { set->refusals++; return ZARC_UNAVAILABLE; }
    /* An unowned device has nobody accountable for the measurement. */
    if (!device->bound) { set->refusals++; return ZARC_UNAVAILABLE; }
    /* Reporting must never imply that software took over the hardware
     * protection. */
    if (!status->protection_owned_by_hardware) {
        set->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    device->status = *status;
    device->status_valid = true;
    return ZARC_OK;
}

enum zarc_result zarc_device_observe(const struct zarc_device_set *set, uint16_t id,
    struct zarc_device_status *out)
{
    const struct zarc_device_binding *device;
    if (set == NULL || out == NULL) return ZARC_INVALID;
    device = find_const(set, id);
    if (device == NULL) return ZARC_UNAVAILABLE;
    /* No measurement is not a zero measurement. */
    if (!device->bound || !device->status_valid) return ZARC_UNAVAILABLE;
    *out = device->status;
    return ZARC_OK;
}

enum zarc_result zarc_device_wake_sources(struct zarc_device_set *set, uint32_t mask)
{
    const uint32_t known = (1u << (unsigned)(ZARC_WAKE_SOURCE_DIAGNOSTIC + 1)) - 1u;
    if (set == NULL) return ZARC_INVALID;
    if (mask == 0u || (mask & ~known) != 0u) return ZARC_INVALID;
    if (set->wake_sources != 0u) { set->conflicts++; return ZARC_CONFLICT; }
    set->wake_sources = mask;
    return ZARC_OK;
}

enum zarc_result zarc_device_sleep(struct zarc_device_set *set,
    enum zarc_sleep_mode mode, uint32_t sources)
{
    if (set == NULL) return ZARC_INVALID;
    if ((unsigned)mode == (unsigned)ZARC_SLEEP_RUN) return ZARC_INVALID;
    if ((unsigned)mode > (unsigned)ZARC_SLEEP_OFF) return ZARC_INVALID;
    if (set->asleep) { set->conflicts++; return ZARC_CONFLICT; }
    /* A sleep with no wake source could never be left. */
    if (sources == 0u) return ZARC_INVALID;
    if ((sources & ~set->wake_sources) != 0u) {
        set->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    /* Dropping to a sleep mode with a device still owned would take it away
     * from its owner, so the transition is denied. */
    if (any_bound(set)) { set->refusals++; return ZARC_DENIED; }
    set->mode = mode;
    set->wake_armed = sources;
    set->asleep = true;
    set->sleeps++;
    return ZARC_OK;
}

enum zarc_result zarc_device_wake(struct zarc_device_set *set,
    enum zarc_wake_source source)
{
    if (set == NULL) return ZARC_INVALID;
    if ((unsigned)source == (unsigned)ZARC_WAKE_SOURCE_NONE) return ZARC_INVALID;
    if ((unsigned)source > (unsigned)ZARC_WAKE_SOURCE_DIAGNOSTIC) return ZARC_INVALID;
    if (!set->asleep) { set->conflicts++; return ZARC_CONFLICT; }
    /* An unattributed reason is worse than none, so a source that was not
     * armed for this sleep is refused and the sleep continues. */
    if ((set->wake_armed & ZARC_WAKE_SOURCE_BIT(source)) == 0u) {
        set->refusals++;
        return ZARC_DENIED;
    }
    set->wake_reasons |= ZARC_WAKE_SOURCE_BIT(source);
    set->mode = ZARC_SLEEP_RUN;
    set->asleep = false;
    set->wakes++;
    return ZARC_OK;
}
