/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_MODEL_BUDGET_H
#define ZARC_MODEL_BUDGET_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Declared model resource budget for one exact target (ZARC-ADOPT-057).
 *
 * A budget is declared once for the target: peak working memory, persistent
 * storage, execution deadline, energy and concurrency, in one dimension order
 * shared by every structure here. Approved workloads are then measured, and the
 * worst observed behaviour is kept per dimension. The declared peak minus the
 * worst observed value is the reported uncertainty: a peak with no measured
 * margin behind it is an unverified claim, so the margin is exposed rather than
 * assumed.
 *
 * A measurement that goes beyond the declared peak is an overrun: it is
 * counted, latched and refused, because a budget that has already been
 * exceeded cannot authorize anything. Allocation is admitted only while
 * allocated plus demand stays inside the declared peak, and the dimension that
 * blocked it is named so the refusal is actionable. Releasing returns exactly
 * what was allocated. No I/O. */

#define ZARC_BUDGET_DIMENSIONS 5u

enum zarc_budget_dimension {
    ZARC_BUDGET_MEMORY = 0,
    ZARC_BUDGET_STORAGE,
    ZARC_BUDGET_DEADLINE,
    ZARC_BUDGET_ENERGY,
    ZARC_BUDGET_CONCURRENCY
};

struct zarc_budget_profile {
    uint32_t limit[ZARC_BUDGET_DIMENSIONS];
};

struct zarc_budget {
    struct zarc_budget_profile profile;
    struct zarc_budget_profile worst;
    struct zarc_budget_profile allocated;
    uint32_t uncertainty[ZARC_BUDGET_DIMENSIONS];
    /* Event counts saturate at their field maxima. At the maximum they
     * represent a lower bound, not an exact count. Budget decisions and
     * worst-case measurements continue independently of these counters. */
    uint32_t reservations;
    uint32_t refusals;
    uint32_t overruns;
    uint32_t releases;
    uint8_t measured;
    bool declared;
    bool exceeded;
};

/* Declares the exact target profile once. Every dimension has to be stated. */
enum zarc_result zarc_budget_declare(struct zarc_budget *budget,
    const struct zarc_budget_profile *profile);
/* Records the worst observed behaviour of an approved workload. A value beyond
 * the declared peak is an overrun and is refused rather than absorbed. */
enum zarc_result zarc_budget_measure(struct zarc_budget *budget,
    const struct zarc_budget_profile *observed);
/* Reserves one allocation inside the declared peak, naming the dimension that
 * blocked it when the demand does not fit. */
enum zarc_result zarc_budget_reserve(struct zarc_budget *budget,
    const struct zarc_budget_profile *demand, enum zarc_budget_dimension *blocking);
/* Returns a previous allocation. Releasing more than was allocated invents
 * nothing. */
enum zarc_result zarc_budget_release(struct zarc_budget *budget,
    const struct zarc_budget_profile *demand);
#ifdef __cplusplus
}
#endif
#endif
