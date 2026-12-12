/* SPDX-License-Identifier: MIT */
#ifndef ZARC_LIFECYCLE_OWNERSHIP_H
#define ZARC_LIFECYCLE_OWNERSHIP_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate lifecycle ownership and physical-resource authority matrix
 * (ZARC-SYS-005, ZARC-SYS-007).
 *
 * The vehicle, physical resources, virtual machines and services each own
 * their own lifecycle state. For every domain and every phase exactly one
 * owner is assigned, so no two principals own one domain phase and no domain
 * phase is left unowned across reset, boot, run, maintenance and shutdown.
 * Only the assigned owner may act on its domain in that phase. No I/O. */

#define ZARC_OWNER_DOMAINS 4u
#define ZARC_OWNER_PHASES 5u

enum zarc_owner_domain {
    ZARC_DOMAIN_VEHICLE = 0,
    ZARC_DOMAIN_RESOURCE,
    ZARC_DOMAIN_VM,
    ZARC_DOMAIN_SERVICE
};

enum zarc_owner_phase {
    ZARC_PHASE_RESET = 0,
    ZARC_PHASE_BOOT,
    ZARC_PHASE_RUN,
    ZARC_PHASE_MAINTENANCE,
    ZARC_PHASE_SHUTDOWN
};

struct zarc_owner_matrix {
    uint32_t owner[ZARC_OWNER_DOMAINS][ZARC_OWNER_PHASES];
    uint32_t refusals;
};

/* Assigns the single owner of one domain phase. A second assignment to an
 * already owned domain phase is a competing owner and is refused. */
enum zarc_result zarc_ownership_assign(struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase,
    uint32_t owner);
enum zarc_result zarc_ownership_owner(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase,
    uint32_t *owner);
/* A transfer is accepted only from the current owner to a different,
 * non-zero principal; the authority never moves through a third party. */
enum zarc_result zarc_ownership_transfer(struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase,
    uint32_t from, uint32_t to);
/* Complete means every phase of the domain has an owner: no gap, and by the
 * assignment rule no competing owner. */
enum zarc_result zarc_ownership_complete(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, bool *complete);
/* Only the assigned owner is authorized for its domain phase; an unassigned
 * domain phase authorizes nobody. */
bool zarc_ownership_authorizes(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase,
    uint32_t principal);
#ifdef __cplusplus
}
#endif
#endif
