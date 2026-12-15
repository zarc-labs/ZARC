/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_RELOCATION_H
#define ZARC_RELOCATION_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate runtime relocation admission (ZARC-ENG-037).
 *
 * A selected runtime relocation is admitted only when a state transfer, an
 * authority, a resource allocation, a timing budget and a recovery path were
 * all approved for that target, and when the transferred state belongs to the
 * target it is being moved to. One target holds ownership at a time. A failed
 * transition stays visible until the approved recovery path runs. Ordinary
 * design-time portability never requires this path. No heap, no clock. */

#define ZARC_RELOCATION_NAME_MAX 24u
#define ZARC_RELOCATION_TARGETS 4u

enum zarc_relocation_refusal {
    ZARC_RELOCATION_ADMITTED = 0,
    ZARC_RELOCATION_STATE_TRANSFER_UNALLOCATED,
    ZARC_RELOCATION_AUTHORITY_UNALLOCATED,
    ZARC_RELOCATION_RESOURCE_UNALLOCATED,
    ZARC_RELOCATION_TIMING_UNALLOCATED,
    ZARC_RELOCATION_RECOVERY_UNALLOCATED,
    ZARC_RELOCATION_STATE_INCOMPATIBLE,
    ZARC_RELOCATION_DUAL_OWNER
};

struct zarc_relocation_allocation {
    char state_transfer[ZARC_RELOCATION_NAME_MAX]; /* approved transfer reference */
    char authority[ZARC_RELOCATION_NAME_MAX];      /* approved authority reference */
    char recovery[ZARC_RELOCATION_NAME_MAX];       /* approved recovery reference */
    uint32_t resource_mask;                        /* non-zero: resources allocated */
    uint32_t timing_budget_us;                     /* non-zero: budget allocated */
    uint32_t state_epoch;                          /* epoch the state was taken in */
    uint32_t target_epoch;                         /* epoch the target requires */
};

struct zarc_relocation {
    struct zarc_relocation_allocation allocation;
    uint32_t source;
    uint32_t target;
    uint32_t held[ZARC_RELOCATION_TARGETS]; /* targets currently owned */
    uint8_t held_count;
    bool approved, active, failed;
    enum zarc_result transition;
    uint32_t refusals, recoveries;
};

/* Refuses with a distinct reason for every missing or incompatible allocation. */
enum zarc_result zarc_relocation_admit(
    const struct zarc_relocation_allocation *allocation,
    enum zarc_relocation_refusal *refusal);
/* Approval binds the allocation to one source and one target. A target already
 * held by another activation is refused as a dual owner. */
enum zarc_result zarc_relocation_approve(struct zarc_relocation *relocation,
    uint32_t source, uint32_t target,
    const struct zarc_relocation_allocation *allocation,
    enum zarc_relocation_refusal *refusal);
/* Activation reports the transition outcome supplied by the caller. A failed
 * transition is recorded and leaves the relocation inactive but unresolved. */
enum zarc_result zarc_relocation_activate(struct zarc_relocation *relocation,
    enum zarc_result transition);
/* Only a failed transition may be recovered, and only along the approved path. */
enum zarc_result zarc_relocation_recover(struct zarc_relocation *relocation);
enum zarc_result zarc_relocation_release(struct zarc_relocation *relocation);
#ifdef __cplusplus
}
#endif
#endif
