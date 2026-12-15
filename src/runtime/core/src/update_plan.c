/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/update_plan.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static int version_cmp(struct zarc_update_version a, struct zarc_update_version b)
{
    if (a.major != b.major) return a.major < b.major ? -1 : 1;
    if (a.minor != b.minor) return a.minor < b.minor ? -1 : 1;
    if (a.patch != b.patch) return a.patch < b.patch ? -1 : 1;
    return 0;
}

enum zarc_result zarc_plan_init(struct zarc_plan *plan,
    struct zarc_update_version min_compatibility, struct zarc_update_version max_compatibility)
{
    if (plan == NULL) return ZARC_INVALID;
    if (version_cmp(min_compatibility, max_compatibility) > 0) return ZARC_INVALID;
    memset(plan, 0, sizeof(*plan));
    plan->min_compatibility = min_compatibility;
    plan->max_compatibility = max_compatibility;
    return ZARC_OK;
}

enum zarc_result zarc_plan_add(struct zarc_plan *plan, const char *id, uint32_t order,
    uint32_t depends, bool online, struct zarc_update_version from,
    struct zarc_update_version to)
{
    size_t i;
    struct zarc_plan_node *node;
    if (plan == NULL || !named(id) || strlen(id) >= ZARC_UPDATE_ID_MAX) return ZARC_INVALID;
    if (plan->begun) return ZARC_CONFLICT;
    if (plan->count >= ZARC_PLAN_MAX_NODES) return ZARC_FULL;
    if (version_cmp(to, plan->min_compatibility) < 0 ||
        version_cmp(to, plan->max_compatibility) > 0) return ZARC_INCOMPATIBLE;
    for (i = 0; i < plan->count; i++) {
        if (strcmp(plan->nodes[i].id, id) == 0) return ZARC_CONFLICT;
    }
    for (i = 0; i < plan->count; i++) {
        if ((depends & (1u << i)) == 0u) continue;
        if (plan->nodes[i].order >= order) return ZARC_INVALID;
    }
    if ((depends >> plan->count) != 0u) return ZARC_INVALID;
    node = &plan->nodes[plan->count];
    memset(node, 0, sizeof(*node));
    copy_text(node->id, ZARC_UPDATE_ID_MAX, id);
    node->order = order;
    node->depends = depends;
    node->online = online;
    node->from = from;
    node->to = to;
    node->state = ZARC_PLAN_PENDING;
    plan->count++;
    return ZARC_OK;
}

enum zarc_result zarc_plan_begin(struct zarc_plan *plan)
{
    size_t i;
    bool root = false;
    if (plan == NULL) return ZARC_INVALID;
    if (plan->begun) return ZARC_CONFLICT;
    if (plan->count == 0u) return ZARC_INVALID;
    for (i = 0; i < plan->count; i++)
        if (plan->nodes[i].depends == 0u) root = true;
    if (!root) return ZARC_INVALID;
    plan->begun = true;
    return ZARC_OK;
}

static bool resolved(enum zarc_plan_state state)
{
    return state == ZARC_PLAN_ACTIVE || state == ZARC_PLAN_SKIPPED || state == ZARC_PLAN_FAILED;
}

enum zarc_result zarc_plan_next(struct zarc_plan *plan, size_t *index)
{
    size_t i;
    bool progress = true;
    if (plan == NULL || index == NULL) return ZARC_INVALID;
    if (!plan->begun) return ZARC_CONFLICT;
    /* Settle offline and dependency outcomes first so a pass is deterministic. */
    while (progress) {
        progress = false;
        for (i = 0; i < plan->count; i++) {
            struct zarc_plan_node *node = &plan->nodes[i];
            uint32_t j;
            bool blocked = false, dead = false;
            if (node->state != ZARC_PLAN_PENDING) continue;
            if (!node->online) {
                node->state = ZARC_PLAN_SKIPPED;
                copy_text(node->disposition, ZARC_UPDATE_ID_MAX, "offline");
                plan->skips++;
                progress = true;
                continue;
            }
            for (j = 0; j < plan->count; j++) {
                if ((node->depends & (1u << j)) == 0u) continue;
                if (!resolved(plan->nodes[j].state)) blocked = true;
                if (plan->nodes[j].state == ZARC_PLAN_SKIPPED ||
                    plan->nodes[j].state == ZARC_PLAN_FAILED) dead = true;
            }
            if (dead) {
                node->state = ZARC_PLAN_FAILED;
                copy_text(node->disposition, ZARC_UPDATE_ID_MAX, "dependency-unavailable");
                plan->failures++;
                progress = true;
            } else if (!blocked) {
                node->state = ZARC_PLAN_READY;
                *index = i;
                return ZARC_OK;
            }
        }
    }
    for (i = 0; i < plan->count; i++)
        if (plan->nodes[i].state == ZARC_PLAN_READY) { *index = i; return ZARC_OK; }
    return ZARC_UNAVAILABLE;
}

enum zarc_result zarc_plan_complete(struct zarc_plan *plan, size_t index, bool healthy,
    const char *reason)
{
    struct zarc_plan_node *node;
    if (plan == NULL || index >= plan->count) return ZARC_INVALID;
    node = &plan->nodes[index];
    if (node->state != ZARC_PLAN_READY) return ZARC_CONFLICT;
    if (!healthy && !named(reason)) return ZARC_INVALID;
    if (healthy) {
        node->state = ZARC_PLAN_ACTIVE;
        node->disposition[0] = '\0';
        plan->activations++;
        return ZARC_OK;
    }
    node->state = ZARC_PLAN_FAILED;
    copy_text(node->disposition, ZARC_UPDATE_ID_MAX, reason);
    plan->failures++;
    return ZARC_UNAVAILABLE;
}

size_t zarc_plan_remaining(const struct zarc_plan *plan)
{
    size_t i, remaining = 0;
    if (plan == NULL) return 0;
    for (i = 0; i < plan->count; i++)
        if (plan->nodes[i].state == ZARC_PLAN_PENDING ||
            plan->nodes[i].state == ZARC_PLAN_READY) remaining++;
    return remaining;
}
