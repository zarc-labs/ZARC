/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/contract_semantics.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static struct zarc_operation op(uint16_t id, uint32_t version,
    enum zarc_value_kind kind, enum zarc_unit unit, enum zarc_effect effect,
    enum zarc_delivery delivery, bool mandatory)
{
    struct zarc_operation value;
    memset(&value, 0, sizeof(value));
    value.id = id;
    value.version = version;
    value.kind = kind;
    value.unit = unit;
    value.effect = effect;
    value.delivery = delivery;
    value.role_mask = 0x3u;
    value.min = 0;
    value.max = 100;
    value.response_ms = 20u;
    value.validity_ms = 50u;
    value.initial_valid = false;
    value.mandatory = mandatory;
    return value;
}

static void test_declaration(void)
{
    struct zarc_contract contract;
    struct zarc_operation value;
    memset(&contract, 0, sizeof(contract));

    CHECK(zarc_contract_declare(NULL, "c", 1u) == ZARC_INVALID);
    CHECK(zarc_contract_declare(&contract, "", 1u) == ZARC_INVALID);
    CHECK(zarc_contract_declare(&contract, "c", 0u) == ZARC_INVALID);
    CHECK(zarc_contract_declare(&contract, "cabin", 4u) == ZARC_OK);
    CHECK(contract.declared == true);
    CHECK(strcmp(contract.name, "cabin") == 0);

    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    /* Every mandatory field is enforced. */
    value.id = 0u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.min = 10;
    value.max = 5;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.response_ms = 0u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.validity_ms = 0u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.role_mask = 0u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.role_mask = 0x10u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    /* A boolean is not a percentage and a number is not unitless by default. */
    value = op(1u, 4u, ZARC_VALUE_BOOL, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_BOOL, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_NONE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INVALID);

    /* An operation generated for another contract version does not belong. */
    value = op(1u, 3u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_INCOMPATIBLE);
    value = op(1u, 4u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_CONFLICT);
    CHECK(contract.refusals == 1u);
}

static void test_admission(void)
{
    struct zarc_contract contract;
    struct zarc_operation value;
    struct zarc_operation_result result;
    memset(&contract, 0, sizeof(contract));
    memset(&result, 0, sizeof(result));
    CHECK(zarc_contract_declare(&contract, "cabin", 2u) == ZARC_OK);
    value = op(1u, 2u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    value.role_mask = 0x2u;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);
    value = op(2u, 2u, ZARC_VALUE_INT, ZARC_UNIT_MILLIMETRE, ZARC_EFFECT_ACTUATE,
        ZARC_DELIVERY_COALESCED, false);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);

    result.delivered = 99u;
    result.valid = true;
    CHECK(zarc_contract_admit(&contract, 9u, 2u, 0u, ZARC_UNIT_PERCENT, 10, true,
        &result) == ZARC_UNAVAILABLE);
    CHECK(result.delivered == 99u);
    CHECK(zarc_contract_admit(&contract, 1u, 1u, 1u, ZARC_UNIT_PERCENT, 10, true,
        &result) == ZARC_INCOMPATIBLE);
    CHECK(zarc_contract_admit(&contract, 1u, 2u, 0u, ZARC_UNIT_PERCENT, 10, true,
        &result) == ZARC_DENIED);
    CHECK(zarc_contract_admit(&contract, 1u, 2u, 1u, ZARC_UNIT_MILLIMETRE, 10,
        true, &result) == ZARC_INCOMPATIBLE);
    CHECK(result.delivered == 99u);

    /* A mandatory value that is unknown is rejected, never defaulted. */
    CHECK(zarc_contract_admit(&contract, 1u, 2u, 1u, ZARC_UNIT_PERCENT, 0, false,
        &result) == ZARC_INVALID);
    CHECK(contract.refusals == 1u);
    CHECK(zarc_contract_admit(&contract, 1u, 2u, 1u, ZARC_UNIT_PERCENT, 101, true,
        &result) == ZARC_INVALID);
    CHECK(zarc_contract_admit(&contract, 1u, 2u, 1u, ZARC_UNIT_PERCENT, -1, true,
        &result) == ZARC_INVALID);
    CHECK(contract.refusals == 3u);

    CHECK(zarc_contract_admit(&contract, 1u, 2u, 1u, ZARC_UNIT_PERCENT, 40, true,
        &result) == ZARC_OK);
    CHECK(result.effect == ZARC_EFFECT_OBSERVE);
    CHECK(result.response_ms == 20u);
    CHECK(result.delivered == 1u);
    CHECK(result.valid == true);

    /* An optional unknown value is admitted as explicitly invalid. */
    CHECK(zarc_contract_admit(&contract, 2u, 2u, 0u, ZARC_UNIT_MILLIMETRE, 0,
        false, &result) == ZARC_OK);
    CHECK(result.valid == false);
    CHECK(result.delivered == 0u);
    CHECK(result.effect == ZARC_EFFECT_ACTUATE);
}

static void test_initial_and_delivery(void)
{
    struct zarc_contract contract;
    struct zarc_operation value;
    uint32_t delivered = 99u;
    bool valid = true;
    memset(&contract, 0, sizeof(contract));
    CHECK(zarc_contract_declare(&contract, "ports", 1u) == ZARC_OK);
    value = op(1u, 1u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);
    value = op(2u, 1u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_COALESCED, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);
    value = op(3u, 1u, ZARC_VALUE_INT, ZARC_UNIT_CELSIUS, ZARC_EFFECT_OBSERVE,
        ZARC_DELIVERY_RETAINED, true);
    value.initial_valid = true;
    CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);

    /* A port is not healthy by default before its first sample. */
    CHECK(zarc_contract_initial(&contract, 1u, &valid) == ZARC_OK);
    CHECK(valid == false);
    CHECK(zarc_contract_initial(&contract, 3u, &valid) == ZARC_OK);
    CHECK(valid == true);
    CHECK(zarc_contract_initial(&contract, 7u, &valid) == ZARC_UNAVAILABLE);

    /* Event delivery keeps every sample; coalesced and retained present one. */
    CHECK(zarc_contract_deliver(&contract, 1u, 1000u, 1010u, 3u, &delivered,
        &valid) == ZARC_OK);
    CHECK(delivered == 3u);
    CHECK(zarc_contract_deliver(&contract, 2u, 1000u, 1010u, 3u, &delivered,
        &valid) == ZARC_OK);
    CHECK(delivered == 1u);
    CHECK(zarc_contract_deliver(&contract, 3u, 1000u, 1010u, 0u, &delivered,
        &valid) == ZARC_OK);
    CHECK(delivered == 0u);

    /* Past its declared lifetime the sample is not valid. */
    delivered = 7u;
    CHECK(zarc_contract_deliver(&contract, 1u, 1000u, 1051u, 1u, &delivered,
        &valid) == ZARC_EXPIRED);
    CHECK(valid == false);
    CHECK(delivered == 0u);
    CHECK(zarc_contract_deliver(&contract, 1u, 1000u, 1050u, 1u, &delivered,
        &valid) == ZARC_OK);
    CHECK(zarc_contract_deliver(&contract, 9u, 1000u, 1005u, 1u, &delivered,
        &valid) == ZARC_UNAVAILABLE);
}

static void test_capacity(void)
{
    struct zarc_contract contract;
    struct zarc_operation value;
    uint16_t i;
    memset(&contract, 0, sizeof(contract));
    CHECK(zarc_contract_declare(&contract, "full", 1u) == ZARC_OK);
    for (i = 1u; i <= ZARC_CONTRACT_OPS; i++) {
        value = op(i, 1u, ZARC_VALUE_INT, ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE,
            ZARC_DELIVERY_EVENT, true);
        CHECK(zarc_contract_add(&contract, &value) == ZARC_OK);
    }
    value = op((uint16_t)(ZARC_CONTRACT_OPS + 1u), 1u, ZARC_VALUE_INT,
        ZARC_UNIT_PERCENT, ZARC_EFFECT_OBSERVE, ZARC_DELIVERY_EVENT, true);
    CHECK(zarc_contract_add(&contract, &value) == ZARC_FULL);
    CHECK(contract.count == ZARC_CONTRACT_OPS);
}

int main(void)
{
    test_declaration();
    test_admission();
    test_initial_and_delivery();
    test_capacity();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-CONTRACT-SEMANTICS PASS\n");
    return 0;
}
