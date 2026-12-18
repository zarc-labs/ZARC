/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_HOST_ADAPTER_H
#define ZARC_HOST_ADAPTER_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate host/guest adaptation contract (ZARC-HOST-002/008/013).
 *
 * The adapter keeps no value cache of its own: it decides whether a host-side
 * value may still be used, whether a coordinated guest shutdown is inside its
 * bounded window, and whether each host/guest node is independently available
 * in every allocated phase. Evidence and timestamps come from the caller. No
 * heap, no clock, no I/O, no hardware authority. */

#define ZARC_HOST_ASSUMPTIONS 8u
#define ZARC_HOST_NAME_MAX 24u
#define ZARC_HOST_GUESTS 6u
#define ZARC_HOST_NODES 6u
#define ZARC_HOST_PHASES 4u

/* ZARC-HOST-002: a host restart invalidates host-side validity and every
 * outstanding assumption. An open session and a current snapshot are both
 * required before a value may be used, and every assumption is bound to the
 * session epoch it was taken in. */
struct zarc_host_assumption {
    char key[ZARC_HOST_NAME_MAX];
    uint32_t epoch;
    bool valid;
};

struct zarc_host_session {
    uint32_t epoch;
    uint32_t opened_ms;
    uint32_t restarts;
    uint32_t invalidations;
    struct zarc_host_assumption assumptions[ZARC_HOST_ASSUMPTIONS];
    uint8_t assumption_count;
    bool open;
    bool snapshot_current;
};

enum zarc_result zarc_host_open(struct zarc_host_session *session,
    uint32_t now_ms);
/* A fresh snapshot is required after every open and after every restart. */
enum zarc_result zarc_host_snapshot(struct zarc_host_session *session);
/* Records an assumption bound to the current epoch. The snapshot must be
 * current and the key must not already be recorded. */
enum zarc_result zarc_host_assume(struct zarc_host_session *session,
    const char *key);
/* True only while the assumption is bound to the current session epoch and the
 * snapshot is still current. Unknown keys are invalid, not unknown-but-usable. */
bool zarc_host_value_valid(const struct zarc_host_session *session,
    const char *key);
/* Invalidates the snapshot and every outstanding assumption. */
enum zarc_result zarc_host_restart(struct zarc_host_session *session,
    uint32_t now_ms);

/* ZARC-HOST-008: required guest shutdown readiness aggregated through bounded
 * coordination. A guest that never reports, reports late, or reports not ready
 * cannot hold the shutdown open past the allocated coordination window; the
 * approved fallback status is published instead. */
enum zarc_guest_readiness {
    ZARC_GUEST_UNKNOWN = 0,
    ZARC_GUEST_READY,
    ZARC_GUEST_NOT_READY
};

struct zarc_guest_readiness_report {
    char name[ZARC_HOST_NAME_MAX];
    enum zarc_guest_readiness readiness;
    uint32_t reported_ms;
    bool registered;
};

struct zarc_shutdown_coordination {
    struct zarc_guest_readiness_report guests[ZARC_HOST_GUESTS];
    uint8_t guest_count;
    uint32_t coordination_ms;
    uint32_t began_ms;
    uint32_t fallbacks;
    bool began;
};

enum zarc_result zarc_shutdown_register(struct zarc_shutdown_coordination *coord,
    const char *guest, uint32_t coordination_ms);
enum zarc_result zarc_shutdown_report(struct zarc_shutdown_coordination *coord,
    const char *guest, enum zarc_guest_readiness readiness, uint32_t now_ms);
enum zarc_result zarc_shutdown_begin(struct zarc_shutdown_coordination *coord,
    uint32_t now_ms);
/* ZARC_OK with "ready", ZARC_UNAVAILABLE with "pending", or ZARC_EXPIRED with
 * the approved fallback status once the coordination window has passed. */
enum zarc_result zarc_shutdown_poll(struct zarc_shutdown_coordination *coord,
    uint32_t now_ms, char *status, size_t capacity);

/* ZARC-HOST-013: independent startup, reset, maintenance and communication
 * availability for each integrated host/guest node, plus the approved recovery
 * order. Availability is per node and per phase; nothing is shared implicitly.
 * Enumerator names carry the ZARC_HOST_PHASE_ prefix so this enum can share a
 * translation unit with zarc/lifecycle_ownership.h, whose zarc_owner_phase
 * reserves the unprefixed ZARC_PHASE_* names with different values (MD-D1-F2).
 * The underlying values (0..3) are unchanged; only the source identifiers were
 * qualified, so wire/memory layout is unaffected. */
enum zarc_host_phase {
    ZARC_HOST_PHASE_STARTUP = 0,
    ZARC_HOST_PHASE_RESET = 1,
    ZARC_HOST_PHASE_MAINTENANCE = 2,
    ZARC_HOST_PHASE_COMMUNICATION = 3
};
_Static_assert(ZARC_HOST_PHASE_STARTUP == 0 && ZARC_HOST_PHASE_RESET == 1 &&
    ZARC_HOST_PHASE_MAINTENANCE == 2 && ZARC_HOST_PHASE_COMMUNICATION == 3,
    "zarc_host_phase wire values are frozen; rename only, never renumber");

struct zarc_host_node {
    char name[ZARC_HOST_NAME_MAX];
    uint32_t available_mask;
    uint32_t recovery_rank;
};

struct zarc_host_topology {
    struct zarc_host_node nodes[ZARC_HOST_NODES];
    uint8_t node_count;
    uint32_t denials;
};

/* recovery_rank is the approved order position and must be unique and non-zero. */
enum zarc_result zarc_host_node_add(struct zarc_host_topology *topology,
    const char *node, uint32_t recovery_rank);
enum zarc_result zarc_host_node_available(struct zarc_host_topology *topology,
    const char *node, enum zarc_host_phase phase, bool available);
/* True only when every registered node reports available in that phase. */
bool zarc_host_phase_available(const struct zarc_host_topology *topology,
    enum zarc_host_phase phase);
enum zarc_result zarc_host_recovery_order(const struct zarc_host_topology *topology,
    char (*names)[ZARC_HOST_NAME_MAX], size_t capacity, size_t *count);
#ifdef __cplusplus
}
#endif
#endif
