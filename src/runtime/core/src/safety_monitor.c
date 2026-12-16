/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/safety_monitor.h"

#include <string.h>

static void copy_name(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text)
{
    return text != NULL && text[0] != '\0';
}

enum zarc_result zarc_safety_init(struct zarc_safety *safety,
    const struct zarc_safety_config *config)
{
    uint32_t masks;
    if (safety == NULL || config == NULL) return ZARC_INVALID;
    masks = config->silicon_allocated | config->monitors_allocated | config->axes_allocated;
    if (!named(config->approval_ref) || config->reaction_budget_us == 0u || masks == 0u)
        return ZARC_INVALID;
    if ((config->silicon_allocated & ~((1u << ZARC_SILICON_COUNT) - 1u)) != 0u ||
        (config->monitors_allocated & ~((1u << ZARC_MONITOR_COUNT) - 1u)) != 0u ||
        (config->axes_allocated & ~((1u << ZARC_AXIS_COUNT) - 1u)) != 0u)
        return ZARC_INVALID;
    /* Validate first, and retain a copy even if config aliases safety->config. */
    const struct zarc_safety_config admitted = *config;
    memset(safety, 0, sizeof(*safety));
    safety->config = admitted;
    for (int i = 0; i < ZARC_SILICON_COUNT; i++)
        safety->silicon[i] = ZARC_MECHANISM_UNALLOCATED;
    for (int i = 0; i < ZARC_SILICON_COUNT; i++)
        if ((admitted.silicon_allocated & (1u << i)) != 0u)
            safety->silicon[i] = ZARC_MECHANISM_INIT_PENDING;
    safety->configured = true;
    return ZARC_OK;
}

bool zarc_safety_allocated(const struct zarc_safety *safety, enum zarc_silicon kind)
{
    if (safety == NULL || !safety->configured) return false;
    if (kind < 0 || kind >= ZARC_SILICON_COUNT) return false;
    return (safety->config.silicon_allocated & (1u << kind)) != 0u;
}

enum zarc_result zarc_silicon_report(struct zarc_safety *safety,
    enum zarc_silicon kind, enum zarc_mechanism_state state, const char *provider,
    bool validity_reported, bool vendor_approved)
{
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (kind < 0 || kind >= ZARC_SILICON_COUNT) return ZARC_INVALID;
    if (!zarc_safety_allocated(safety, kind)) { safety->refusals++; return ZARC_DENIED; }
    if (state <= ZARC_MECHANISM_UNALLOCATED || state > ZARC_MECHANISM_FAILED)
        { safety->refusals++; return ZARC_INVALID; }
    if (!named(provider)) { safety->refusals++; return ZARC_INVALID; }
    if (!vendor_approved) { safety->refusals++; return ZARC_DENIED; }
    if (!validity_reported) { safety->refusals++; return ZARC_UNAVAILABLE; }
    safety->silicon[kind] = state;
    safety->silicon_validity[kind] = true;
    copy_name(safety->silicon_provider[kind], ZARC_SAFETY_NAME_MAX, provider);
    safety->reports++;
    return ZARC_OK;
}

bool zarc_silicon_ready(const struct zarc_safety *safety)
{
    if (safety == NULL || !safety->configured) return false;
    if (safety->config.silicon_allocated == 0u) return false;
    for (int i = 0; i < ZARC_SILICON_COUNT; i++) {
        if ((safety->config.silicon_allocated & (1u << i)) == 0u) continue;
        if (safety->silicon[i] != ZARC_MECHANISM_READY || !safety->silicon_validity[i])
            return false;
    }
    return true;
}

enum zarc_result zarc_safety_escalate(struct zarc_safety *safety,
    enum zarc_silicon kind, uint32_t severity, enum zarc_safety_action *action)
{
    enum zarc_safety_action chosen;
    if (safety == NULL || action == NULL || !safety->configured) return ZARC_INVALID;
    if (kind < 0 || kind >= ZARC_SILICON_COUNT) return ZARC_INVALID;
    if (!zarc_safety_allocated(safety, kind)) { safety->refusals++; return ZARC_DENIED; }
    if (severity == 0u) { *action = ZARC_SAFETY_NONE; return ZARC_OK; }
    if (safety->silicon[kind] == ZARC_MECHANISM_FAILED || severity >= 2u)
        chosen = ZARC_SAFETY_RESET;
    else
        chosen = ZARC_SAFETY_DEGRADE;
    if ((safety->config.escalations & (1u << chosen)) == 0u)
        { safety->refusals++; return ZARC_DENIED; }
    *action = chosen;
    safety->escalations++;
    return ZARC_OK;
}

enum zarc_result zarc_monitor_report(struct zarc_safety *safety,
    enum zarc_monitor monitor, bool valid, const char *owner,
    bool preserves_independent_protection)
{
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (monitor < 0 || monitor >= ZARC_MONITOR_COUNT) return ZARC_INVALID;
    if ((safety->config.monitors_allocated & (1u << monitor)) == 0u)
        { safety->refusals++; return ZARC_DENIED; }
    if (!named(owner)) { safety->refusals++; return ZARC_INVALID; }
    if (!preserves_independent_protection) { safety->refusals++; return ZARC_DENIED; }
    safety->monitor_valid[monitor] = valid;
    safety->monitor_independent[monitor] = true;
    copy_name(safety->monitor_owner[monitor], ZARC_SAFETY_NAME_MAX, owner);
    safety->reports++;
    return ZARC_OK;
}

bool zarc_monitor_valid(const struct zarc_safety *safety, enum zarc_monitor monitor)
{
    if (safety == NULL || !safety->configured) return false;
    if (monitor < 0 || monitor >= ZARC_MONITOR_COUNT) return false;
    if ((safety->config.monitors_allocated & (1u << monitor)) == 0u) return false;
    return safety->monitor_valid[monitor] && safety->monitor_independent[monitor];
}

enum zarc_result zarc_interference_declare(struct zarc_safety *safety,
    enum zarc_interference_axis axis, const char *evidence_ref)
{
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (axis < 0 || axis >= ZARC_AXIS_COUNT) return ZARC_INVALID;
    if ((safety->config.axes_allocated & (1u << axis)) == 0u)
        { safety->refusals++; return ZARC_DENIED; }
    if (!named(evidence_ref)) { safety->refusals++; return ZARC_INVALID; }
    copy_name(safety->axis_evidence[axis], ZARC_SAFETY_NAME_MAX, evidence_ref);
    safety->axes_with_evidence |= 1u << axis;
    return ZARC_OK;
}

enum zarc_result zarc_interference_accept(const struct zarc_safety *safety,
    uint32_t *missing_axes)
{
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (missing_axes != NULL)
        *missing_axes = safety->config.axes_allocated & ~safety->axes_with_evidence;
    if (safety->config.axes_allocated == 0u) return ZARC_INVALID;
    if ((safety->config.axes_allocated & safety->axes_with_evidence) !=
        safety->config.axes_allocated) return ZARC_DENIED;
    return ZARC_OK;
}

enum zarc_result zarc_safety_comm_model(struct zarc_safety *safety,
    uint32_t fault_model_mask, uint32_t residual_error_ppm,
    const char *assumption_ref)
{
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (fault_model_mask == 0u || !named(assumption_ref))
        { safety->refusals++; return ZARC_INVALID; }
    copy_name(safety->comm_assumption, ZARC_SAFETY_ASSUMPTION_MAX, assumption_ref);
    safety->comm_fault_model_mask = fault_model_mask;
    safety->comm_residual_ppm = residual_error_ppm;
    safety->comm_model_recorded = true;
    return ZARC_OK;
}

enum zarc_result zarc_fault_reaction(struct zarc_safety *safety,
    enum zarc_fault_mode mode, uint32_t detection_us, uint32_t response_us,
    uint32_t *elapsed_us, bool *within_budget)
{
    uint64_t elapsed, budget;
    if (safety == NULL || !safety->configured) return ZARC_INVALID;
    if (mode != ZARC_FAULT_NORMAL && mode != ZARC_FAULT_DEGRADED && mode != ZARC_FAULT_RESET)
        return ZARC_INVALID;
    elapsed = (uint64_t)detection_us + (uint64_t)response_us;
    budget = (uint64_t)safety->config.reaction_budget_us;
    if (mode == ZARC_FAULT_RESET) budget += (uint64_t)safety->config.reset_allowance_us;
    /* Saturate only the public report, never the budget comparison. */
    if (elapsed_us != NULL)
        *elapsed_us = elapsed > UINT32_MAX ? UINT32_MAX : (uint32_t)elapsed;
    if (within_budget != NULL) *within_budget = elapsed <= budget;
    if (elapsed > budget) { safety->budget_misses++; return ZARC_EXPIRED; }
    return ZARC_OK;
}
