/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_REPLICA_OBSERVATION_H
#define ZARC_REPLICA_OBSERVATION_H
#include "zarc/core.h"
#ifdef __cplusplus
extern "C" {
#endif

/* WP-12: logical dual-replica comparison, not a hardware lockstep controller.
 * Distinct preallocated native contexts contribute to the same epoch/grant.
 * One serialized owner compares results; a missing or divergent result never
 * becomes valid. No scheduler, remote wait, or control authority. */
struct zarc_replica_pair {
    uint32_t epoch, grant, deadline_ms, last_clock, result[2];
    uint8_t received;
    bool configured, pending, fault;
};
/* Zero-initialize before first open; later opens require a newer epoch.
 * Begin, submit and finish reject invalid arguments or an unconfigured
 * pair. A regressed clock or latched fault returns ZARC_CONFLICT; a
 * pending deadline reached on a valid call returns ZARC_EXPIRED and
 * latches a fault. Begin rejects a pending or nonincreasing grant.
 * Submit rejects an incorrect epoch/grant with ZARC_DENIED, accepts a
 * repeated identical result, and faults on a divergent result. Submit
 * and finish return ZARC_UNAVAILABLE when no grant is pending; finish
 * also returns ZARC_UNAVAILABLE until both results are received. */
enum zarc_result zarc_replica_open(struct zarc_replica_pair *,uint32_t,bool);
enum zarc_result zarc_replica_begin(struct zarc_replica_pair *,uint32_t,uint32_t,uint32_t);
enum zarc_result zarc_replica_submit(struct zarc_replica_pair *,uint8_t,uint32_t,uint32_t,uint32_t,uint32_t);
enum zarc_result zarc_replica_finish(struct zarc_replica_pair *,uint32_t,uint32_t *);
#ifdef __cplusplus
}
#endif
#endif
