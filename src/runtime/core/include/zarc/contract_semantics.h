/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_CONTRACT_SEMANTICS_H
#define ZARC_CONTRACT_SEMANTICS_H

#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate versioned operation contract and typed port semantics
 * (ZARC-CON-001, ZARC-CON-004, ZARC-SYS-017).
 *
 * Every external operation declares its value kind, unit, authorized role,
 * valid bounds, response budget and physical effect in one versioned contract.
 * A mandatory value that is unknown is rejected, never defaulted. Delivery
 * semantics (event, coalesced, retained), sample lifetime and initial validity
 * are part of the port contract, not of any transport. No I/O. */

#define ZARC_CONTRACT_NAME_MAX 24u
#define ZARC_CONTRACT_OPS 6u
#define ZARC_ROLES 4u

enum zarc_value_kind {
    ZARC_VALUE_ENUM = 0,
    ZARC_VALUE_INT,
    ZARC_VALUE_BOOL
};

enum zarc_unit {
    ZARC_UNIT_NONE = 0,
    ZARC_UNIT_BOOL,
    ZARC_UNIT_PERCENT,
    ZARC_UNIT_MILLIMETRE,
    ZARC_UNIT_MILLIAMPERE,
    ZARC_UNIT_CELSIUS
};

enum zarc_effect {
    ZARC_EFFECT_NONE = 0,
    ZARC_EFFECT_OBSERVE,
    ZARC_EFFECT_ACTUATE
};

enum zarc_delivery {
    ZARC_DELIVERY_EVENT = 0,
    ZARC_DELIVERY_COALESCED,
    ZARC_DELIVERY_RETAINED
};

struct zarc_operation {
    uint16_t id;
    uint32_t version;
    enum zarc_value_kind kind;
    enum zarc_unit unit;
    enum zarc_effect effect;
    enum zarc_delivery delivery;
    uint32_t role_mask;
    int32_t min;
    int32_t max;
    uint32_t response_ms;
    uint32_t validity_ms;
    bool initial_valid;
    bool mandatory;
};

struct zarc_contract {
    char name[ZARC_CONTRACT_NAME_MAX];
    uint32_t version;
    struct zarc_operation ops[ZARC_CONTRACT_OPS];
    uint8_t count;
    uint32_t refusals;
    bool declared;
};

/* What an admitted operation returns to the caller: the effect it is allowed
 * to have, its response budget and how many delivered values result. */
struct zarc_operation_result {
    enum zarc_effect effect;
    uint32_t response_ms;
    uint32_t delivered;
    bool valid;
};

/* A contract carries a name and a non-zero version; operations belong to it. */
enum zarc_result zarc_contract_declare(struct zarc_contract *contract,
    const char *name, uint32_t version);
/* Mandatory fields are enforced: identifier, bounds, response and validity
 * budgets, an authorized role, a unit consistent with the value kind, and an
 * operation version equal to the contract version. */
enum zarc_result zarc_contract_add(struct zarc_contract *contract,
    const struct zarc_operation *operation);
/* Admits one value against the declared operation. Calls that do not meet the
 * contract leave the result untouched and return a specific refusal:
 * an unknown mandatory value is ZARC_INVALID, an unauthorized role is
 * ZARC_DENIED, and a mismatched version or unit is ZARC_INCOMPATIBLE. */
enum zarc_result zarc_contract_admit(struct zarc_contract *contract,
    uint16_t id, uint32_t version, uint8_t role, enum zarc_unit unit,
    int32_t value, bool known, struct zarc_operation_result *result);
/* Applies the declared delivery and lifetime to a burst of produced samples.
 * Coalesced and retained ports deliver one value; event ports deliver all.
 * A sample older than its validity is expired and reported invalid. */
enum zarc_result zarc_contract_deliver(const struct zarc_contract *contract,
    uint16_t id, uint32_t produced_ms, uint32_t now_ms, uint32_t events,
    uint32_t *delivered, bool *valid);
/* Initial validity of a port before its first sample is read. */
enum zarc_result zarc_contract_initial(const struct zarc_contract *contract,
    uint16_t id, bool *valid);
#ifdef __cplusplus
}
#endif
#endif
