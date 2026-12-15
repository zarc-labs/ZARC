/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/relocation.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_relocation_allocation approved_allocation(void)
{
    struct zarc_relocation_allocation allocation;
    memset(&allocation, 0, sizeof(allocation));
    strcpy(allocation.state_transfer, "st-77");
    strcpy(allocation.authority, "auth-12");
    strcpy(allocation.recovery, "rec-05");
    allocation.resource_mask = 0x3u;
    allocation.timing_budget_us = 2500u;
    allocation.state_epoch = 4u;
    allocation.target_epoch = 4u;
    return allocation;
}

static void test_admission_reasons(void)
{
    struct zarc_relocation_allocation allocation = approved_allocation();
    enum zarc_relocation_refusal refusal = ZARC_RELOCATION_DUAL_OWNER;

    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_OK);
    CHECK(refusal == ZARC_RELOCATION_ADMITTED);

    allocation = approved_allocation();
    allocation.state_transfer[0] = '\0';
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_DENIED);
    CHECK(refusal == ZARC_RELOCATION_STATE_TRANSFER_UNALLOCATED);

    allocation = approved_allocation();
    allocation.authority[0] = '\0';
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_DENIED);
    CHECK(refusal == ZARC_RELOCATION_AUTHORITY_UNALLOCATED);

    allocation = approved_allocation();
    allocation.resource_mask = 0u;
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_DENIED);
    CHECK(refusal == ZARC_RELOCATION_RESOURCE_UNALLOCATED);

    allocation = approved_allocation();
    allocation.timing_budget_us = 0u;
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_DENIED);
    CHECK(refusal == ZARC_RELOCATION_TIMING_UNALLOCATED);

    allocation = approved_allocation();
    allocation.recovery[0] = '\0';
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_DENIED);
    CHECK(refusal == ZARC_RELOCATION_RECOVERY_UNALLOCATED);

    /* State from a different epoch than the target requires. */
    allocation = approved_allocation();
    allocation.state_epoch = 3u;
    CHECK(zarc_relocation_admit(&allocation, &refusal) == ZARC_INCOMPATIBLE);
    CHECK(refusal == ZARC_RELOCATION_STATE_INCOMPATIBLE);

    CHECK(zarc_relocation_admit(NULL, &refusal) == ZARC_INVALID);
}

static void test_activation_and_single_ownership(void)
{
    struct zarc_relocation relocation;
    struct zarc_relocation_allocation allocation = approved_allocation();
    enum zarc_relocation_refusal refusal = ZARC_RELOCATION_ADMITTED;
    memset(&relocation, 0, sizeof(relocation));

    CHECK(zarc_relocation_activate(&relocation, ZARC_OK) == ZARC_INVALID);
    CHECK(zarc_relocation_approve(&relocation, 1u, 1u, &allocation, &refusal)
        == ZARC_INVALID);

    CHECK(zarc_relocation_approve(&relocation, 1u, 7u, &allocation, &refusal) == ZARC_OK);
    CHECK(relocation.approved);
    CHECK(zarc_relocation_activate(&relocation, ZARC_OK) == ZARC_OK);
    CHECK(relocation.active);
    CHECK(relocation.held_count == 1u);
    CHECK(relocation.held[0] == 7u);

    /* The same target cannot be handed to a second activation. */
    CHECK(zarc_relocation_approve(&relocation, 2u, 7u, &allocation, &refusal)
        == ZARC_CONFLICT);
    CHECK(refusal == ZARC_RELOCATION_DUAL_OWNER);
    CHECK(relocation.refusals == 1u);

    CHECK(zarc_relocation_release(&relocation) == ZARC_OK);
    CHECK(!relocation.active);
    CHECK(relocation.held_count == 0u);
    CHECK(zarc_relocation_release(&relocation) == ZARC_CONFLICT);
    CHECK(zarc_relocation_approve(&relocation, 2u, 7u, &allocation, &refusal) == ZARC_OK);
}

static void test_failed_transition_and_recovery(void)
{
    struct zarc_relocation relocation;
    struct zarc_relocation_allocation allocation = approved_allocation();
    enum zarc_relocation_refusal refusal = ZARC_RELOCATION_ADMITTED;
    memset(&relocation, 0, sizeof(relocation));

    CHECK(zarc_relocation_recover(&relocation) == ZARC_CONFLICT);
    CHECK(zarc_relocation_approve(&relocation, 1u, 9u, &allocation, &refusal) == ZARC_OK);
    CHECK(zarc_relocation_activate(&relocation, ZARC_UNAVAILABLE) == ZARC_DENIED);
    CHECK(relocation.failed);
    CHECK(!relocation.active);
    CHECK(relocation.transition == ZARC_UNAVAILABLE);
    CHECK(relocation.held_count == 0u);
    /* A relocation whose admission was refused never became approvable. */
    CHECK(zarc_relocation_recover(&relocation) == ZARC_OK);
    CHECK(relocation.recoveries == 1u);
    CHECK(zarc_relocation_recover(&relocation) == ZARC_CONFLICT);

    /* After recovery the target is free again. */
    CHECK(zarc_relocation_approve(&relocation, 1u, 9u, &allocation, &refusal) == ZARC_OK);
    CHECK(zarc_relocation_activate(&relocation, ZARC_OK) == ZARC_OK);
    CHECK(relocation.held_count == 1u);
}

static void test_ownership_bounds(void)
{
    struct zarc_relocation relocation;
    struct zarc_relocation_allocation allocation = approved_allocation();
    enum zarc_relocation_refusal refusal = ZARC_RELOCATION_ADMITTED;
    uint32_t target;
    memset(&relocation, 0, sizeof(relocation));

    for (target = 1u; target <= ZARC_RELOCATION_TARGETS; target++) {
        CHECK(zarc_relocation_approve(&relocation, 100u, target, &allocation, &refusal)
            == ZARC_OK);
        CHECK(zarc_relocation_activate(&relocation, ZARC_OK) == ZARC_OK);
    }
    CHECK(relocation.held_count == ZARC_RELOCATION_TARGETS);
    /* A fifth distinct target has no room in the bounded ownership set. */
    CHECK(zarc_relocation_approve(&relocation, 100u, 99u, &allocation, &refusal) == ZARC_OK);
    CHECK(zarc_relocation_activate(&relocation, ZARC_OK) == ZARC_FULL);
    CHECK(!relocation.active);
    CHECK(relocation.refusals == 1u);
}

int main(void)
{
    test_admission_reasons();
    test_activation_and_single_ownership();
    test_failed_transition_and_recovery();
    test_ownership_bounds();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-RELOCATION PASS\n");
    return 0;
}
