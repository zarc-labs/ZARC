/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_NATIVE_E2E_H
#define ZARC_NATIVE_E2E_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Optional synthetic reference profile only; NOT AUTOSAR or safety evidence.
 * Single owner. No dynamic allocation, no cryptographic authentication. */
#define ZARC_E2E_MAX_PAYLOAD 256u
#define ZARC_E2E_MAX_FRAME 274u
struct zarc_e2e_receiver { uint32_t data_id, epoch, sequence; };
/* Legacy initializer is for fresh storage only. Owner-authorized lifecycle
 * and independent receive accounting are available through the additive API. */
enum zarc_e2e_frame_result {
    ZARC_E2E_ACCEPTED, ZARC_E2E_MALFORMED, ZARC_E2E_WRONG_CONTEXT,
    ZARC_E2E_EXHAUSTED, ZARC_E2E_STALE, ZARC_E2E_GAP, ZARC_E2E_OUTPUT_FULL
};
struct zarc_e2e_metrics {
    uint64_t received, accepted, rejected, malformed, wrong_context,
        exhausted, stale, gap_frames, output_full;
    bool saturated;
};
struct zarc_e2e_tracked_receiver {
    struct zarc_e2e_receiver receiver;
    struct zarc_e2e_metrics metrics;
};
/* Zero-initialized storage; immutable data identity across authorized epochs.
 * Counts are lifetime receive-call observations, not inferred lost packets.
 * A gap is a rejected frame indicating a sequence discontinuity. */
enum zarc_result zarc_e2e_open_tracked(struct zarc_e2e_tracked_receiver *,
    uint32_t data_id,uint32_t epoch,bool owner_authorized);
enum zarc_result zarc_e2e_receive_tracked(struct zarc_e2e_tracked_receiver *,
    const uint8_t *,size_t,uint8_t *,size_t,size_t *,enum zarc_e2e_frame_result *);

enum zarc_result zarc_e2e_init(struct zarc_e2e_receiver *, uint32_t, uint32_t);
enum zarc_result zarc_e2e_restart(struct zarc_e2e_receiver *, uint32_t);
enum zarc_result zarc_e2e_encode(uint32_t, uint32_t, uint32_t,
    const uint8_t *, size_t, uint8_t *, size_t, size_t *);
enum zarc_result zarc_e2e_receive(struct zarc_e2e_receiver *,
    const uint8_t *, size_t, uint8_t *, size_t, size_t *);
#ifdef __cplusplus
}
#endif
#endif
