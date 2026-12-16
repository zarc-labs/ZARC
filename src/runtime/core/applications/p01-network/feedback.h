/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_P01_FEEDBACK_H
#define ZARC_P01_FEEDBACK_H
#include "thermal.h"
/* Selected low-voltage fixtures only. ADC range 0..3.3 V, 16 bits.
 * Supply uses 5:1 scaling; position uses normalized full travel. */
static inline bool p01_feedback_inhibit(unsigned profile,bool previous,uint16_t counts)
{
    switch (profile) {
    case 0: return p01_thermal_inhibit(previous,counts);
    case 1:
        if (counts<=35746u) return true;
        if (counts>=43690u) return false;
        return previous;
    case 2:
        if (counts>=52428u) return true;
        if (counts<=13107u) return false;
        return previous;
    default: return true;
    }
}
#endif
