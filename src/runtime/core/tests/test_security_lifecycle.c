/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/security_lifecycle.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void digest_for(char c, char out[ZARC_SEC_DIGEST_MAX])
{
    static const char hex[] = "0123456789abcdef";
    size_t i;
    for (i = 0; i + 1u < ZARC_SEC_DIGEST_MAX; i++)
        out[i] = hex[((unsigned char)c + i) % 16u];
    out[ZARC_SEC_DIGEST_MAX - 1u] = '\0';
}

static struct zarc_identity_provider provider(uint32_t capabilities)
{
    struct zarc_identity_provider value;
    memset(&value, 0, sizeof(value));
    strcpy(value.name, "tpm-2.0");
    strcpy(value.owner, "platform-team");
    strcpy(value.region, "eu");
    value.capabilities = capabilities;
    return value;
}

static void test_provider_and_provisioning(void)
{
    struct zarc_security security;
    struct zarc_identity_provider value = provider(ZARC_CAP_HW_BACKED | ZARC_CAP_ATTESTATION);
    uint32_t epoch = 0u;

    value.owner[0] = '\0';
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_HW_BACKED, 500u) == ZARC_INVALID);
    value = provider(ZARC_CAP_HW_BACKED);
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_ATTESTATION, 500u) == ZARC_DENIED);
    value = provider(0x40u);
    CHECK(zarc_security_provider(&security, &value, 0u, 500u) == ZARC_INVALID);
    value = provider(ZARC_CAP_HW_BACKED | ZARC_CAP_ATTESTATION);
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_HW_BACKED, 0u) == ZARC_INVALID);
    CHECK(zarc_security_provider(&security, &value,
        ZARC_CAP_HW_BACKED | ZARC_CAP_ATTESTATION, 500u) == ZARC_OK);

    CHECK(zarc_security_provision(&security, "ecu-a", true) == ZARC_OK);
    CHECK(zarc_security_provision(&security, "ecu-a", true) == ZARC_CONFLICT);
    CHECK(zarc_security_provision(&security, "", true) == ZARC_INVALID);
    CHECK(security.credentials[0].hardware_backed);
    CHECK(strcmp(security.credentials[0].region, "eu") == 0);

    CHECK(zarc_security_rotate(&security, "missing", &epoch) == ZARC_UNAVAILABLE);
    CHECK(zarc_security_rotate(&security, "ecu-a", &epoch) == ZARC_OK);
    CHECK(epoch == 2u);
    CHECK(security.rotations == 1u);

    /* Capability the provider lacks refuses provisioning. */
    CHECK(zarc_security_provider(&security, &value, 0u, 500u) == ZARC_OK);
    struct zarc_identity_provider plain = provider(0u);
    CHECK(zarc_security_provider(&security, &plain, 0u, 500u) == ZARC_OK);
    CHECK(zarc_security_provision(&security, "ecu-b", true) == ZARC_DENIED);
    CHECK(zarc_security_provision(&security, "ecu-b", false) == ZARC_OK);
}

static void test_revocation_and_disposition(void)
{
    struct zarc_security security;
    struct zarc_identity_provider value = provider(ZARC_CAP_HW_BACKED | ZARC_CAP_REGIONAL_POLICY);
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_HW_BACKED, 500u) == ZARC_OK);
    CHECK(zarc_security_provision(&security, "ecu-a", true) == ZARC_OK);
    CHECK(zarc_security_provision(&security, "ecu-b", true) == ZARC_OK);

    CHECK(zarc_security_revoke(&security, "ecu-a") == ZARC_OK);
    CHECK(zarc_security_revoke(&security, "ecu-a") == ZARC_CONFLICT);
    CHECK(security.credentials[0].state == ZARC_CRED_REVOKED);
    CHECK(zarc_security_rotate(&security, "ecu-a", NULL) == ZARC_CONFLICT);

    /* A revoked identity cannot be re-provisioned under the same name. */
    CHECK(zarc_security_provision(&security, "ecu-a", true) == ZARC_CONFLICT);

    CHECK(zarc_security_replace(&security, "ecu-b", "ecu-c", false) == ZARC_DENIED);
    CHECK(strcmp(security.disposition, "revoked-no-transfer") == 0);
    CHECK(security.credentials[1].state == ZARC_CRED_REVOKED);

    CHECK(zarc_security_provision(&security, "ecu-d", true) == ZARC_OK);
    CHECK(zarc_security_replace(&security, "ecu-d", "ecu-e", true) == ZARC_OK);
    CHECK(strcmp(security.disposition, "transferred") == 0);
    CHECK(security.credentials[2].state == ZARC_CRED_REVOKED);
    CHECK(security.credential_count == 4u);

    CHECK(zarc_security_decommission(&security, false) == ZARC_DENIED);
    CHECK(zarc_security_decommission(&security, true) == ZARC_OK);
    CHECK(strcmp(security.disposition, "decommissioned,data-purged") == 0);
    CHECK(security.credentials[3].state == ZARC_CRED_REVOKED);
}

static void test_verified_boot(void)
{
    struct zarc_security security;
    struct zarc_identity_provider value = provider(ZARC_CAP_HW_BACKED);
    char approved[ZARC_SEC_DIGEST_MAX];
    char other[ZARC_SEC_DIGEST_MAX];
    digest_for('a', approved);
    digest_for('b', other);
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_HW_BACKED, 500u) == ZARC_OK);

    CHECK(zarc_security_approve_image(&security, "short") == ZARC_INVALID);
    CHECK(zarc_security_approve_image(&security, approved) == ZARC_OK);
    CHECK(zarc_security_boot_admit(&security, approved, false) == ZARC_DENIED);
    CHECK(zarc_security_boot_admit(&security, other, true) == ZARC_DENIED);
    CHECK(zarc_security_boot_admit(&security, approved, true) == ZARC_OK);
    CHECK(security.boot_admissions == 1u);
    CHECK(security.denials == 2u);
}

static void test_network_key_lifecycle(void)
{
    struct zarc_security security;
    struct zarc_identity_provider value = provider(ZARC_CAP_HW_BACKED | ZARC_CAP_ATTESTATION);
    CHECK(zarc_security_provider(&security, &value, ZARC_CAP_ATTESTATION, 500u) == ZARC_OK);

    CHECK(zarc_security_key_activate(&security, 1u, 2u, 100u, 0u, 200u) == ZARC_INVALID);
    CHECK(zarc_security_key_activate(&security, 1u, 2u, 100u, 1000u, 501u) == ZARC_DENIED);
    CHECK(zarc_security_key_activate(&security, 1u, 2u, 100u, 1000u, 200u) == ZARC_OK);
    CHECK(zarc_security_key_available(&security, 1050u));
    CHECK(strcmp(security.key.provider, "tpm-2.0") == 0);

    /* A regressing epoch cannot be activated while the key is in service. */
    CHECK(zarc_security_key_activate(&security, 1u, 1u, 1100u, 1000u, 200u) == ZARC_DENIED);

    CHECK(zarc_security_key_poll(&security, 1050u) == ZARC_OK);
    CHECK(zarc_security_key_poll(&security, 1101u) == ZARC_EXPIRED);
    CHECK(!zarc_security_key_available(&security, 1101u));
    CHECK(zarc_security_key_poll(&security, 1200u) == ZARC_UNAVAILABLE);
}

int main(void)
{
    test_provider_and_provisioning();
    test_revocation_and_disposition();
    test_verified_boot();
    test_network_key_lifecycle();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-SECURITY-LIFECYCLE PASS\n");
    return 0;
}
