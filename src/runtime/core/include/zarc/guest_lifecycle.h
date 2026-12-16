/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_GUEST_LIFECYCLE_H
#define ZARC_GUEST_LIFECYCLE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Independent host/guest lifecycle and bounded shutdown coordination
 * (ZARC-HOST-002, ZARC-HOST-008, ZARC-HOST-013).
 *
 * The controller and its guests start, restart and are maintained
 * independently, and each node carries its own epoch. Restarting one node never
 * advances another's generation, but a restart invalidates the controller's
 * session and the snapshot taken under it: a new session and a fresh snapshot
 * are required before the controller reports anything again, because host-side
 * validity and outstanding assumptions belong to the generation that was
 * restarted and cannot be carried over.
 *
 * Shutdown readiness is aggregated inside one bounded window. A node that does
 * not report inside the window is not assumed ready: it carries the approved
 * fallback status and is counted, so missing readiness stays visible. Each node
 * declares which availability boundaries it serves, so startup, reset,
 * maintenance and communication availability are reported independently, and
 * the approved recovery order is the declared rank. No I/O. */

#define ZARC_GUESTS 4u

enum zarc_availability {
    ZARC_AVAIL_STARTUP = 1u << 0,
    ZARC_AVAIL_RESET = 1u << 1,
    ZARC_AVAIL_MAINTENANCE = 1u << 2,
    ZARC_AVAIL_COMMUNICATION = 1u << 3
};

#define ZARC_AVAIL_ALL ((uint32_t)(ZARC_AVAIL_STARTUP | ZARC_AVAIL_RESET | \
    ZARC_AVAIL_MAINTENANCE | ZARC_AVAIL_COMMUNICATION))

struct zarc_guest_node {
    uint32_t id;
    uint32_t epoch;
    uint32_t recovery_rank;
    uint32_t availability;
    bool host;
    bool started;
    bool shutdown_ready;
    bool fallback;
};

struct zarc_guest_set {
    struct zarc_guest_node nodes[ZARC_GUESTS];
    uint8_t count;
    uint16_t window_ms;
    uint32_t coordinator_ms;
    uint32_t session_epoch;
    uint32_t snapshot_epoch;
    uint32_t refusals;
    uint32_t conflicts;
    uint32_t restarts;
    uint32_t fallbacks;
    uint32_t sessions;
    bool session;
    bool snapshot;
    bool shutdown_complete;
};

/* Fixes the bounded readiness window. It is set once so a later caller cannot
 * quietly widen the cooperation deadline. */
enum zarc_result zarc_guest_window(struct zarc_guest_set *set, uint16_t window_ms);
/* Declares one node with its approved recovery rank, the availability
 * boundaries it serves, and whether it is the controller. At most one node is
 * the controller and the ranks are unique. */
enum zarc_result zarc_guest_declare(struct zarc_guest_set *set, uint32_t id,
    uint32_t recovery_rank, uint32_t availability, bool host);
/* First start of a node at generation 1. */
enum zarc_result zarc_guest_start(struct zarc_guest_set *set, uint32_t id,
    uint32_t epoch);
/* Restart of a node at a strictly newer generation. It drops the node's
 * shutdown readiness and invalidates the controller session and snapshot. */
enum zarc_result zarc_guest_restart(struct zarc_guest_set *set, uint32_t id,
    uint32_t epoch);
/* Opens the controller session for the current generation. */
enum zarc_result zarc_guest_session(struct zarc_guest_set *set);
/* Records a fresh snapshot under the live session. */
enum zarc_result zarc_guest_snapshot(struct zarc_guest_set *set);
/* Records one node's shutdown readiness. */
enum zarc_result zarc_guest_ready(struct zarc_guest_set *set, uint32_t id);
/* Aggregates shutdown readiness inside the bounded window. Nodes still missing
 * when the window closes take the approved fallback status. */
enum zarc_result zarc_guest_aggregate(struct zarc_guest_set *set, uint32_t now_ms);
/* Availability boundaries served right now: nothing is available unless the
 * controller runs, and each boundary comes from the nodes that serve it. */
uint32_t zarc_guest_available(const struct zarc_guest_set *set);
/* The node the approved recovery order reaches next. */
enum zarc_result zarc_guest_recovery_next(const struct zarc_guest_set *set,
    uint32_t *id);
#ifdef __cplusplus
}
#endif
#endif
