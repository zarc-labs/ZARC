/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_BROKER_LEASE_H
#define ZARC_BROKER_LEASE_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate host-link ownership state (ZARC-HOST-001). Exactly one guest owns
 * the link at a time. Ownership is a lease with a monotonic fencing token;
 * every mediated access is checked with zarc_broker_owned(), which rejects a
 * stale token, an expired lease and any non-owning guest. A lease cannot be
 * renewed beyond its hard ceiling, so a guest cannot occupy the link forever.
 *
 * The caller mediates access; this module never performs I/O. No heap. */
#define ZARC_BROKER_TIME_MAX 0x7FFFFFFFu

struct zarc_broker_config {
    uint32_t lease_ms;
    uint32_t max_lease_ms;
};

struct zarc_broker {
    uint32_t owner;
    uint32_t token;
    uint32_t granted_ms;
    uint32_t expiry_ms;
    uint32_t lease_ms;
    uint32_t max_lease_ms;
    uint32_t acquisitions, renewals, releases, denials, expiries;
    bool configured, held;
};

enum zarc_result zarc_broker_init(struct zarc_broker *broker,
    const struct zarc_broker_config *config);
/* Grants the lease and returns a new fencing token. A conflicting owner is
 * refused with ZARC_CONFLICT and counted. */
enum zarc_result zarc_broker_acquire(struct zarc_broker *broker, uint32_t guest,
    uint32_t now_ms, uint32_t *token);
enum zarc_result zarc_broker_renew(struct zarc_broker *broker, uint32_t guest,
    uint32_t token, uint32_t now_ms);
enum zarc_result zarc_broker_release(struct zarc_broker *broker, uint32_t guest,
    uint32_t token);
/* Fencing check for one mediated access; does not mutate the lease. */
bool zarc_broker_owned(const struct zarc_broker *broker, uint32_t guest,
    uint32_t token, uint32_t now_ms);
/* Expires a lease that ran out; returns ZARC_OK either way. */
enum zarc_result zarc_broker_poll(struct zarc_broker *broker, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif
