/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_binding.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_vhal_property_mapping(void)
{
    struct zarc_vhal_binding binding;
    enum zarc_vhal_availability availability = ZARC_VHAL_AVAILABLE;
    uint32_t power_mask = (1u << 0) | (1u << 2);
    memset(&binding, 0, sizeof(binding));

    CHECK(zarc_vhal_property_add(&binding, 1010u, ZARC_VHAL_READ, power_mask)
        == ZARC_INVALID);
    CHECK(zarc_vhal_pin(&binding, "", "aidl", "v3") == ZARC_INVALID);
    CHECK(zarc_vhal_pin(&binding, "android-14", "", "v3") == ZARC_INVALID);
    CHECK(zarc_vhal_pin(&binding, "android-14", "aidl", "") == ZARC_INVALID);
    CHECK(zarc_vhal_pin(&binding, "android-14", "aidl", "v3") == ZARC_OK);
    CHECK(strcmp(binding.release, "android-14") == 0);
    CHECK(strcmp(binding.backend, "aidl") == 0);
    CHECK(strcmp(binding.interface_revision, "v3") == 0);

    CHECK(zarc_vhal_property_add(&binding, 0u, ZARC_VHAL_READ, power_mask) == ZARC_INVALID);
    CHECK(zarc_vhal_property_add(&binding, 1010u, 0u, power_mask) == ZARC_INVALID);
    CHECK(zarc_vhal_property_add(&binding, 1010u, 0x8u, power_mask) == ZARC_INVALID);
    CHECK(zarc_vhal_property_add(&binding, 1010u, ZARC_VHAL_READ, 0u) == ZARC_INVALID);
    CHECK(zarc_vhal_property_add(&binding, 1010u, ZARC_VHAL_READ, power_mask) == ZARC_OK);
    CHECK(zarc_vhal_property_add(&binding, 1010u, ZARC_VHAL_READ, power_mask)
        == ZARC_CONFLICT);
    CHECK(zarc_vhal_property_add(&binding, 1020u, ZARC_VHAL_READ, power_mask) == ZARC_OK);

    /* Unmapped properties are rejected explicitly, never guessed. */
    CHECK(zarc_vhal_map(&binding, 4242u, ZARC_VHAL_READ, 0u, &availability)
        == ZARC_UNAVAILABLE);
    CHECK(availability == ZARC_VHAL_NOT_SUPPORTED);

    availability = ZARC_VHAL_AVAILABLE;
    CHECK(zarc_vhal_map(&binding, 1010u, ZARC_VHAL_WRITE, 0u, &availability)
        == ZARC_DENIED);
    CHECK(availability == ZARC_VHAL_UNAVAILABLE);

    /* Declared power semantics: state 1 is outside the mapped set. */
    CHECK(zarc_vhal_map(&binding, 1010u, ZARC_VHAL_READ, 1u, &availability)
        == ZARC_UNAVAILABLE);
    CHECK(availability == ZARC_VHAL_UNAVAILABLE);
    CHECK(zarc_vhal_map(&binding, 1010u, ZARC_VHAL_READ, 2u, &availability) == ZARC_OK);
    CHECK(availability == ZARC_VHAL_AVAILABLE);
    CHECK(zarc_vhal_map(&binding, 1010u, (enum zarc_vhal_access)0, 0u, &availability)
        == ZARC_INVALID);

    /* Re-pinning drops mappings that were taken against the old release. */
    CHECK(zarc_vhal_pin(&binding, "android-15", "aidl", "v4") == ZARC_OK);
    CHECK(binding.property_count == 0u);
    CHECK(zarc_vhal_map(&binding, 1010u, ZARC_VHAL_READ, 0u, &availability)
        == ZARC_UNAVAILABLE);
    CHECK(availability == ZARC_VHAL_NOT_SUPPORTED);
}

static void test_sdv_readiness(void)
{
    struct zarc_sdv_binding binding;
    enum zarc_sdv_readiness readiness = ZARC_SDV_READY;
    memset(&binding, 0, sizeof(binding));

    CHECK(zarc_sdv_register(&binding, "") == ZARC_INVALID);
    CHECK(zarc_sdv_register(&binding, "cluster") == ZARC_OK);
    CHECK(zarc_sdv_register(&binding, "cluster") == ZARC_CONFLICT);
    CHECK(zarc_sdv_readiness(&binding, "cluster", &readiness) == ZARC_OK);
    CHECK(readiness == ZARC_SDV_DOWN);

    CHECK(zarc_sdv_report(&binding, "nav", true, true) == ZARC_UNAVAILABLE);
    CHECK(binding.refusals == 1u);
    CHECK(zarc_sdv_readiness(&binding, "nav", &readiness) == ZARC_UNAVAILABLE);

    CHECK(zarc_sdv_report(&binding, "cluster", true, false) == ZARC_OK);
    CHECK(zarc_sdv_readiness(&binding, "cluster", &readiness) == ZARC_OK);
    CHECK(readiness == ZARC_SDV_SERVICE_ONLY);
    CHECK(zarc_sdv_report(&binding, "cluster", false, true) == ZARC_OK);
    CHECK(zarc_sdv_readiness(&binding, "cluster", &readiness) == ZARC_OK);
    CHECK(readiness == ZARC_SDV_PHYSICAL_ONLY);
    CHECK(zarc_sdv_report(&binding, "cluster", true, true) == ZARC_OK);
    CHECK(zarc_sdv_readiness(&binding, "cluster", &readiness) == ZARC_OK);
    CHECK(readiness == ZARC_SDV_READY);
}

static struct zarc_someip_identity someip_identity(enum zarc_someip_kind kind,
    uint16_t member, uint8_t minor)
{
    struct zarc_someip_identity identity;
    memset(&identity, 0, sizeof(identity));
    identity.service_id = 0x1234u;
    identity.instance_id = 1u;
    identity.member_id = member;
    identity.major_version = 1u;
    identity.minor_version = minor;
    identity.kind = kind;
    identity.approved = true;
    return identity;
}

static void test_someip_identifiers(void)
{
    struct zarc_someip_binding binding;
    struct zarc_someip_identity identity;
    struct zarc_someip_identity peer;
    enum zarc_someip_mismatch mismatch = ZARC_SOMEIP_MATCH;
    memset(&binding, 0, sizeof(binding));

    identity = someip_identity(ZARC_SOMEIP_METHOD, 0x8001u, 0u);
    identity.approved = false;
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_DENIED);
    CHECK(binding.refusals == 1u);

    identity = someip_identity(ZARC_SOMEIP_METHOD, 0u, 0u);
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_INVALID);
    identity = someip_identity(ZARC_SOMEIP_METHOD, 0x8001u, 0u);
    identity.major_version = 0u;
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_INVALID);
    identity = someip_identity((enum zarc_someip_kind)9, 0x8001u, 0u);
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_INVALID);

    identity = someip_identity(ZARC_SOMEIP_METHOD, 0x8001u, 0u);
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_OK);
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_CONFLICT);
    identity = someip_identity(ZARC_SOMEIP_EVENT, 0x8002u, 0u);
    CHECK(zarc_someip_declare(&binding, &identity) == ZARC_OK);

    peer = someip_identity(ZARC_SOMEIP_METHOD, 0x8001u, 0u);
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_OK);
    CHECK(mismatch == ZARC_SOMEIP_MATCH);

    peer.minor_version = 1u;
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_MINOR_MISMATCH);
    peer.minor_version = 0u;

    peer.major_version = 2u;
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_MAJOR_MISMATCH);
    peer.major_version = 1u;

    peer.instance_id = 2u;
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_INSTANCE_MISMATCH);
    peer.instance_id = 1u;

    peer = someip_identity(ZARC_SOMEIP_METHOD, 0x8003u, 0u);
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_MEMBER_MISMATCH);

    peer = someip_identity(ZARC_SOMEIP_SERVICE, 0x8001u, 0u);
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_KIND_MISMATCH);

    peer = someip_identity(ZARC_SOMEIP_METHOD, 0x8001u, 0u);
    peer.service_id = 0x9999u;
    CHECK(zarc_someip_verify(&binding, &peer, &mismatch) == ZARC_INCOMPATIBLE);
    CHECK(mismatch == ZARC_SOMEIP_SERVICE_MISMATCH);
}

static void test_vhal_power_direction(void)
{
    struct zarc_vhal_power_binding binding;
    enum zarc_vhal_verdict verdict = ZARC_VHAL_PERMITTED;
    uint32_t cases = (1u << ZARC_POWER_SET) | (1u << ZARC_POWER_CANCEL) |
        (1u << ZARC_POWER_POSTPONE);
    memset(&binding, 0, sizeof(binding));

    CHECK(zarc_vhal_power_rule_add(&binding, 0u, ZARC_VHAL_REQUEST, 1u, cases, 1u)
        == ZARC_INVALID);
    CHECK(zarc_vhal_power_rule_add(&binding, 1u, ZARC_VHAL_REQUEST, 0u, cases, 1u)
        == ZARC_INVALID);
    CHECK(zarc_vhal_power_rule_add(&binding, 1u, ZARC_VHAL_REQUEST, 1u, 0u, 1u)
        == ZARC_INVALID);
    CHECK(zarc_vhal_power_rule_add(&binding, 1u, ZARC_VHAL_REQUEST, 1u, 0x8u, 1u)
        == ZARC_INVALID);
    CHECK(zarc_vhal_power_rule_add(&binding, 1u, ZARC_VHAL_REQUEST, 1u,
        1u << ZARC_POWER_SET, 0u) == ZARC_INVALID);
    CHECK(zarc_vhal_power_rule_add(&binding, 1u, (enum zarc_vhal_direction)7, 1u,
        cases, 1u) == ZARC_INVALID);

    CHECK(zarc_vhal_power_rule_add(&binding, 0x1140u, ZARC_VHAL_REQUEST,
        1u << 0, cases, 0x3u) == ZARC_OK);
    CHECK(zarc_vhal_power_rule_add(&binding, 0x1140u, ZARC_VHAL_REQUEST,
        1u << 0, cases, 0x3u) == ZARC_CONFLICT);
    CHECK(zarc_vhal_power_rule_add(&binding, 0x1140u, ZARC_VHAL_REPORT,
        1u << 5, cases, 0x3u) == ZARC_OK);
    CHECK(zarc_vhal_power_rule_add(&binding, 0x1160u, ZARC_VHAL_REQUEST,
        1u << 0, 1u << ZARC_POWER_SET, 0x1u) == ZARC_OK);

    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        0u, 0x1u, &verdict) == ZARC_OK);
    CHECK(verdict == ZARC_VHAL_PERMITTED);

    /* Request direction against the report-only power state is refused. */
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        5u, 0x1u, &verdict) == ZARC_DENIED);
    CHECK(verdict == ZARC_VHAL_STATE_REFUSED);

    /* A report on the request rule's state is refused by the report rule. */
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REPORT, ZARC_POWER_SET,
        0u, 0x1u, &verdict) == ZARC_DENIED);
    CHECK(verdict == ZARC_VHAL_STATE_REFUSED);

    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        0u, 0x4u, &verdict) == ZARC_INVALID);
    CHECK(verdict == ZARC_VHAL_PARAMETER_REFUSED);
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        0u, 0x3u, &verdict) == ZARC_INVALID);
    CHECK(verdict == ZARC_VHAL_PARAMETER_REFUSED);

    /* Cancel and postpone carry no parameter and are decided by the rule. */
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_CANCEL,
        0u, 0u, &verdict) == ZARC_OK);
    CHECK(verdict == ZARC_VHAL_PERMITTED);
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, ZARC_VHAL_REQUEST, ZARC_POWER_POSTPONE,
        0u, 0u, &verdict) == ZARC_OK);
    CHECK(verdict == ZARC_VHAL_PERMITTED);
    CHECK(zarc_vhal_power_admit(&binding, 0x1160u, ZARC_VHAL_REQUEST, ZARC_POWER_CANCEL,
        0u, 0u, &verdict) == ZARC_DENIED);
    CHECK(verdict == ZARC_VHAL_UNSUPPORTED);

    /* A property pinned only for reports cannot be used as a request. */
    CHECK(zarc_vhal_power_admit(&binding, 0x1140u, (enum zarc_vhal_direction)3,
        ZARC_POWER_SET, 0u, 0x1u, &verdict) == ZARC_INVALID);
    CHECK(zarc_vhal_power_admit(&binding, 0x9999u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        0u, 0x1u, &verdict) == ZARC_UNAVAILABLE);
    CHECK(verdict == ZARC_VHAL_UNSUPPORTED);
}

static void test_direction_refusal(void)
{
    struct zarc_vhal_power_binding binding;
    enum zarc_vhal_verdict verdict = ZARC_VHAL_PERMITTED;
    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_vhal_power_rule_add(&binding, 0x1170u, ZARC_VHAL_REPORT, 1u << 0,
        (1u << ZARC_POWER_SET) | (1u << ZARC_POWER_CANCEL), 0x1u) == ZARC_OK);
    CHECK(zarc_vhal_power_admit(&binding, 0x1170u, ZARC_VHAL_REQUEST, ZARC_POWER_SET,
        0u, 0x1u, &verdict) == ZARC_DENIED);
    CHECK(verdict == ZARC_VHAL_DIRECTION_REFUSED);
    CHECK(binding.verdicts[ZARC_VHAL_DIRECTION_REFUSED] == 1u);
}

int main(void)
{
    test_vhal_property_mapping();
    test_sdv_readiness();
    test_someip_identifiers();
    test_vhal_power_direction();
    test_direction_refusal();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-HOST-BINDING PASS\n");
    return 0;
}
