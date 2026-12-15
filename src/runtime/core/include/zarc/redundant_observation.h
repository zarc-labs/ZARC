/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_REDUNDANT_OBSERVATION_H
#define ZARC_REDUNDANT_OBSERVATION_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif

/* WP-14: serialized two-path observation receiver. The caller establishes
 * producer identity and common clock; no actuator authority is delegated.
 * Only one logical observation is delivered. Conflicting copies latch
 * unavailability until a strictly newer, explicitly admitted producer epoch. */
struct zarc_path_observation {
    uint32_t epoch, sequence, timestamp_ms, value;
};
struct zarc_redundant_receiver {
    struct zarc_path_observation last;
    uint32_t epoch, max_age_ms, clock_ms;
    uint8_t available, seen_paths;
    bool configured, seen, conflict;
};
/* Zero-initialize before first open; later opens require a newer epoch. */
enum zarc_result zarc_redundant_open(struct zarc_redundant_receiver *, uint32_t, uint32_t, bool);
enum zarc_result zarc_redundant_path(struct zarc_redundant_receiver *, uint8_t, bool);
enum zarc_result zarc_redundant_receive(struct zarc_redundant_receiver *, uint8_t,
    const struct zarc_path_observation *, uint32_t, bool, bool *);
enum zarc_result zarc_redundant_read(struct zarc_redundant_receiver *, uint32_t,
    struct zarc_path_observation *);
#ifdef __cplusplus
}
#endif
#endif
