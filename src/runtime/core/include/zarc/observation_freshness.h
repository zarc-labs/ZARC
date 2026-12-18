/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_OBSERVATION_FRESHNESS_H
#define ZARC_OBSERVATION_FRESHNESS_H
#include "zarc/core.h"
#include "zarc/native_observation.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate transport freshness contract and producer identity tracking
 * (ZARC-CON-009, ZARC-CON-014).
 *
 * Producer identity is carried by the observation itself (boot epoch and
 * generation) and is deliberately independent of any link session: a new
 * link to a restarted producer is detected from identity, and a new link to
 * an unchanged producer is not treated as a restart.
 *
 * Every assessment names the producer clock, the receiver clock and the
 * synchronization epoch. Unknown identity, unknown synchronization, an
 * undeclared uncertainty or a clock regression all yield UNKNOWN, never
 * VALID. The receiver clock is the only clock read locally; the producer
 * time is translated with the declared offset and the reported age always
 * includes the declared uncertainty, so a sample is never claimed fresher
 * than the contract can prove. */
#define ZARC_FRESHNESS_BOUND_MAX 60000u
#define ZARC_FRESHNESS_PRODUCER_MAX 32u

enum zarc_freshness_state {
    ZARC_FRESHNESS_UNKNOWN = 0,
    ZARC_FRESHNESS_VALID,
    ZARC_FRESHNESS_STALE
};

struct zarc_freshness_contract {
    uint32_t producer_clock;
    uint32_t receiver_clock;
    uint32_t sync_epoch;
    int32_t offset_ms;      /* receiver_ms = produced_ms + offset_ms */
    uint32_t uncertainty_ms;
    uint32_t transit_max_ms;
};

struct zarc_freshness_sample {
    uint32_t clock;
    uint32_t sync_epoch;
    uint32_t boot_epoch;
    uint32_t generation;
    uint32_t sequence;
    uint32_t produced_ms;
    uint32_t quality;
    /* Declared origin of the transported value (M-07): an enum
     * zarc_observation_origin carried alongside the quality so a freshness
     * assessment cannot turn a simulated or relayed value into a measurement
     * claim. A zero-initialised sample is UNKNOWN, never HARDWARE. */
    uint32_t origin;
};

struct zarc_freshness_tracker {
    struct zarc_freshness_contract contract;
    uint32_t last_boot, last_generation, last_sequence, last_produced_ms;
    uint32_t last_received_ms;
    uint32_t restarts, refusals, changes;
    bool configured, producer_seen, receiver_seen, clock_fault;
    bool last_quality_good;
};

/* A contract may be installed once; a deliberate replacement starts from a
 * cleared tracker (zarc_freshness_reset) so state cannot silently carry over. */
enum zarc_result zarc_freshness_configure(struct zarc_freshness_tracker *tracker,
    const struct zarc_freshness_contract *contract);
void zarc_freshness_reset(struct zarc_freshness_tracker *tracker);
/* Consumes one transported observation. transit_ms is the measured transit,
 * age_ms the conservative age including the declared uncertainty. Outputs are
 * zero on UNKNOWN. */
enum zarc_freshness_state zarc_freshness_assess(struct zarc_freshness_tracker *tracker,
    const struct zarc_freshness_sample *sample, uint32_t receiver_clock,
    uint32_t received_ms, uint32_t *transit_ms, uint32_t *age_ms);
/* Reports current validity without a new sample. Does not mutate the tracker. */
enum zarc_freshness_state zarc_freshness_poll(
    const struct zarc_freshness_tracker *tracker, uint32_t receiver_clock,
    uint32_t now_ms, uint32_t *age_ms);
/* Projects the identity into the portable observation record so quality,
 * producer boot epoch and generation travel with the observation. */
enum zarc_result zarc_freshness_stamp(const struct zarc_freshness_sample *sample,
    int32_t value, const char *producer, struct zarc_native_observation *out);
#ifdef __cplusplus
}
#endif
#endif
