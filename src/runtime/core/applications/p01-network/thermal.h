/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_P01_THERMAL_H
#define ZARC_P01_THERMAL_H
#include <stdbool.h>
#include <stdint.h>
/* Selected bench policy: high threshold 2.2 V, low threshold 1.1 V
 * with a 3.3 V, 16-bit ADC. Not a qualified safety mechanism. */
#define P01_HOT_COUNTS 43690u
#define P01_COOL_COUNTS 21845u
static inline bool p01_thermal_inhibit(bool previous, uint16_t counts)
{
    if (counts>=P01_HOT_COUNTS) return true;
    if (counts<=P01_COOL_COUNTS) return false;
    return previous;
}
#endif
