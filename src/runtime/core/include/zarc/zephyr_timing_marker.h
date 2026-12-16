/* SPDX-License-Identifier: Apache-2.0 */
/* ZARC-SURFACE: candidate (ZARC-RT-010, ZARC-RT-022)
 * No translation unit includes this header and it is not in the installed
 * native SDK set. Laboratory instrumentation wrapper, not a delivered
 * supervision mechanism: it cannot establish physical GPIO ownership or
 * timing calibration. Obligations are recorded in
 * docs/design/engineering-services/candidate-implementation-links.json. */
#ifndef ZARC_ZEPHYR_TIMING_MARKER_H
#define ZARC_ZEPHYR_TIMING_MARKER_H
#include <zephyr/drivers/gpio.h>
#include "zarc/zephyr_periodic.h"

/* Laboratory instrumentation only. Composition must reserve a dedicated
 * active-high, direct local GPIO and verify that the selected driver
 * implements bounded ISR-safe set operations (not an external bus GPIO).
 * This wrapper cannot establish physical ownership or timing calibration. */
struct zarc_zephyr_timing_marker {
    struct gpio_dt_spec pin;
    bool configured;
};
static inline int zarc_zephyr_timing_marker_write(void *context,bool high)
{
    struct zarc_zephyr_timing_marker *marker=context;
    if (!marker || !marker->configured) return -1;
    return gpio_pin_set_dt(&marker->pin,high ? 1 : 0);
}
static inline enum zarc_result zarc_zephyr_timing_marker_init(
    struct zarc_zephyr_timing_marker *marker,const struct gpio_dt_spec *pin)
{
    if (!marker || !pin || !pin->port || k_is_in_isr() ||
        (pin->dt_flags & GPIO_ACTIVE_LOW) || marker->configured) return ZARC_INVALID;
    if (!gpio_is_ready_dt(pin) || gpio_pin_configure_dt(pin,GPIO_OUTPUT_INACTIVE))
        return ZARC_UNAVAILABLE;
    marker->pin=*pin;
    marker->configured=true;
    return ZARC_OK;
}
#endif
