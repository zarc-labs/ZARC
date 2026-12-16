/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/placement.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static int valid_kind(enum zarc_placement_kind kind)
{
    return (unsigned)kind <= (unsigned)ZARC_PLACE_DISTRIBUTED;
}

static struct zarc_placement *find(struct zarc_placement_set *set,
    enum zarc_placement_kind kind)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_PLACEMENTS; i++)
        if (set->items[i].kind == kind) return &set->items[i];
    return NULL;
}

static const struct zarc_placement *find_const(
    const struct zarc_placement_set *set, enum zarc_placement_kind kind)
{
    size_t i;
    for (i = 0; i < set->count && i < ZARC_PLACEMENTS; i++)
        if (set->items[i].kind == kind) return &set->items[i];
    return NULL;
}

enum zarc_result zarc_placement_declare(struct zarc_placement_set *set,
    const char *source, uint32_t source_hash)
{
    if (set == NULL) return ZARC_INVALID;
    if (source == NULL || source[0] == '\0' ||
        strlen(source) >= ZARC_PLACEMENT_SOURCE_MAX) return ZARC_INVALID;
    if (source_hash == 0u) return ZARC_INVALID;
    memset(set, 0, sizeof(*set));
    copy_text(set->source, ZARC_PLACEMENT_SOURCE_MAX, source);
    set->source_hash = source_hash;
    set->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_placement_add(struct zarc_placement_set *set,
    const struct zarc_placement *placement)
{
    if (set == NULL || placement == NULL || !set->declared) return ZARC_INVALID;
    if (!valid_kind(placement->kind)) return ZARC_INVALID;
    if (placement->cpu_budget_us == 0u || placement->latency_budget_us == 0u)
        return ZARC_INVALID;
    /* A placement may not be admitted without its own authority. */
    if (!placement->authority_granted) { set->refusals++; return ZARC_DENIED; }
    /* Only a distributed placement can depend on a link. */
    if (placement->link_required && placement->kind != ZARC_PLACE_DISTRIBUTED) {
        set->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (find(set, placement->kind) != NULL) return ZARC_CONFLICT;
    if (set->count >= ZARC_PLACEMENTS) return ZARC_FULL;
    set->items[set->count] = *placement;
    set->count++;
    return ZARC_OK;
}

enum zarc_result zarc_placement_admit(struct zarc_placement_set *set)
{
    size_t i;
    if (set == NULL || !set->declared) return ZARC_INVALID;
    if (set->count == 0u) { set->refusals++; return ZARC_INVALID; }
    for (i = 0; i < set->count && i < ZARC_PLACEMENTS; i++) {
        if (set->items[i].kind != ZARC_PLACE_DISTRIBUTED) continue;
        /* A distributed placement without its link contract is not admitted. */
        if (!set->items[i].link_required) { set->refusals++; return ZARC_INCOMPATIBLE; }
    }
    set->admitted = true;
    return ZARC_OK;
}

enum zarc_result zarc_placement_compare(const struct zarc_placement_set *set,
    enum zarc_placement_kind kind, int32_t expected, int32_t observed,
    uint32_t tolerance, bool *matches)
{
    int64_t delta;
    if (set == NULL || matches == NULL || !set->admitted) return ZARC_INVALID;
    if (!valid_kind(kind)) return ZARC_INVALID;
    if (find_const(set, kind) == NULL) return ZARC_UNAVAILABLE;
    delta = (int64_t)observed - (int64_t)expected;
    if (delta < 0) delta = -delta;
    /* Typed outputs have to agree within the predeclared tolerance. */
    *matches = (uint64_t)delta <= (uint64_t)tolerance;
    return ZARC_OK;
}

enum zarc_result zarc_placement_link(struct zarc_placement_set *set,
    enum zarc_placement_kind kind, bool up)
{
    struct zarc_placement *placement;
    if (set == NULL || !set->admitted) return ZARC_INVALID;
    if (kind != ZARC_PLACE_DISTRIBUTED) return ZARC_INVALID;
    placement = find(set, kind);
    if (placement == NULL) return ZARC_UNAVAILABLE;
    placement->link_up = up;
    return ZARC_OK;
}

bool zarc_placement_operational(const struct zarc_placement_set *set,
    enum zarc_placement_kind kind)
{
    const struct zarc_placement *placement;
    if (set == NULL || !set->admitted) return false;
    placement = find_const(set, kind);
    if (placement == NULL) return false;
    /* Only the distributed placement depends on the link; a link loss does
     * not degrade the stand-alone or local placement. */
    if (placement->kind != ZARC_PLACE_DISTRIBUTED) return true;
    return placement->link_up;
}
