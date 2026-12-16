/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ENVIRONMENTAL_CANDIDATE_H
#define ZARC_ENVIRONMENTAL_CANDIDATE_H
#include "zarc/sample_admission.h"

/* Single-owner candidate. A provider supplies one completed paired fetch.
 * Input: microdegrees C and micro-percent RH. Output: milli-units.
 * Configuration IDs are owner-selected allocations, not global assignments. */
enum env_status { ENV_READY, ENV_WARMUP, ENV_BUS_ERROR, ENV_CRC_ERROR,
                  ENV_DISCONNECTED, ENV_COMPENSATION_ERROR };
enum env_reason { ENV_ACCEPTED, ENV_MISSING, ENV_CLOCK, ENV_EPOCH,
                  ENV_SEQUENCE, ENV_STALE, ENV_PROVIDER, ENV_CALIBRATION, ENV_RANGE };
struct env_frame {
    enum env_status status;
    uint32_t epoch, tick_ms, calibration_revision;
    int64_t temperature_micro, humidity_micro;
};
struct env_config {
    uint32_t epoch, clock, max_age_ms, calibration_revision;
    uint32_t temperature_unit, humidity_unit, temperature_calibration, humidity_calibration;
    int32_t temperature_offset_milli, humidity_offset_milli;
};
struct env_context {
    struct env_config config;
    struct zarc_admission admission;
    uint32_t last_tick, last_now;
    bool configured, clock_fault;
};
struct env_pair {
    struct zarc_sensor_sample temperature, humidity;
    struct zarc_admission_result temperature_admission, humidity_admission;
    enum env_reason reason;
};
/* Zero-initialize context before use. Replacement requires a fresh context
 * and owner-selected epoch. No calibration authority is inferred. */
enum zarc_result env_init(struct env_context *, const struct env_config *);
/* Frame and now_ms must share the configured nonwrapping local clock.
 * Rejects publish a non-GOOD pair, never cached data. A clock regression
 * latches until explicit reinitialization with a new epoch. */
enum zarc_result env_project(struct env_context *, const struct env_frame *,
                             uint32_t now_ms, struct env_pair *);
#endif
