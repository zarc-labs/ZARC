/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_CYCLIC_EXCHANGE_H
#define ZARC_CYCLIC_EXCHANGE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate cyclic signal exchange contract (ZARC-CON-030).
 * One serialized owner per exchange; no hardware or transport authority.
 * All times are the same selected monotonic 32-bit millisecond counter.
 * Differences at or above half the counter range are ambiguous and are
 * refused rather than interpreted as a wrapped interval.
 *
 * This is the native interarrival profile. It has no slot sequence or
 * epoch. A deadline shorter than the period requires observations more
 * often than one transmission per period. Do not select this profile
 * for the host sequence-based nominal slot gate.
 *
 * The allocated period bounds transmission spacing: an early transmission
 * is refused and a transmission later than the period plus the receive
 * deadline is counted as late. The allocated receive deadline bounds the
 * age of accepted observations; a later observation is refused as expired,
 * counted as missed and resynchronizes the receive baseline.
 *
 * The unavailable-state policy decides what a consumer sees when the
 * deadline has passed: HOLD retains the last accepted value but reports
 * STALE, UNAVAILABLE reports the signal as absent. Neither policy invents
 * a fresh value. */
enum zarc_cyclic_miss_policy { ZARC_CYCLIC_HOLD, ZARC_CYCLIC_UNAVAILABLE };
enum zarc_cyclic_availability {
    ZARC_CYCLIC_STATE_VALID, ZARC_CYCLIC_STATE_STALE, ZARC_CYCLIC_STATE_ABSENT
};
struct zarc_cyclic_exchange {
    uint32_t period_ms, deadline_ms;
    enum zarc_cyclic_miss_policy on_miss;
    uint32_t tx_last_ms, rx_last_ms;
    uint32_t tx_count, rx_count, missed, late;
    uint32_t outage;
    bool tx_started, rx_started, configured;
    uint32_t rx_baseline_ms; /* Admission phase, independent of last acceptance. */
};
/* period_ms and deadline_ms are nonzero and deadline_ms <= period_ms < 2^31.
 * Zero-initialize the object before the first initialization. */
enum zarc_result zarc_cyclic_init(struct zarc_cyclic_exchange *,
    uint32_t period_ms, uint32_t deadline_ms, enum zarc_cyclic_miss_policy);
/* Records an allocated transmission. The first call establishes the phase.
 * Refusal leaves counters and phase unchanged. late is explicitly set. */
enum zarc_result zarc_cyclic_transmit(struct zarc_cyclic_exchange *,
    uint32_t now_ms, bool *late);
/* Records an observation of the cyclic signal. The first call establishes
 * the receive baseline. An observation older than the deadline is refused
 * as ZARC_EXPIRED, counted against the elapsed deadline windows and resets
 * only the admission baseline. Equal timestamps return ZARC_CONFLICT.
 * accepted is explicitly set. */
enum zarc_result zarc_cyclic_receive(struct zarc_cyclic_exchange *,
    uint32_t now_ms, bool *accepted);
/* Side-effect-free availability snapshot. age_ms is the time since the last
 * accepted observation and is written only when the elapsed interval is
 * unambiguous. */
enum zarc_cyclic_availability zarc_cyclic_availability(
    const struct zarc_cyclic_exchange *, uint32_t now_ms, uint32_t *age_ms);
/* Periodic accounting without an observation: updates missed for every
 * new deadline window since the current admission baseline. */
enum zarc_result zarc_cyclic_poll(struct zarc_cyclic_exchange *, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif
