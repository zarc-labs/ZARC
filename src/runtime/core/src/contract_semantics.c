/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/contract_semantics.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static const struct zarc_operation *lookup(const struct zarc_contract *contract,
    uint16_t id)
{
    size_t i;
    for (i = 0; i < contract->count && i < ZARC_CONTRACT_OPS; i++)
        if (contract->ops[i].id == id) return &contract->ops[i];
    return NULL;
}

enum zarc_result zarc_contract_declare(struct zarc_contract *contract,
    const char *name, uint32_t version)
{
    if (contract == NULL) return ZARC_INVALID;
    if (name == NULL || name[0] == '\0' || strlen(name) >= ZARC_CONTRACT_NAME_MAX)
        return ZARC_INVALID;
    if (version == 0u) return ZARC_INVALID;
    memset(contract, 0, sizeof(*contract));
    copy_text(contract->name, ZARC_CONTRACT_NAME_MAX, name);
    contract->version = version;
    contract->declared = true;
    return ZARC_OK;
}

enum zarc_result zarc_contract_add(struct zarc_contract *contract,
    const struct zarc_operation *operation)
{
    if (contract == NULL || operation == NULL || !contract->declared)
        return ZARC_INVALID;
    if (operation->id == 0u) return ZARC_INVALID;
    if (operation->min > operation->max) return ZARC_INVALID;
    if (operation->response_ms == 0u) return ZARC_INVALID;
    if (operation->validity_ms == 0u) return ZARC_INVALID;
    if (operation->role_mask == 0u ||
        (operation->role_mask >> ZARC_ROLES) != 0u) return ZARC_INVALID;
    /* The unit has to agree with the value kind: a boolean is not a
     * millimetre and a numeric value is not unitless by accident. */
    if (operation->kind == ZARC_VALUE_BOOL) {
        if (operation->unit != ZARC_UNIT_BOOL) return ZARC_INVALID;
        if (operation->min < 0 || operation->max > 1) return ZARC_INVALID;
    } else if (operation->unit == ZARC_UNIT_BOOL) {
        return ZARC_INVALID;
    }
    if (operation->effect == ZARC_EFFECT_NONE) return ZARC_INVALID;
    /* An operation generated for another contract version is a version
     * mismatch, not an operation of this contract. */
    if (operation->version != contract->version) {
        contract->refusals++;
        return ZARC_INCOMPATIBLE;
    }
    if (lookup(contract, operation->id) != NULL) return ZARC_CONFLICT;
    if (contract->count >= ZARC_CONTRACT_OPS) return ZARC_FULL;
    contract->ops[contract->count] = *operation;
    contract->count++;
    return ZARC_OK;
}

enum zarc_result zarc_contract_admit(struct zarc_contract *contract,
    uint16_t id, uint32_t version, uint8_t role, enum zarc_unit unit,
    int32_t value, bool known, struct zarc_operation_result *result)
{
    const struct zarc_operation *op;
    if (contract == NULL || result == NULL || !contract->declared)
        return ZARC_INVALID;
    op = lookup(contract, id);
    if (op == NULL) return ZARC_UNAVAILABLE;
    if (version != contract->version) return ZARC_INCOMPATIBLE;
    if (role >= ZARC_ROLES || (op->role_mask & (1u << role)) == 0u)
        return ZARC_DENIED;
    if (unit != op->unit) return ZARC_INCOMPATIBLE;
    /* A mandatory value that is unknown has no admissible default. */
    if (!known) {
        if (op->mandatory) {
            contract->refusals++;
            return ZARC_INVALID;
        }
        result->effect = op->effect;
        result->response_ms = op->response_ms;
        result->delivered = 0u;
        result->valid = false;
        return ZARC_OK;
    }
    if (value < op->min || value > op->max) {
        contract->refusals++;
        return ZARC_INVALID;
    }
    result->effect = op->effect;
    result->response_ms = op->response_ms;
    result->delivered = 1u;
    result->valid = true;
    return ZARC_OK;
}

enum zarc_result zarc_contract_deliver(const struct zarc_contract *contract,
    uint16_t id, uint32_t produced_ms, uint32_t now_ms, uint32_t events,
    uint32_t *delivered, bool *valid)
{
    const struct zarc_operation *op;
    if (contract == NULL || delivered == NULL || valid == NULL)
        return ZARC_INVALID;
    op = lookup(contract, id);
    if (op == NULL) return ZARC_UNAVAILABLE;
    *delivered = 0u;
    if (now_ms - produced_ms > op->validity_ms) {
        *valid = false;
        return ZARC_EXPIRED;
    }
    *valid = true;
    switch (op->delivery) {
    case ZARC_DELIVERY_EVENT:
        *delivered = events;
        break;
    case ZARC_DELIVERY_COALESCED:
    case ZARC_DELIVERY_RETAINED:
    default:
        /* A coalesced burst and a retained value each present one sample. */
        *delivered = events == 0u ? 0u : 1u;
        break;
    }
    return ZARC_OK;
}

enum zarc_result zarc_contract_initial(const struct zarc_contract *contract,
    uint16_t id, bool *valid)
{
    const struct zarc_operation *op;
    if (contract == NULL || valid == NULL) return ZARC_INVALID;
    op = lookup(contract, id);
    if (op == NULL) return ZARC_UNAVAILABLE;
    /* Initial validity is declared per port, so a port is never healthy by
     * default before its first sample. */
    *valid = op->initial_valid;
    return ZARC_OK;
}
