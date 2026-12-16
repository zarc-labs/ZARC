/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_P01_RECOVERY_H
#define ZARC_P01_RECOVERY_H
#include <stdbool.h>
#include <stdint.h>
#define P01_RX_TIMEOUT_MS 1000u
enum p01_hold { P01_HOLD_NONE, P01_HOLD_MAINTENANCE, P01_HOLD_RX_LOSS, P01_HOLD_RESTART };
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
/* Single-owner cursor for an admitted isolated bench peer. A higher epoch
 * invalidates readiness; same-epoch replay and older epochs never refresh
 * the cursor. Production authentication and durable remote floors are
 * separate obligations. */
struct p01_peer_cursor { uint32_t epoch,sequence; };
enum p01_peer_result { P01_PEER_REFUSED, P01_PEER_FRESH, P01_PEER_RESTART };
static inline enum p01_peer_result p01_peer_observe(struct p01_peer_cursor *p,
    uint32_t epoch,uint32_t seq)
{
    if (!p || !epoch || !seq || epoch<p->epoch ||
        (epoch==p->epoch && seq<=p->sequence)) return P01_PEER_REFUSED;
    const bool restart=p->epoch!=0 && epoch>p->epoch;
    p->epoch=epoch; p->sequence=seq;
    return restart?P01_PEER_RESTART:P01_PEER_FRESH;
}
#endif
