/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_budget.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void fill(struct zarc_budget_profile *out, uint32_t memory, uint32_t storage,
    uint32_t deadline, uint32_t energy, uint32_t concurrency)
{
    memset(out, 0, sizeof(*out));
    out->limit[ZARC_BUDGET_MEMORY] = memory;
    out->limit[ZARC_BUDGET_STORAGE] = storage;
    out->limit[ZARC_BUDGET_DEADLINE] = deadline;
    out->limit[ZARC_BUDGET_ENERGY] = energy;
    out->limit[ZARC_BUDGET_CONCURRENCY] = concurrency;
}

static void declare(struct zarc_budget *budget)
{
    struct zarc_budget_profile profile;
    memset(budget, 0, sizeof(*budget));
    fill(&profile, 512u, 256u, 20u, 400u, 2u);
    CHECK(zarc_budget_declare(budget, &profile) == ZARC_OK);
}

static void test_declare(void)
{
    struct zarc_budget budget;
    struct zarc_budget_profile profile;
    memset(&budget, 0, sizeof(budget));
    fill(&profile, 512u, 256u, 20u, 400u, 2u);
    CHECK(zarc_budget_declare(NULL, &profile) == ZARC_INVALID);
    CHECK(zarc_budget_declare(&budget, NULL) == ZARC_INVALID);
    /* An omitted dimension cannot be respected, so the profile is refused. */
    profile.limit[ZARC_BUDGET_ENERGY] = 0u;
    CHECK(zarc_budget_declare(&budget, &profile) == ZARC_INVALID);
    fill(&profile, 512u, 256u, 20u, 400u, 2u);
    CHECK(zarc_budget_declare(&budget, &profile) == ZARC_OK);
    CHECK(budget.declared == true);
    /* The profile describes one exact target. */
    CHECK(zarc_budget_declare(&budget, &profile) == ZARC_CONFLICT);
}

static void test_measure(void)
{
    struct zarc_budget budget;
    struct zarc_budget_profile observed;
    declare(&budget);
    /* Nothing is measurable before the target profile exists. */
    memset(&budget, 0, sizeof(budget));
    fill(&observed, 100u, 100u, 5u, 100u, 1u);
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_UNAVAILABLE);
    CHECK(budget.refusals == 1u);

    declare(&budget);
    fill(&observed, 300u, 100u, 12u, 250u, 1u);
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_OK);
    CHECK(budget.measured == 1u);
    CHECK(budget.worst.limit[ZARC_BUDGET_MEMORY] == 300u);
    /* The declared peak minus the worst observed value is reported per
     * dimension as the measured uncertainty. */
    CHECK(budget.uncertainty[ZARC_BUDGET_MEMORY] == 212u);
    CHECK(budget.uncertainty[ZARC_BUDGET_DEADLINE] == 8u);
    CHECK(budget.uncertainty[ZARC_BUDGET_ENERGY] == 150u);

    /* A later, smaller observation never lowers the recorded worst case. */
    fill(&observed, 200u, 50u, 6u, 100u, 1u);
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_OK);
    CHECK(budget.worst.limit[ZARC_BUDGET_MEMORY] == 300u);
    CHECK(budget.uncertainty[ZARC_BUDGET_MEMORY] == 212u);

    /* A measurement beyond the declared peak latches an overrun. */
    fill(&observed, 600u, 100u, 12u, 250u, 1u);
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_FULL);
    CHECK(budget.exceeded == true);
    CHECK(budget.overruns == 1u);
}

static void test_reserve(void)
{
    struct zarc_budget budget;
    struct zarc_budget_profile demand;
    enum zarc_budget_dimension blocking = ZARC_BUDGET_MEMORY;
    declare(&budget);
    fill(&demand, 256u, 128u, 10u, 200u, 1u);

    CHECK(zarc_budget_reserve(NULL, &demand, &blocking) == ZARC_INVALID);
    CHECK(zarc_budget_reserve(&budget, NULL, &blocking) == ZARC_INVALID);
    /* A demand inside the peak is admitted. */
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_OK);
    CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 256u);
    /* A second identical demand fits exactly. */
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_OK);
    CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 512u);
    /* A third does not, and the blocking dimension is named. */
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_FULL);
    CHECK(blocking == ZARC_BUDGET_MEMORY);
    CHECK(budget.refusals == 1u);
    CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 512u);

    /* The concurrency dimension blocks on its own. */
    declare(&budget);
    fill(&demand, 1u, 1u, 1u, 1u, 2u);
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_OK);
    fill(&demand, 1u, 1u, 1u, 1u, 1u);
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_FULL);
    CHECK(blocking == ZARC_BUDGET_CONCURRENCY);

    /* Releasing the allocations reopens exactly what was taken. */
    declare(&budget);
    fill(&demand, 256u, 128u, 10u, 200u, 1u);
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_OK);
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_OK);
    CHECK(zarc_budget_release(&budget, &demand) == ZARC_OK);
    CHECK(zarc_budget_release(&budget, &demand) == ZARC_OK);
    CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 0u);
    CHECK(budget.releases == 2u);
    /* Releasing more than was allocated invents nothing. */
    CHECK(zarc_budget_release(&budget, &demand) == ZARC_INVALID);

    /* An exceeded budget authorizes nothing further. */
    declare(&budget);
    {
        struct zarc_budget_profile observed;
        fill(&observed, 900u, 1u, 1u, 1u, 1u);
        CHECK(zarc_budget_measure(&budget, &observed) == ZARC_FULL);
    }
    CHECK(zarc_budget_reserve(&budget, &demand, &blocking) == ZARC_UNAVAILABLE);
}

static void test_counter_exhaustion(void)
{
    struct zarc_budget budget;
    struct zarc_budget_profile observed, demand;
    unsigned int i;

    declare(&budget);
    fill(&observed, 100u, 50u, 5u, 100u, 1u);
    for (i = 0u; i < UINT8_MAX + 1u; i++)
        CHECK(zarc_budget_measure(&budget, &observed) == ZARC_OK);
    CHECK(budget.measured == UINT8_MAX);
    observed.limit[ZARC_BUDGET_MEMORY] = 300u;
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_OK);
    CHECK(budget.measured == UINT8_MAX);
    CHECK(budget.worst.limit[ZARC_BUDGET_MEMORY] == 300u);
    CHECK(budget.uncertainty[ZARC_BUDGET_MEMORY] == 212u);

    fill(&demand, 256u, 128u, 10u, 200u, 1u);
    budget.reservations = UINT32_MAX - 1u;
    budget.releases = UINT32_MAX - 1u;
    for (i = 0u; i < 2u; i++) {
        CHECK(zarc_budget_reserve(&budget, &demand, NULL) == ZARC_OK);
        CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 256u);
        CHECK(zarc_budget_release(&budget, &demand) == ZARC_OK);
        CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 0u);
    }
    CHECK(budget.reservations == UINT32_MAX);
    CHECK(budget.releases == UINT32_MAX);
    budget.refusals = UINT32_MAX - 1u;
    CHECK(zarc_budget_release(&budget, &demand) == ZARC_INVALID);
    CHECK(budget.refusals == UINT32_MAX);
    CHECK(zarc_budget_release(&budget, &demand) == ZARC_INVALID);
    CHECK(budget.refusals == UINT32_MAX);

    budget.overruns = UINT32_MAX - 1u;
    observed.limit[ZARC_BUDGET_MEMORY] = 513u;
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_FULL);
    CHECK(budget.overruns == UINT32_MAX);
    CHECK(zarc_budget_measure(&budget, &observed) == ZARC_FULL);
    CHECK(budget.overruns == UINT32_MAX);
    CHECK(budget.exceeded);
    CHECK(budget.worst.limit[ZARC_BUDGET_MEMORY] == 300u);
    CHECK(zarc_budget_reserve(&budget, &demand, NULL) == ZARC_UNAVAILABLE);
    CHECK(budget.refusals == UINT32_MAX);
    CHECK(budget.allocated.limit[ZARC_BUDGET_MEMORY] == 0u);
}

int main(void)
{
    test_declare();
    test_measure();
    test_reserve();
    test_counter_exhaustion();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-MODEL-BUDGET PASS\n");
    return 0;
}
