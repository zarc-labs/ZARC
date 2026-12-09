/* SPDX-License-Identifier: MIT */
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
/* Zero-initialize the pair before zarc_replica_open.
 * Result semantics are identical across begin, submit and finish:
 *   ZARC_INVALID   arguments invalid or pair not configured;
 *   ZARC_DENIED    replica not admitted or epoch/grant mismatch;
 *   ZARC_EXPIRED   the pending grant's deadline has passed;
 *   ZARC_CONFLICT  regressed clock, latched fault, duplicate grant or a
 *                  divergent replica result;
 *   ZARC_UNAVAILABLE no pending grant or an incomplete replica set. */
enum zarc_result zarc_replica_open(struct zarc_replica_pair *,uint32_t,bool);
enum zarc_result zarc_replica_begin(struct zarc_replica_pair *,uint32_t,uint32_t,uint32_t);
enum zarc_result zarc_replica_submit(struct zarc_replica_pair *,uint8_t,uint32_t,uint32_t,uint32_t,uint32_t);
enum zarc_result zarc_replica_finish(struct zarc_replica_pair *,uint32_t,uint32_t *);
#ifdef __cplusplus
}
#endif
#endif
