/* SPDX-License-Identifier: MIT */
#ifndef ZARC_P01_RECOVERY_H
#define ZARC_P01_RECOVERY_H
#include <stdbool.h>
#include <stdint.h>
#define P01_RX_TIMEOUT_MS 1000u
enum p01_hold { P01_HOLD_NONE, P01_HOLD_MAINTENANCE, P01_HOLD_RX_LOSS };
static inline enum p01_hold p01_hold_reason(bool maintenance, bool seen,
                                            uint32_t now, uint32_t last)
{
    if (maintenance) return P01_HOLD_MAINTENANCE;
    if (seen && now-last>=P01_RX_TIMEOUT_MS) return P01_HOLD_RX_LOSS;
    return P01_HOLD_NONE;
}
/* Only a fresh valid zero-demand observation may rearm a held service. */
static inline bool p01_may_rearm(bool maintenance, uint8_t demand,
                                 uint32_t seq, uint32_t previous)
{
    return !maintenance && demand==0 && seq>previous;
}
#endif
