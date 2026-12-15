/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DEVICE_BINDING_H
#define ZARC_DEVICE_BINDING_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate native device binding contract (ZARC-ADOPT-006, ZARC-ADOPT-007,
 * ZARC-ADOPT-008).
 *
 * A device is only declared over an interface the platform advertises as
 * supported and physically conformant, and each device has exactly one owning
 * principal at a time: a second principal is a conflict, not a shared handle,
 * and only the owner may release it.
 *
 * Measured status is reported alongside the typed state, never in place of it:
 * voltage, current, temperature and fault quality are recorded only for a bound
 * device, and a status that claims hardware protection on behalf of software is
 * refused as incompatible. The independent hardware protection keeps its own
 * ownership; this module reports what it measured, nothing more.
 *
 * Sleep is entered only with declared wake sources, only in a supported mode,
 * and only while no device is bound, so device ownership is never dropped
 * behind the owner's back. Every wake reports the reason it was caused by, and
 * a wake from a source that was not armed is refused rather than attributed.
 * The caller supplies the mode, the source and the measurements. No I/O. */

#define ZARC_DEVICES 6u
#define ZARC_DEVICE_INTERFACES 9u

enum zarc_device_interface {
    ZARC_IF_GPIO = 0,
    ZARC_IF_ADC,
    ZARC_IF_PWM,
    ZARC_IF_SPI,
    ZARC_IF_I2C,
    ZARC_IF_UART,
    ZARC_IF_CAPTURE,
    ZARC_IF_SENT,
    ZARC_IF_PSI5
};

enum zarc_device_role {
    ZARC_DEVICE_OBSERVER = 0,
    ZARC_DEVICE_CONTROLLER
};

enum zarc_sleep_mode {
    ZARC_SLEEP_RUN = 0,
    ZARC_SLEEP_IDLE,
    ZARC_SLEEP_STANDBY,
    ZARC_SLEEP_OFF
};

enum zarc_wake_source {
    ZARC_WAKE_SOURCE_NONE = 0,
    ZARC_WAKE_SOURCE_CAN,
    ZARC_WAKE_SOURCE_GPIO,
    ZARC_WAKE_SOURCE_TIMER,
    ZARC_WAKE_SOURCE_DIAGNOSTIC
};

/* Measurements reported as they are; `available` distinguishes a device that is
 * present but reporting from one that is not. */
struct zarc_device_status {
    uint32_t voltage_mv;
    uint32_t current_ma;
    int32_t temperature_mc;
    uint32_t fault_quality;
    bool available;
    bool protection_owned_by_hardware;
};

struct zarc_device_binding {
    uint16_t id;
    enum zarc_device_interface interface;
    enum zarc_device_role role;
    uint32_t owner;
    struct zarc_device_status status;
    bool bound;
    bool status_valid;
};

struct zarc_device_set {
    uint32_t capabilities;
    uint32_t wake_sources;
    uint32_t wake_armed;
    uint32_t wake_reasons;
    struct zarc_device_binding devices[ZARC_DEVICES];
    uint8_t count;
    enum zarc_sleep_mode mode;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t sleeps;
    uint32_t wakes;
    bool declared;
    bool asleep;
};

#define ZARC_DEVICE_INTERFACE_BIT(interface) (1u << (unsigned)(interface))
#define ZARC_WAKE_SOURCE_BIT(source) (1u << (unsigned)(source))

/* The advertised interface mask is installed once and is never empty. */
enum zarc_result zarc_device_capabilities(struct zarc_device_set *set, uint32_t mask);
/* Only an advertised interface in a known role can carry a device, and the
 * identifier names exactly one device. */
enum zarc_result zarc_device_declare(struct zarc_device_set *set, uint16_t id,
    enum zarc_device_interface interface, enum zarc_device_role role);
/* Exclusive ownership: binding a bound device is a conflict, and a zero
 * principal owns nothing. */
enum zarc_result zarc_device_bind(struct zarc_device_set *set, uint16_t id,
    uint32_t principal);
enum zarc_result zarc_device_release(struct zarc_device_set *set, uint16_t id,
    uint32_t principal);
/* A status is recorded only for a bound device, and only when hardware
 * protection remains independently owned. */
enum zarc_result zarc_device_report(struct zarc_device_set *set, uint16_t id,
    const struct zarc_device_status *status);
enum zarc_result zarc_device_observe(const struct zarc_device_set *set, uint16_t id,
    struct zarc_device_status *out);
/* Declares the wake sources the platform supports. */
enum zarc_result zarc_device_wake_sources(struct zarc_device_set *set, uint32_t mask);
/* A sleep needs at least one supported wake source, is incompatible with an
 * unsupported source, and is denied while any device is still bound. */
enum zarc_result zarc_device_sleep(struct zarc_device_set *set,
    enum zarc_sleep_mode mode, uint32_t sources);
/* The wake reason is latched as reported; a source that was not armed is
 * refused instead of being attributed. */
enum zarc_result zarc_device_wake(struct zarc_device_set *set,
    enum zarc_wake_source source);
#ifdef __cplusplus
}
#endif
#endif
