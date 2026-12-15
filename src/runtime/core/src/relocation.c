/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/relocation.h"

#include <string.h>

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static bool holds_target(const struct zarc_relocation *relocation, uint32_t target)
{
    size_t i;
    for (i = 0; i < relocation->held_count && i < ZARC_RELOCATION_TARGETS; i++)
        if (relocation->held[i] == target) return true;
    return false;
}

enum zarc_result zarc_relocation_admit(
    const struct zarc_relocation_allocation *allocation,
    enum zarc_relocation_refusal *refusal)
{
    if (refusal != NULL) *refusal = ZARC_RELOCATION_ADMITTED;
    if (allocation == NULL) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_AUTHORITY_UNALLOCATED;
        return ZARC_INVALID;
    }
    if (!named(allocation->state_transfer)) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_STATE_TRANSFER_UNALLOCATED;
        return ZARC_DENIED;
    }
    if (!named(allocation->authority)) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_AUTHORITY_UNALLOCATED;
        return ZARC_DENIED;
    }
    if (allocation->resource_mask == 0u) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_RESOURCE_UNALLOCATED;
        return ZARC_DENIED;
    }
    if (allocation->timing_budget_us == 0u) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_TIMING_UNALLOCATED;
        return ZARC_DENIED;
    }
    if (!named(allocation->recovery)) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_RECOVERY_UNALLOCATED;
        return ZARC_DENIED;
    }
    /* State taken under a different epoch than the target requires cannot be
     * carried across without a declared transfer. */
    if (allocation->state_epoch != allocation->target_epoch) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_STATE_INCOMPATIBLE;
        return ZARC_INCOMPATIBLE;
    }
    return ZARC_OK;
}

enum zarc_result zarc_relocation_approve(struct zarc_relocation *relocation,
    uint32_t source, uint32_t target,
    const struct zarc_relocation_allocation *allocation,
    enum zarc_relocation_refusal *refusal)
{
    enum zarc_result result;
    if (relocation == NULL) return ZARC_INVALID;
    if (source == target) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_STATE_INCOMPATIBLE;
        return ZARC_INVALID;
    }
    result = zarc_relocation_admit(allocation, refusal);
    if (result != ZARC_OK) {
        relocation->refusals++;
        return result;
    }
    if (holds_target(relocation, target)) {
        if (refusal != NULL) *refusal = ZARC_RELOCATION_DUAL_OWNER;
        relocation->refusals++;
        return ZARC_CONFLICT;
    }
    relocation->allocation = *allocation;
    relocation->source = source;
    relocation->target = target;
    relocation->approved = true;
    relocation->active = false;
    relocation->failed = false;
    relocation->transition = ZARC_UNKNOWN;
    return ZARC_OK;
}

enum zarc_result zarc_relocation_activate(struct zarc_relocation *relocation,
    enum zarc_result transition)
{
    if (relocation == NULL || !relocation->approved) return ZARC_INVALID;
    relocation->transition = transition;
    if (transition != ZARC_OK) {
        /* A failed transition is visible, not silently rolled back. */
        relocation->failed = true;
        relocation->active = false;
        relocation->approved = false;
        relocation->refusals++;
        return ZARC_DENIED;
    }
    relocation->failed = false;
    relocation->active = true;
    relocation->approved = false;
    if (!holds_target(relocation, relocation->target)) {
        if (relocation->held_count >= ZARC_RELOCATION_TARGETS) {
            relocation->active = false;
            relocation->refusals++;
            return ZARC_FULL;
        }
        relocation->held[relocation->held_count] = relocation->target;
        relocation->held_count++;
    }
    return ZARC_OK;
}

enum zarc_result zarc_relocation_recover(struct zarc_relocation *relocation)
{
    if (relocation == NULL) return ZARC_INVALID;
    if (!relocation->failed) return ZARC_CONFLICT;
    /* The approved recovery reference was required at admission; a relocation
     * cannot reach this state without one. */
    relocation->failed = false;
    relocation->active = false;
    relocation->transition = ZARC_UNKNOWN;
    relocation->recoveries++;
    return ZARC_OK;
}

enum zarc_result zarc_relocation_release(struct zarc_relocation *relocation)
{
    size_t i;
    size_t kept = 0;
    if (relocation == NULL) return ZARC_INVALID;
    if (!relocation->active) return ZARC_CONFLICT;
    for (i = 0; i < relocation->held_count && i < ZARC_RELOCATION_TARGETS; i++) {
        if (relocation->held[i] == relocation->target) continue;
        relocation->held[kept] = relocation->held[i];
        kept++;
    }
    relocation->held_count = (uint8_t)kept;
    relocation->active = false;
    relocation->transition = ZARC_UNKNOWN;
    return ZARC_OK;
}
