/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lifecycle_ownership.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_assignment(void)
{
    struct zarc_owner_matrix matrix;
    uint32_t owner = 7u;
    bool complete = true;
    memset(&matrix, 0, sizeof(matrix));

    CHECK(zarc_ownership_assign(&matrix, (enum zarc_owner_domain)9,
        ZARC_PHASE_RUN, 1u) == ZARC_INVALID);
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VEHICLE,
        (enum zarc_owner_phase)9, 1u) == ZARC_INVALID);
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        0u) == ZARC_INVALID);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        &owner) == ZARC_UNAVAILABLE);
    CHECK(owner == 0u);

    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        1u) == ZARC_OK);
    /* A second principal for the same domain phase is a competing owner. */
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        2u) == ZARC_CONFLICT);
    CHECK(matrix.refusals == 1u);
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        1u) == ZARC_CONFLICT);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_VEHICLE, ZARC_PHASE_RUN,
        &owner) == ZARC_OK);
    CHECK(owner == 1u);

    /* Each domain keeps its own owner in the same phase. */
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_SERVICE, ZARC_PHASE_RUN,
        2u) == ZARC_OK);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_SERVICE, ZARC_PHASE_RUN,
        &owner) == ZARC_OK);
    CHECK(owner == 2u);

    CHECK(zarc_ownership_complete(&matrix, ZARC_DOMAIN_VEHICLE, &complete) ==
        ZARC_OK);
    CHECK(complete == false);
    CHECK(zarc_ownership_complete(&matrix, (enum zarc_owner_domain)9, &complete) ==
        ZARC_INVALID);
}

static void test_transfer_and_authority(void)
{
    struct zarc_owner_matrix matrix;
    uint32_t owner = 0u;
    bool complete = false;
    size_t phase;
    memset(&matrix, 0, sizeof(matrix));

    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_RESOURCE, ZARC_PHASE_RESET,
        10u) == ZARC_OK);
    /* Only the current owner may hand authority on. */
    CHECK(zarc_ownership_transfer(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 11u, 12u) == ZARC_DENIED);
    CHECK(zarc_ownership_transfer(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 10u, 10u) == ZARC_CONFLICT);
    CHECK(zarc_ownership_transfer(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 10u, 0u) == ZARC_INVALID);
    CHECK(zarc_ownership_transfer(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 10u, 12u) == ZARC_OK);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_RESOURCE, ZARC_PHASE_RESET,
        &owner) == ZARC_OK);
    CHECK(owner == 12u);

    CHECK(zarc_ownership_authorizes(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 12u) == true);
    CHECK(zarc_ownership_authorizes(&matrix, ZARC_DOMAIN_RESOURCE,
        ZARC_PHASE_RESET, 10u) == false);
    /* An unassigned domain phase authorizes nobody. */
    CHECK(zarc_ownership_authorizes(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_RESET,
        12u) == false);
    CHECK(zarc_ownership_authorizes(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_RESET,
        0u) == false);

    /* A complete matrix has exactly one owner in every phase. */
    for (phase = 0; phase < ZARC_OWNER_PHASES; phase++)
        if (matrix.owner[ZARC_DOMAIN_RESOURCE][phase] == 0u)
            CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_RESOURCE,
                (enum zarc_owner_phase)phase, (uint32_t)(phase + 1u)) == ZARC_OK);
    CHECK(zarc_ownership_complete(&matrix, ZARC_DOMAIN_RESOURCE, &complete) ==
        ZARC_OK);
    CHECK(complete == true);
    for (phase = 0; phase < ZARC_OWNER_PHASES; phase++) {
        CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_RESOURCE,
            (enum zarc_owner_phase)phase, &owner) == ZARC_OK);
        CHECK(owner != 0u);
    }
}

static void test_phase_independence(void)
{
    struct zarc_owner_matrix matrix;
    uint32_t owner = 0u;
    memset(&matrix, 0, sizeof(matrix));

    /* The owner of reset, boot, maintenance and shutdown may differ, and it
     * must be assigned per phase rather than inherited. */
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_RESET, 3u) ==
        ZARC_OK);
    CHECK(zarc_ownership_assign(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_MAINTENANCE,
        4u) == ZARC_OK);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_RESET,
        &owner) == ZARC_OK);
    CHECK(owner == 3u);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_MAINTENANCE,
        &owner) == ZARC_OK);
    CHECK(owner == 4u);
    CHECK(zarc_ownership_owner(&matrix, ZARC_DOMAIN_VM, ZARC_PHASE_SHUTDOWN,
        &owner) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_assignment();
    test_transfer_and_authority();
    test_phase_independence();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-LIFECYCLE-OWNERSHIP PASS\n");
    return 0;
}
