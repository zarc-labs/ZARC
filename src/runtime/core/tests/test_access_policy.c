/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/access_policy.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define OP_ALL ((1u << ZARC_OP_READ_OBSERVATION) | (1u << ZARC_OP_WRITE_CONFIGURATION) | \
    (1u << ZARC_OP_CREDENTIAL))

static void test_registration(void)
{
    struct zarc_access_policy policy;
    uint32_t mask = 0xFFFFFFFFu;
    memset(&policy, 0, sizeof(policy));
    CHECK(zarc_access_object_add(&policy, 1u, "vin-snapshot", "personal", ZARC_SCOPE_OWN)
        == ZARC_OK);
    CHECK(zarc_access_object_add(&policy, 1u, "duplicate", "public", ZARC_SCOPE_OWN)
        == ZARC_CONFLICT);
    CHECK(zarc_access_object_add(&policy, 2u, "", "public", ZARC_SCOPE_OWN) == ZARC_INVALID);
    CHECK(zarc_access_object_add(&policy, 2u, "fleet-health", "", ZARC_SCOPE_FLEET)
        == ZARC_INVALID);
    CHECK(zarc_access_object_add(&policy, 2u, "fleet-health", "confidential", ZARC_SCOPE_FLEET)
        == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 7u, 99u, OP_ALL, ZARC_SCOPE_FLEET) == ZARC_INVALID);
    CHECK(zarc_access_grant_add(&policy, 7u, 1u, 0u, ZARC_SCOPE_OWN) == ZARC_INVALID);
    CHECK(zarc_access_complete(&policy, &mask) == ZARC_DENIED);
    CHECK((mask & 0x3u) == 0x3u);

    CHECK(zarc_access_grant_add(&policy, 7u, 1u, 1u << ZARC_OP_READ_OBSERVATION,
        ZARC_SCOPE_OWN) == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 7u, 2u, 1u << ZARC_OP_READ_OBSERVATION,
        ZARC_SCOPE_FLEET) == ZARC_OK);
    CHECK(zarc_access_complete(&policy, &mask) == ZARC_OK);
    CHECK(mask == 0u);
}

static void test_scope_and_refusal(void)
{
    struct zarc_access_policy policy;
    bool disclose = true;
    memset(&policy, 0, sizeof(policy));
    CHECK(zarc_access_object_add(&policy, 1u, "vin-snapshot", "personal", ZARC_SCOPE_OWN)
        == ZARC_OK);
    CHECK(zarc_access_object_add(&policy, 2u, "fleet-health", "confidential", ZARC_SCOPE_FLEET)
        == ZARC_OK);
    CHECK(zarc_access_object_add(&policy, 3u, "partner-report", "restricted",
        ZARC_SCOPE_CROSS_CUSTOMER) == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 7u, 1u, OP_ALL, ZARC_SCOPE_OWN) == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 7u, 2u, OP_ALL, ZARC_SCOPE_FLEET) == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 8u, 3u, OP_ALL, ZARC_SCOPE_FLEET) == ZARC_OK);

    CHECK(zarc_access_check(&policy, 7u, 1u, ZARC_OP_READ_OBSERVATION, ZARC_SCOPE_OWN,
        &disclose) == ZARC_OK);
    CHECK(disclose);

    /* An own-scope caller cannot reach a fleet object even with a fleet grant. */
    disclose = true;
    CHECK(zarc_access_check(&policy, 7u, 2u, ZARC_OP_READ_OBSERVATION, ZARC_SCOPE_OWN,
        &disclose) == ZARC_DENIED);
    CHECK(!disclose);

    /* A fleet grant cannot reach a cross-customer object. */
    disclose = true;
    CHECK(zarc_access_check(&policy, 8u, 3u, ZARC_OP_READ_OBSERVATION, ZARC_SCOPE_FLEET,
        &disclose) == ZARC_DENIED);
    CHECK(!disclose);

    /* Unauthorized role and unknown operation. */
    CHECK(zarc_access_check(&policy, 9u, 1u, ZARC_OP_READ_OBSERVATION, ZARC_SCOPE_FLEET,
        &disclose) == ZARC_DENIED);
    CHECK(zarc_access_check(&policy, 7u, 1u, (enum zarc_access_operation)9, ZARC_SCOPE_FLEET,
        &disclose) == ZARC_INVALID);
    /* Unknown object reports unavailable, not content. */
    CHECK(zarc_access_check(&policy, 7u, 42u, ZARC_OP_READ_OBSERVATION, ZARC_SCOPE_FLEET,
        &disclose) == ZARC_UNAVAILABLE);
    CHECK(!disclose);
    CHECK(policy.denials >= 3u);
}

static void test_authorized_intents(void)
{
    struct zarc_access_policy policy;
    bool permitted = true;
    memset(&policy, 0, sizeof(policy));
    CHECK(zarc_access_object_add(&policy, 1u, "vin-snapshot", "personal", ZARC_SCOPE_OWN)
        == ZARC_OK);
    CHECK(zarc_access_grant_add(&policy, 7u, 1u, 1u << ZARC_OP_WRITE_CONFIGURATION,
        ZARC_SCOPE_OWN) == ZARC_OK);
    CHECK(zarc_access_authorize(&policy, 7u, 1u, ZARC_OP_WRITE_CONFIGURATION, ZARC_SCOPE_OWN,
        false, &permitted) == ZARC_DENIED);
    CHECK(!permitted);
    CHECK(zarc_access_authorize(&policy, 7u, 1u, ZARC_OP_WRITE_CONFIGURATION, ZARC_SCOPE_OWN,
        true, &permitted) == ZARC_OK);
    CHECK(permitted);
    /* A granted operation outside the intent set is still refused. */
    permitted = true;
    CHECK(zarc_access_authorize(&policy, 7u, 1u, ZARC_OP_CREDENTIAL, ZARC_SCOPE_OWN,
        true, &permitted) == ZARC_DENIED);
    CHECK(!permitted);
}

static void test_data_minimization(void)
{
    struct zarc_data_policy policy;
    struct zarc_data_record record;
    memset(&policy, 0, sizeof(policy));
    policy.max_retention_ms = 1000u;
    policy.deletion_available = false;
    CHECK(zarc_data_declare_purpose(&policy, "diagnostic-support") == ZARC_OK);
    CHECK(zarc_data_declare_purpose(&policy, "") == ZARC_INVALID);

    memset(&record, 0, sizeof(record));
    strcpy(record.owner, "custodian-1");
    strcpy(record.purpose, "diagnostic-support");
    record.created_ms = 500u;
    record.retention_ms = 900u;
    CHECK(zarc_data_admit(&policy, &record) == ZARC_OK);

    strcpy(record.purpose, "marketing");
    CHECK(zarc_data_admit(&policy, &record) == ZARC_DENIED);
    strcpy(record.purpose, "diagnostic-support");
    record.retention_ms = 0u;
    CHECK(zarc_data_admit(&policy, &record) == ZARC_DENIED);
    record.retention_ms = 2000u;
    CHECK(zarc_data_admit(&policy, &record) == ZARC_DENIED);
    record.retention_ms = 900u;
    record.owner[0] = '\0';
    CHECK(zarc_data_admit(&policy, &record) == ZARC_DENIED);
    strcpy(record.owner, "custodian-1");
    CHECK(policy.refused == 4u);

    CHECK(!zarc_data_expired(&record, 1000u));
    CHECK(zarc_data_expired(&record, 1401u));
    CHECK(zarc_data_dispose(&policy, &record, 1000u) == ZARC_CONFLICT);
    CHECK(zarc_data_dispose(&policy, &record, 1401u) == ZARC_OK);
    CHECK(record.state == ZARC_DATA_ANONYMIZED);
    CHECK(record.owner[0] == '\0');
    CHECK(policy.disposed == 1u);

    policy.deletion_available = true;
    memset(&record, 0, sizeof(record));
    strcpy(record.owner, "custodian-2");
    strcpy(record.purpose, "diagnostic-support");
    record.retention_ms = 100u;
    CHECK(zarc_data_dispose(&policy, &record, 500u) == ZARC_OK);
    CHECK(record.state == ZARC_DATA_DELETED);
    CHECK(!zarc_data_expired(&record, 5000u));
}

int main(void)
{
    test_registration();
    test_scope_and_refusal();
    test_authorized_intents();
    test_data_minimization();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-ACCESS-POLICY PASS\n");
    return 0;
}
