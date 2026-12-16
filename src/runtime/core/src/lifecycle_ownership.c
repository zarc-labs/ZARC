/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/lifecycle_ownership.h"

#include <string.h>

static int domain_valid(enum zarc_owner_domain domain)
{
    return (unsigned)domain < ZARC_OWNER_DOMAINS;
}

static int phase_valid(enum zarc_owner_phase phase)
{
    return (unsigned)phase < ZARC_OWNER_PHASES;
}

enum zarc_result zarc_ownership_assign(struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase, uint32_t owner)
{
    if (matrix == NULL) return ZARC_INVALID;
    if (!domain_valid(domain) || !phase_valid(phase)) return ZARC_INVALID;
    if (owner == 0u) return ZARC_INVALID;
    if (matrix->owner[domain][phase] == owner) return ZARC_CONFLICT;
    /* A second principal for one domain phase is a competing owner. */
    if (matrix->owner[domain][phase] != 0u) {
        matrix->refusals++;
        return ZARC_CONFLICT;
    }
    matrix->owner[domain][phase] = owner;
    return ZARC_OK;
}

enum zarc_result zarc_ownership_owner(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase, uint32_t *owner)
{
    if (matrix == NULL || owner == NULL) return ZARC_INVALID;
    if (!domain_valid(domain) || !phase_valid(phase)) return ZARC_INVALID;
    *owner = matrix->owner[domain][phase];
    return *owner == 0u ? ZARC_UNAVAILABLE : ZARC_OK;
}

enum zarc_result zarc_ownership_transfer(struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase, uint32_t from,
    uint32_t to)
{
    if (matrix == NULL) return ZARC_INVALID;
    if (!domain_valid(domain) || !phase_valid(phase)) return ZARC_INVALID;
    if (from == 0u || to == 0u) return ZARC_INVALID;
    if (from == to) return ZARC_CONFLICT;
    /* Only the current owner may hand the authority on. */
    if (matrix->owner[domain][phase] != from) {
        matrix->refusals++;
        return ZARC_DENIED;
    }
    matrix->owner[domain][phase] = to;
    return ZARC_OK;
}

enum zarc_result zarc_ownership_complete(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, bool *complete)
{
    size_t phase;
    if (matrix == NULL || complete == NULL) return ZARC_INVALID;
    if (!domain_valid(domain)) return ZARC_INVALID;
    *complete = true;
    for (phase = 0; phase < ZARC_OWNER_PHASES; phase++)
        if (matrix->owner[domain][phase] == 0u) *complete = false;
    return ZARC_OK;
}

bool zarc_ownership_authorizes(const struct zarc_owner_matrix *matrix,
    enum zarc_owner_domain domain, enum zarc_owner_phase phase,
    uint32_t principal)
{
    if (matrix == NULL) return false;
    if (!domain_valid(domain) || !phase_valid(phase)) return false;
    if (principal == 0u) return false;
    return matrix->owner[domain][phase] == principal;
}
