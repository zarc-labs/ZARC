/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/domain_compat.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void claim_all(struct zarc_domain_set *set, uint32_t id, uint32_t owner,
    bool exclusive)
{
    unsigned b;
    for (b = 0; b < ZARC_DOMAIN_COUNT; b++)
        CHECK(zarc_domain_claim(set, id, (enum zarc_domain_boundary)b, owner,
            exclusive) == ZARC_OK);
}

static void init_all(struct zarc_domain_set *set, uint32_t id)
{
    unsigned b;
    for (b = 0; b < ZARC_DOMAIN_COUNT; b++)
        CHECK(zarc_domain_initialize(set, id, (enum zarc_domain_boundary)b) ==
            ZARC_OK);
}

static void test_record(void)
{
    struct zarc_domain_set set;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(NULL, 1u, 1u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_domain_record(&set, 0u, 1u, 1u, 1u) == ZARC_INVALID);
    CHECK(zarc_domain_record(&set, 1u, 0u, 1u, 1u) == ZARC_INVALID);
    /* No firmware dependency identity, no initialization evidence identity. */
    CHECK(zarc_domain_record(&set, 1u, 1u, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_domain_record(&set, 1u, 1u, 1u, 0u) == ZARC_INVALID);

    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_CONFLICT);
    CHECK(set.conflicts == 1u);
    CHECK(zarc_domain_record(&set, 2u, 3u, 11u, 22u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 3u, 4u, 12u, 23u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 4u, 4u, 12u, 24u) == ZARC_OK);
    CHECK(set.count == ZARC_DOMAIN_PROFILES);
    CHECK(zarc_domain_record(&set, 5u, 1u, 1u, 1u) == ZARC_FULL);
    CHECK(set.count == ZARC_DOMAIN_PROFILES);
    CHECK(set.profiles[0].version == 3u);
    CHECK(set.profiles[0].boot_image == 11u);
    CHECK(set.profiles[0].initialization == 21u);
}

static void test_claim(void)
{
    struct zarc_domain_set set;
    unsigned b;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_OK);

    CHECK(zarc_domain_claim(NULL, 1u, ZARC_DOMAIN_DEVICE, 1u, false) ==
        ZARC_INVALID);
    CHECK(zarc_domain_claim(&set, 1u, (enum zarc_domain_boundary)9, 1u, false) ==
        ZARC_INVALID);
    CHECK(zarc_domain_claim(&set, 1u, ZARC_DOMAIN_DEVICE, 0u, false) ==
        ZARC_INVALID);
    CHECK(zarc_domain_claim(&set, 9u, ZARC_DOMAIN_DEVICE, 1u, false) ==
        ZARC_UNKNOWN);
    CHECK(set.refusals == 1u);

    CHECK(zarc_domain_claim(&set, 1u, ZARC_DOMAIN_DEVICE, 1u, false) == ZARC_OK);
    CHECK(set.profiles[0].claims[ZARC_DOMAIN_DEVICE].initialized == false);
    /* One boundary, one claim: a competing placement is refused. */
    CHECK(zarc_domain_claim(&set, 1u, ZARC_DOMAIN_DEVICE, 2u, false) ==
        ZARC_CONFLICT);
    CHECK(set.conflicts == 1u);

    /* Ownership precedes evidence. */
    CHECK(zarc_domain_initialize(&set, 1u, ZARC_DOMAIN_RESET) == ZARC_UNAVAILABLE);
    CHECK(zarc_domain_initialize(&set, 9u, ZARC_DOMAIN_RESET) == ZARC_UNKNOWN);
    CHECK(zarc_domain_initialize(&set, 1u, (enum zarc_domain_boundary)9) ==
        ZARC_INVALID);
    CHECK(set.refusals == 3u);

    /* The device boundary is already claimed, so only the rest is placed. */
    for (b = 1; b < ZARC_DOMAIN_COUNT; b++)
        CHECK(zarc_domain_claim(&set, 1u, (enum zarc_domain_boundary)b, 1u,
            false) == ZARC_OK);
    init_all(&set, 1u);
    CHECK(set.profiles[0].claims[ZARC_DOMAIN_DEVICE].owner == 1u);
    CHECK(set.profiles[0].claims[ZARC_DOMAIN_DMA].initialized == true);
}

static void test_compatible_restart(void)
{
    struct zarc_domain_set set;
    uint32_t missing = 0u;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 2u, 3u, 11u, 22u) == ZARC_OK);
    claim_all(&set, 1u, 1u, false);
    claim_all(&set, 2u, 1u, false);
    init_all(&set, 1u);
    init_all(&set, 2u);

    CHECK(zarc_domain_admit(NULL, &missing) == ZARC_INVALID);
    CHECK(zarc_domain_admit(&set, NULL) == ZARC_INVALID);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_OK);
    CHECK(set.admitted == true);
    CHECK(set.admissions == 1u);
    CHECK(missing == 0u);

    /* An independent restart keeps the composed profile and its dependency
     * data but loses the initialization evidence. */
    CHECK(zarc_domain_restart(NULL) == ZARC_INVALID);
    CHECK(zarc_domain_restart(&set) == ZARC_OK);
    CHECK(set.restarts == 1u);
    CHECK(set.admitted == false);
    CHECK(set.profiles[0].version == 3u);
    CHECK(set.profiles[0].initialization == 21u);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_INCOMPATIBLE);
    CHECK(missing == ZARC_DOMAIN_ALL);
    CHECK(set.admitted == false);
    CHECK(set.refusals == 1u);

    /* The approved compatible set is re-established after the restart. */
    init_all(&set, 1u);
    init_all(&set, 2u);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_OK);
    CHECK(set.admissions == 2u);
    CHECK(missing == 0u);
}

static void test_missing_boundary(void)
{
    struct zarc_domain_set set;
    uint32_t missing = 0u;
    unsigned b;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_OK);
    for (b = 0; b < ZARC_DOMAIN_DMA; b++) {
        CHECK(zarc_domain_claim(&set, 1u, (enum zarc_domain_boundary)b, 1u,
            false) == ZARC_OK);
        CHECK(zarc_domain_initialize(&set, 1u, (enum zarc_domain_boundary)b) ==
            ZARC_OK);
    }
    /* The unclaimed DMA boundary is named, not assumed. */
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_INCOMPATIBLE);
    CHECK(missing == (1u << ZARC_DOMAIN_DMA));
    CHECK(set.admitted == false);

    /* Claimed but not initialized is still missing. */
    CHECK(zarc_domain_claim(&set, 1u, ZARC_DOMAIN_DMA, 1u, false) == ZARC_OK);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_INCOMPATIBLE);
    CHECK(missing == (1u << ZARC_DOMAIN_DMA));
    CHECK(set.refusals == 2u);

    CHECK(zarc_domain_initialize(&set, 1u, ZARC_DOMAIN_DMA) == ZARC_OK);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_OK);
    CHECK(missing == 0u);
}

static void test_exclusive_conflict(void)
{
    struct zarc_domain_set set;
    uint32_t missing = 0u;
    unsigned b;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(&set, 1u, 3u, 11u, 21u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 2u, 3u, 11u, 22u) == ZARC_OK);
    /* Two domains each demand exclusive ownership of the device boundary. */
    CHECK(zarc_domain_claim(&set, 1u, ZARC_DOMAIN_DEVICE, 1u, true) == ZARC_OK);
    CHECK(zarc_domain_claim(&set, 2u, ZARC_DOMAIN_DEVICE, 2u, true) == ZARC_OK);
    for (b = 1; b < ZARC_DOMAIN_COUNT; b++) {
        CHECK(zarc_domain_claim(&set, 1u, (enum zarc_domain_boundary)b, 1u,
            false) == ZARC_OK);
        CHECK(zarc_domain_claim(&set, 2u, (enum zarc_domain_boundary)b, 1u,
            false) == ZARC_OK);
    }
    init_all(&set, 1u);
    init_all(&set, 2u);

    /* Everything is initialized, yet the set cannot be composed. */
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_CONFLICT);
    CHECK(set.admitted == false);
    CHECK(set.conflicts == 1u);
    CHECK(missing == 0u);

    /* The same incompatible set fails again after a restart. */
    CHECK(zarc_domain_restart(&set) == ZARC_OK);
    init_all(&set, 1u);
    init_all(&set, 2u);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_CONFLICT);
    CHECK(set.conflicts == 2u);
    CHECK(set.admitted == false);
}

static void test_shared_exclusive(void)
{
    struct zarc_domain_set set;
    uint32_t missing = 0u;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_record(&set, 1u, 5u, 31u, 41u) == ZARC_OK);
    CHECK(zarc_domain_record(&set, 2u, 5u, 31u, 42u) == ZARC_OK);
    /* The same owner may hold the same boundaries exclusively in both. */
    claim_all(&set, 1u, 1u, true);
    claim_all(&set, 2u, 1u, true);
    init_all(&set, 1u);
    init_all(&set, 2u);
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_OK);
    CHECK(set.conflicts == 0u);
}

static void test_empty_set(void)
{
    struct zarc_domain_set set;
    uint32_t missing = 0u;
    memset(&set, 0, sizeof(set));
    CHECK(zarc_domain_admit(&set, &missing) == ZARC_INVALID);
    CHECK(zarc_domain_restart(&set) == ZARC_INVALID);
    CHECK(set.refusals == 2u);
    CHECK(set.admitted == false);
}

int main(void)
{
    test_record();
    test_claim();
    test_compatible_restart();
    test_missing_boundary();
    test_exclusive_conflict();
    test_shared_exclusive();
    test_empty_set();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-DOMAIN-COMPAT PASS\n");
    return 0;
}
