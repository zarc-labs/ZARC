/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_HAL_MAPPING_H
#define ZARC_HAL_MAPPING_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Pinned VHAL and SOME/IP host binding (ZARC-HOST-004, ZARC-HOST-005,
 * ZARC-HOST-006, ZARC-HOST-009).
 *
 * The host binding is pinned: the AAOS release or source revision, the VHAL
 * backend and interface revision, and the approved SOME/IP service, instance,
 * method, event and version identifiers are recorded once. A property is then
 * declared with its access mode and its direction, and the declaration has to
 * agree with the mode: a write-only property is requested, a read-only property
 * is reported, and a read/write property may be either because its direction is
 * state dependent. An undeclared property is rejected explicitly, and a
 * declared property that is withdrawn reports the declared unavailable state
 * instead of inventing a value.
 *
 * Power semantics follow the same direction rule: reports cannot cancel or
 * postpone, a report only answers a request that is actually outstanding, and a
 * requested state must be one the pinned binding permits. Service readiness and
 * physical readiness are separate bits, and a service whose physical backend is
 * not ready reports unavailable rather than ready. No I/O. */

#define ZARC_HAL_PROPERTIES 4u
#define ZARC_HAL_POWER_STATES 3u

enum zarc_hal_access {
    ZARC_HAL_READ = 1u << 0,
    ZARC_HAL_WRITE = 1u << 1
};

enum zarc_hal_direction {
    ZARC_HAL_NONE = 0,
    ZARC_HAL_REQUEST,
    ZARC_HAL_REPORT
};

enum zarc_hal_state {
    ZARC_HAL_AVAILABLE = 0,
    ZARC_HAL_UNAVAILABLE,
    ZARC_HAL_UNSUPPORTED
};

enum zarc_hal_power {
    ZARC_HAL_POWER_ON = 0,
    ZARC_HAL_POWER_SLEEP,
    ZARC_HAL_POWER_OFF,
    ZARC_HAL_POWER_CANCEL,
    ZARC_HAL_POWER_POSTPONE
};

struct zarc_hal_property {
    uint32_t id;
    uint32_t access;
    enum zarc_hal_direction direction;
    enum zarc_hal_state state;
};

struct zarc_hal_pin {
    uint32_t release;
    uint16_t backend;
    uint16_t interface;
    uint32_t service;
    uint16_t instance;
    uint16_t method;
    uint16_t event;
    uint8_t major;
    uint8_t minor;
    uint32_t power_mask;
};

struct zarc_hal_binding {
    struct zarc_hal_pin pin;
    struct zarc_hal_property properties[ZARC_HAL_PROPERTIES];
    uint8_t property_count;
    uint32_t requests;
    uint32_t reports;
    uint32_t cancels;
    uint32_t postpones;
    uint32_t denials;
    uint32_t refusals;
    uint32_t conflicts;
    enum zarc_hal_power pending;
    bool pending_request;
    bool service_up;
    bool physical_up;
    bool pinned;
};

/* Pins the host binding once. Identifiers come from the approved release and
 * the permitted power states from the selected property set. */
enum zarc_result zarc_hal_pin(struct zarc_hal_binding *binding,
    const struct zarc_hal_pin *pin);
/* Declares one property. The direction has to agree with the access mode. */
enum zarc_result zarc_hal_property(struct zarc_hal_binding *binding, uint32_t id,
    uint32_t access, enum zarc_hal_direction direction);
/* Withdraws a declared property so it reports the unavailable state. */
enum zarc_result zarc_hal_withdraw(struct zarc_hal_binding *binding, uint32_t id);
/* Resolves one property access. `state` reports available, declared-unavailable
 * or unsupported, so an undeclared property is never treated as a value. */
enum zarc_result zarc_hal_resolve(struct zarc_hal_binding *binding, uint32_t id,
    uint32_t access, enum zarc_hal_state *state);
/* Applies one power request or report against the pinned permitted states. */
enum zarc_result zarc_hal_power(struct zarc_hal_binding *binding,
    enum zarc_hal_power power, enum zarc_hal_direction direction);
/* Records service and physical readiness as independent facts. */
enum zarc_result zarc_hal_ready(struct zarc_hal_binding *binding, bool service,
    bool physical);
/* The readiness a consumer may act on: reachable without a ready physical
 * backend is unavailable, never ready. */
enum zarc_result zarc_hal_ready_state(const struct zarc_hal_binding *binding);
#ifdef __cplusplus
}
#endif
#endif
