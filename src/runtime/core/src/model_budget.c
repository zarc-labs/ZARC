/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_budget.h"

static bool profile_zero(const struct zarc_budget_profile *profile)
{
    size_t d;
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        if (profile->limit[d] == 0u) return true;
    return false;
}

enum zarc_result zarc_budget_declare(struct zarc_budget *budget,
    const struct zarc_budget_profile *profile)
{
    if (budget == NULL || profile == NULL) return ZARC_INVALID;
    /* Every dimension has to be stated: an omitted limit cannot be respected. */
    if (profile_zero(profile)) return ZARC_INVALID;
    /* The profile describes one exact target and is declared once. */
    if (budget->declared) return ZARC_CONFLICT;
    budget->profile = *profile;
    budget->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_budget_measure(struct zarc_budget *budget,
    const struct zarc_budget_profile *observed)
{
    size_t d;
    if (budget == NULL || observed == NULL) return ZARC_INVALID;
    if (!budget->declared) {
        if (budget->refusals < UINT32_MAX) budget->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A measurement beyond the declared peak proves the profile wrong. It is
     * latched and never smoothed into the recorded worst case. */
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++) {
        if (observed->limit[d] > budget->profile.limit[d]) {
            if (budget->overruns < UINT32_MAX) budget->overruns++;
            budget->exceeded = true;
            return ZARC_FULL;
        }
    }
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        if (observed->limit[d] > budget->worst.limit[d])
            budget->worst.limit[d] = observed->limit[d];
    if (budget->measured < UINT8_MAX) budget->measured++;
    /* The declared peak minus the worst observed value is the only measured
     * margin behind the peak claim. */
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        budget->uncertainty[d] = budget->profile.limit[d] - budget->worst.limit[d];
    return ZARC_OK;
}

enum zarc_result zarc_budget_reserve(struct zarc_budget *budget,
    const struct zarc_budget_profile *demand, enum zarc_budget_dimension *blocking)
{
    size_t d;
    if (budget == NULL || demand == NULL) return ZARC_INVALID;
    if (!budget->declared) {
        if (budget->refusals < UINT32_MAX) budget->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (profile_zero(demand)) return ZARC_INVALID;
    /* A budget already proven insufficient authorizes nothing further. */
    if (budget->exceeded) {
        if (budget->refusals < UINT32_MAX) budget->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Compare as `demand > limit - allocated` so the sum cannot wrap. */
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++) {
        if (demand->limit[d] > budget->profile.limit[d] - budget->allocated.limit[d]) {
            if (blocking != NULL) *blocking = (enum zarc_budget_dimension)d;
            if (budget->refusals < UINT32_MAX) budget->refusals++;
            return ZARC_FULL;
        }
    }
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        budget->allocated.limit[d] += demand->limit[d];
    if (budget->reservations < UINT32_MAX) budget->reservations++;
    return ZARC_OK;
}

enum zarc_result zarc_budget_release(struct zarc_budget *budget,
    const struct zarc_budget_profile *demand)
{
    size_t d;
    if (budget == NULL || demand == NULL) return ZARC_INVALID;
    if (!budget->declared) {
        if (budget->refusals < UINT32_MAX) budget->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (profile_zero(demand)) return ZARC_INVALID;
    /* Returning more than was allocated would invent capacity. */
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        if (demand->limit[d] > budget->allocated.limit[d]) {
            if (budget->refusals < UINT32_MAX) budget->refusals++;
            return ZARC_INVALID;
        }
    for (d = 0; d < ZARC_BUDGET_DIMENSIONS; d++)
        budget->allocated.limit[d] -= demand->limit[d];
    if (budget->releases < UINT32_MAX) budget->releases++;
    return ZARC_OK;
}
