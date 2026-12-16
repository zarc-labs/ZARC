/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/domain_compat.h"

#include <string.h>

static struct zarc_domain_profile *find_profile(struct zarc_domain_set *set,
    uint32_t id)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_DOMAIN_PROFILES; i++)
        if (set->profiles[i].id == id) return &set->profiles[i];
    return NULL;
}

enum zarc_result zarc_domain_record(struct zarc_domain_set *set, uint32_t id,
    uint16_t version, uint32_t boot_image, uint32_t initialization)
{
    struct zarc_domain_profile *slot;
    if (set == NULL) return ZARC_INVALID;
    /* A domain without an identity, a version, a firmware dependency or an
     * initialization evidence identity is not a recorded composition. */
    if (id == 0u || version == 0u || boot_image == 0u || initialization == 0u)
        return ZARC_INVALID;
    if (find_profile(set, id) != NULL) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    if (set->count >= ZARC_DOMAIN_PROFILES) return ZARC_FULL;
    slot = &set->profiles[set->count];
    memset(slot, 0, sizeof(*slot));
    slot->id = id;
    slot->version = version;
    slot->boot_image = boot_image;
    slot->initialization = initialization;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_domain_claim(struct zarc_domain_set *set, uint32_t id,
    enum zarc_domain_boundary boundary, uint32_t owner, bool exclusive)
{
    struct zarc_domain_profile *profile;
    if (set == NULL) return ZARC_INVALID;
    if ((unsigned)boundary >= ZARC_DOMAIN_COUNT) return ZARC_INVALID;
    if (owner == 0u) return ZARC_INVALID;
    profile = find_profile(set, id);
    if (profile == NULL) {
        set->refusals++;
        return ZARC_UNKNOWN;
    }
    /* One boundary has one claim per profile; a second claim is a competing
     * composition, not a refinement. */
    if (profile->claims[boundary].owner != 0u) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    profile->claims[boundary].owner = owner;
    profile->claims[boundary].exclusive = exclusive;
    profile->claims[boundary].initialized = false;
    return ZARC_OK;
}

enum zarc_result zarc_domain_initialize(struct zarc_domain_set *set, uint32_t id,
    enum zarc_domain_boundary boundary)
{
    struct zarc_domain_profile *profile;
    if (set == NULL) return ZARC_INVALID;
    if ((unsigned)boundary >= ZARC_DOMAIN_COUNT) return ZARC_INVALID;
    profile = find_profile(set, id);
    if (profile == NULL) {
        set->refusals++;
        return ZARC_UNKNOWN;
    }
    /* Ownership precedes evidence: there is nothing to initialize until a
     * boundary has been claimed. */
    if (profile->claims[boundary].owner == 0u) {
        set->refusals++;
        return ZARC_UNAVAILABLE;
    }
    profile->claims[boundary].initialized = true;
    return ZARC_OK;
}

static uint32_t missing_boundaries(const struct zarc_domain_set *set)
{
    uint32_t missing = 0u;
    size_t i;
    unsigned b;
    for (i = 0; i < set->count && i < ZARC_DOMAIN_PROFILES; i++)
        for (b = 0; b < ZARC_DOMAIN_COUNT; b++) {
            const struct zarc_domain_claim *claim = &set->profiles[i].claims[b];
            if (claim->owner == 0u || !claim->initialized) missing |= 1u << b;
        }
    return missing;
}

static bool exclusive_clash(const struct zarc_domain_set *set)
{
    size_t first;
    size_t second;
    unsigned b;
    for (b = 0; b < ZARC_DOMAIN_COUNT; b++)
        for (first = 0; first < set->count && first < ZARC_DOMAIN_PROFILES; first++) {
            const struct zarc_domain_claim *a = &set->profiles[first].claims[b];
            if (!a->exclusive) continue;
            for (second = first + 1u;
                 second < set->count && second < ZARC_DOMAIN_PROFILES; second++) {
                const struct zarc_domain_claim *o =
                    &set->profiles[second].claims[b];
                if (o->exclusive && o->owner != 0u && o->owner != a->owner)
                    return true;
            }
        }
    return false;
}

enum zarc_result zarc_domain_admit(struct zarc_domain_set *set, uint32_t *missing)
{
    uint32_t gaps;
    if (set == NULL || missing == NULL) return ZARC_INVALID;
    if (set->count == 0u) { set->refusals++; return ZARC_INVALID; }
    set->admitted = false;
    *missing = 0u;
    gaps = missing_boundaries(set);
    if (gaps != 0u) {
        *missing = gaps;
        set->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    /* An exclusive boundary held by two owners cannot be composed; the set is
     * excluded instead of being ordered into a winner. */
    if (exclusive_clash(set)) {
        set->conflicts++;
        return ZARC_CONFLICT;
    }
    set->admitted = true;
    set->admissions++;
    return ZARC_OK;
}

enum zarc_result zarc_domain_restart(struct zarc_domain_set *set)
{
    size_t i;
    unsigned b;
    if (set == NULL) return ZARC_INVALID;
    if (set->count == 0u) { set->refusals++; return ZARC_INVALID; }
    /* The recorded composition and versioned dependency data survive; only the
     * initialization evidence is lost across an independent restart. */
    for (i = 0; i < set->count && i < ZARC_DOMAIN_PROFILES; i++)
        for (b = 0; b < ZARC_DOMAIN_COUNT; b++)
            set->profiles[i].claims[b].initialized = false;
    set->admitted = false;
    set->restarts++;
    return ZARC_OK;
}
