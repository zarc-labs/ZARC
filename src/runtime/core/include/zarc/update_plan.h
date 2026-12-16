/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_UPDATE_PLAN_H
#define ZARC_UPDATE_PLAN_H
#include "zarc/update_admission.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Coordinate a selected multi-controller update (ZARC-ADOPT-028).
 *
 * The plan declares dependency order, the compatibility window that every
 * target version must satisfy, and readiness per node. Nodes are activated in
 * dependency order only; a node that is offline is skipped with an explicit
 * disposition instead of being silently treated as updated, and a dependent of
 * a skipped or failed node is failed with a disposition rather than activated
 * against an unconfirmed peer. Local recovery remains ZARC-ASR-007.
 *
 * The module performs no transfer, no flashing and no health probe; the caller
 * completes each node with an observed result. No heap. */

#define ZARC_PLAN_MAX_NODES 8

enum zarc_plan_state {
    ZARC_PLAN_PENDING,
    ZARC_PLAN_READY,
    ZARC_PLAN_ACTIVE,
    ZARC_PLAN_SKIPPED,
    ZARC_PLAN_FAILED
};
struct zarc_plan_node {
    char id[ZARC_UPDATE_ID_MAX];
    uint32_t order;      /* strictly increasing along a dependency edge */
    uint32_t depends;    /* bit mask of node indexes this node requires */
    bool online;
    struct zarc_update_version from, to;
    enum zarc_plan_state state;
    char disposition[ZARC_UPDATE_ID_MAX];
};
struct zarc_plan {
    struct zarc_update_version min_compatibility, max_compatibility;
    struct zarc_plan_node nodes[ZARC_PLAN_MAX_NODES];
    size_t count;
    bool begun;
    uint32_t activations, skips, failures;
};

enum zarc_result zarc_plan_init(struct zarc_plan *plan,
    struct zarc_update_version min_compatibility, struct zarc_update_version max_compatibility);
/* Refuses a duplicate identity, a forward or self dependency, an order that
 * does not follow its dependencies, and a target version outside the
 * compatibility window. */
enum zarc_result zarc_plan_add(struct zarc_plan *plan, const char *id, uint32_t order,
    uint32_t depends, bool online, struct zarc_update_version from,
    struct zarc_update_version to);
enum zarc_result zarc_plan_begin(struct zarc_plan *plan);
/* Returns the next dependency-ready node index. Offline nodes are skipped here
 * with an "offline" disposition and a dependent of a skipped or failed node is
 * failed with "dependency-unavailable"; the returned index is READY only. */
enum zarc_result zarc_plan_next(struct zarc_plan *plan, size_t *index);
/* Completes a READY node from the observed result. A failed health check
 * requires a reason and never reports the node active. */
enum zarc_result zarc_plan_complete(struct zarc_plan *plan, size_t index, bool healthy,
    const char *reason);
size_t zarc_plan_remaining(const struct zarc_plan *plan);
#ifdef __cplusplus
}
#endif
#endif
