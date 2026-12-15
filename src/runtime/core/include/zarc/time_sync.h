/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_TIME_SYNC_H
#define ZARC_TIME_SYNC_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate synchronized-time contract (ZARC-ADOPT-014).
 *
 * Time is never published as a bare number. Every reading carries the
 * synchronization epoch it belongs to, the uncertainty in microseconds and an
 * explicit quality state, so a consumer can tell synchronized time from
 * holdover time from lost time and can never mistake one for the other.
 *
 * The uncertainty is the declared base uncertainty of the last synchronization
 * plus the growth implied by the allocated drift over the elapsed local time.
 * A reading is
 *
 *   - synchronized while that uncertainty stays inside the allocated accuracy
 *     limit,
 *   - holdover once it grows past the limit, or immediately after the source is
 *     reported lost, while the allocated holdover window has not run out,
 *   - lost once the holdover window has run out, when no synchronization has
 *     ever succeeded, or when the local reference itself regresses.
 *
 * A synchronization cannot claim a smaller uncertainty than the source it came
 * from declares, and a lost clock is never usable. The caller supplies both the
 * local reading and the synchronized time; the module only compares, records
 * and degrades. No I/O, no clock read. */

#define ZARC_TIME_SOURCES 4u
#define ZARC_TIME_DRIFT_LIMIT_PPM 1000000u

enum zarc_sync_state {
    ZARC_SYNC_LOST = 0,
    ZARC_SYNC_HOLDOVER,
    ZARC_SYNC_SYNCHRONIZED
};

struct zarc_time_source {
    uint16_t id;
    uint32_t accuracy_us;
    bool available;
};

/* A published reading. Only `usable` readings may drive a consumer; `time_ms`
 * and `uncertainty_us` are zeroed whenever the reading is not usable. */
struct zarc_time_value {
    uint32_t time_ms;
    uint32_t uncertainty_us;
    uint32_t epoch;
    enum zarc_sync_state state;
    bool usable;
};

struct zarc_time_clock {
    struct zarc_time_source sources[ZARC_TIME_SOURCES];
    uint8_t count;
    uint16_t source;
    uint32_t epoch;
    uint32_t base_ms;
    uint32_t base_local_ms;
    uint32_t base_uncertainty_us;
    uint32_t drift_ppm;
    uint32_t holdover_ms;
    uint32_t accuracy_limit_us;
    uint32_t last_local_ms;
    uint32_t resyncs;
    uint32_t losses;
    uint32_t refusals;
    enum zarc_sync_state state;
    bool synced;
    bool allocated;
    bool degraded;
    bool monotonic;
};

/* Sources are identified and bounded; an accuracy of zero is not an accuracy. */
enum zarc_result zarc_time_declare_source(struct zarc_time_clock *clock, uint16_t id,
    uint32_t accuracy_us, bool available);
/* The drift, holdover and accuracy allocation is installed once; replacing it
 * requires a reset so a stale base cannot be reinterpreted under a new limit. */
enum zarc_result zarc_time_allocate(struct zarc_time_clock *clock, uint32_t drift_ppm,
    uint32_t holdover_ms, uint32_t accuracy_limit_us);
void zarc_time_reset(struct zarc_time_clock *clock);
/* Takes the synchronized time at a local reading. The epoch advances, and a
 * source that is unknown is invalid, unavailable is unavailable, and an
 * uncertainty better than the source declares is incompatible. */
enum zarc_result zarc_time_sync(struct zarc_time_clock *clock, uint16_t source,
    uint32_t time_ms, uint32_t uncertainty_us, uint32_t local_ms);
/* Projects the clock to a local reading. Quality is always reported even when
 * the reading is unusable. */
enum zarc_result zarc_time_read(struct zarc_time_clock *clock, uint32_t local_ms,
    struct zarc_time_value *out);
/* Reports that the last source was lost. The clock degrades to holdover and
 * becomes lost when the holdover window runs out. */
enum zarc_result zarc_time_lost(struct zarc_time_clock *clock, uint32_t local_ms);
#ifdef __cplusplus
}
#endif
#endif
