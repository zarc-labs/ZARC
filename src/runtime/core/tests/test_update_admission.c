/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/update_admission.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static const char *digest_for(char c)
{
    static char text[ZARC_UPDATE_DIGEST_MAX];
    static const char hex[] = "0123456789abcdef";
    size_t i;
    for (i = 0; i + 1u < ZARC_UPDATE_DIGEST_MAX; i++)
        text[i] = hex[((unsigned char)c + i) % 16u];
    text[ZARC_UPDATE_DIGEST_MAX - 1u] = '\0';
    return text;
}

static struct zarc_update_version version(uint16_t major, uint16_t minor, uint16_t patch)
{
    struct zarc_update_version v;
    v.major = major; v.minor = minor; v.patch = patch;
    return v;
}

static struct zarc_update_policy make_policy(void)
{
    struct zarc_update_policy policy;
    memset(&policy, 0, sizeof(policy));
    strcpy(policy.trust.anchor, "prod-root-ca");
    strcpy(policy.trust.authority, "zarc-release");
    strcpy(policy.trust.custodian, "hsm-2");
    strcpy(policy.trust.revocation, "crl-prod");
    strcpy(policy.hardware, "mcu-a");
    strcpy(policy.configuration, "cfg-eu");
    policy.classes = (1u << ZARC_ARTIFACT_IMAGE) | (1u << ZARC_ARTIFACT_CONFIGURATION);
    policy.min_epoch = 4u;
    policy.min_compatibility = version(1, 0, 0);
    policy.max_compatibility = version(2, 0, 0);
    policy.schemas[0].from = 0u; policy.schemas[0].to = 2u;
    policy.schemas[1].from = 2u; policy.schemas[1].to = 2u;
    policy.schema_count = 2u;
    return policy;
}

static struct zarc_update_artifact make_artifact(void)
{
    struct zarc_update_artifact artifact;
    memset(&artifact, 0, sizeof(artifact));
    artifact.cls = ZARC_ARTIFACT_IMAGE;
    strcpy(artifact.identity, "mcu-a");
    strcpy(artifact.digest, digest_for('a'));
    strcpy(artifact.hardware, "mcu-a");
    strcpy(artifact.configuration, "cfg-eu");
    artifact.release = version(5, 0, 1);
    artifact.compatibility = version(1, 2, 0);
    artifact.security_epoch = 4u;
    artifact.from_schema = 0u;
    artifact.to_schema = 2u;
    artifact.authenticity_attested = true;
    artifact.signed_by_authority = true;
    return artifact;
}

static void test_trust_declaration(void)
{
    struct zarc_update_policy policy = make_policy();
    CHECK(zarc_update_policy_approve(&policy) == ZARC_OK);
    policy.trust.custodian[0] = '\0';
    CHECK(zarc_update_policy_approve(&policy) == ZARC_DENIED);
    policy = make_policy();
    policy.trust.revocation[0] = '\0';
    CHECK(zarc_update_policy_approve(&policy) == ZARC_DENIED);
    policy = make_policy();
    policy.classes = 0u;
    CHECK(zarc_update_policy_approve(&policy) == ZARC_INVALID);
    policy = make_policy();
    policy.min_compatibility = version(3, 0, 0);
    CHECK(zarc_update_policy_approve(&policy) == ZARC_INVALID);
}

static void test_admission_refusals(void)
{
    struct zarc_update_policy policy = make_policy();
    struct zarc_update_artifact artifact = make_artifact();
    enum zarc_update_refusal why = ZARC_UPDATE_ADMITTED;

    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_OK);
    CHECK(why == ZARC_UPDATE_ADMITTED);

    artifact.authenticity_attested = false;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_UNATTESTED);

    artifact = make_artifact();
    artifact.signed_by_authority = false;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);

    artifact = make_artifact();
    artifact.digest[3] = 'z';
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_DIGEST);

    artifact = make_artifact();
    artifact.digest[10] = '\0';
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_DIGEST);

    artifact = make_artifact();
    strcpy(artifact.hardware, "mcu-b");
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_INCOMPATIBLE);
    CHECK(why == ZARC_UPDATE_REF_TARGET);

    artifact = make_artifact();
    strcpy(artifact.configuration, "cfg-us");
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_CONFIGURATION);

    artifact = make_artifact();
    artifact.cls = ZARC_ARTIFACT_DATA;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_CLASS);

    artifact = make_artifact();
    artifact.security_epoch = 3u;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_EPOCH);

    artifact = make_artifact();
    artifact.to_schema = 9u;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_INCOMPATIBLE);
    CHECK(why == ZARC_UPDATE_REF_SCHEMA);

    artifact = make_artifact();
    artifact.compatibility = version(3, 0, 0);
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_INCOMPATIBLE);
    CHECK(why == ZARC_UPDATE_REF_COMPATIBILITY);

    artifact = make_artifact();
    strcpy(artifact.dependencies[0], "gateway");
    artifact.dependency_count = 1u;
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_DEPENDENCY);

    CHECK(zarc_update_policy_install(&policy, "gateway", version(1, 1, 0), 2u) == ZARC_OK);
    CHECK(zarc_update_admit(&policy, &artifact, &why) == ZARC_OK);

    /* A dependency outside the compatibility window refuses admission. */
    struct zarc_update_policy narrow = make_policy();
    CHECK(zarc_update_policy_install(&narrow, "gateway", version(9, 0, 0), 2u) == ZARC_OK);
    CHECK(zarc_update_admit(&narrow, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_DEPENDENCY);
}

static void test_recovery_permit(void)
{
    struct zarc_update_policy policy = make_policy();
    struct zarc_update_artifact artifact = make_artifact();
    enum zarc_update_refusal why = ZARC_UPDATE_ADMITTED;

    CHECK(zarc_update_recovery_permit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_IDENTITY);
    CHECK(zarc_update_approve_recovery(&policy, artifact.digest) == ZARC_OK);
    CHECK(zarc_update_recovery_permit(&policy, &artifact, &why) == ZARC_OK);

    artifact.security_epoch = 3u;
    CHECK(zarc_update_recovery_permit(&policy, &artifact, &why) == ZARC_DENIED);
    CHECK(why == ZARC_UPDATE_REF_EPOCH);

    artifact = make_artifact();
    artifact.compatibility = version(3, 0, 0);
    CHECK(zarc_update_approve_recovery(&policy, artifact.digest) == ZARC_OK);
    CHECK(zarc_update_recovery_permit(&policy, &artifact, &why) == ZARC_INCOMPATIBLE);
    CHECK(why == ZARC_UPDATE_REF_COMPATIBILITY);
}

static void test_unit_lifecycle(void)
{
    struct zarc_update_policy policy = make_policy();
    struct zarc_update_artifact artifact = make_artifact();
    struct zarc_update_unit unit;
    struct zarc_update_log log;
    memset(&unit, 0, sizeof(unit));
    memset(&log, 0, sizeof(log));

    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_INSTALLED);
    /* Installed is not accepted. */
    CHECK(!zarc_update_accepted(&unit));
    CHECK(log.admitted == 1u);

    /* A second install over an installed unit is refused. */
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_CONFLICT);

    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_ACTIVATED);
    CHECK(unit.schema == 2u);
    CHECK(!zarc_update_accepted(&unit));

    /* A failed health check never reports acceptance and needs a reason. */
    CHECK(zarc_update_health(&unit, false, "") == ZARC_INVALID);
    CHECK(zarc_update_health(&unit, false, "boot-timeout") == ZARC_UNAVAILABLE);
    CHECK(unit.state == ZARC_UPDATE_FAILED);
    CHECK(strcmp(unit.disposition, "boot-timeout") == 0);
    CHECK(!zarc_update_accepted(&unit));

    /* A compatible re-install after failure is possible. */
    artifact = make_artifact();
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    CHECK(zarc_update_health(&unit, true, NULL) == ZARC_OK);
    CHECK(zarc_update_accepted(&unit));
    CHECK(unit.health_confirmed);

    /* Unsupported migration is refused before activation. */
    memset(&unit, 0, sizeof(unit));
    artifact = make_artifact();
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    unit.next_schema = 9u;
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_INCOMPATIBLE);
    CHECK(unit.state == ZARC_UPDATE_INSTALLED);
}

static void test_restart_recovery(void)
{
    struct zarc_update_policy policy = make_policy();
    struct zarc_update_artifact artifact = make_artifact();
    struct zarc_update_unit unit;
    struct zarc_update_log log;
    memset(&unit, 0, sizeof(unit));
    memset(&log, 0, sizeof(log));

    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    /* Interrupted before health confirmation: no disposition means unresolved. */
    CHECK(zarc_update_restart(&unit, "", &log) == ZARC_UNAVAILABLE);
    CHECK(unit.state == ZARC_UPDATE_ACTIVATED);
    CHECK(strcmp(unit.identity, "mcu-a") == 0);
    CHECK(zarc_update_restart(&unit, "previous-image", &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_RECOVERED);
    CHECK(log.recoveries == 1u);
    CHECK(!zarc_update_accepted(&unit));

    /* A confirmed unit survives a restart as accepted. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    CHECK(zarc_update_health(&unit, true, NULL) == ZARC_OK);
    CHECK(zarc_update_restart(&unit, NULL, &log) == ZARC_OK);
    CHECK(zarc_update_accepted(&unit));
}

/* MD-D1-06: ZARC_UPDATE_HEALTH_PENDING is an accepted input state, never a state
 * this module produces. Both halves are pinned so that removing the enumerator,
 * silently producing it, or rejecting a resumed unit is a deliberate change. */
static void test_health_pending_input_state(void)
{
    struct zarc_update_policy policy = make_policy();
    struct zarc_update_artifact artifact = make_artifact();
    struct zarc_update_unit unit;
    struct zarc_update_log log;
    memset(&unit, 0, sizeof(unit));
    memset(&log, 0, sizeof(log));

    /* No transition of the module leaves a unit in HEALTH_PENDING: install stops
     * at INSTALLED and activation stops at ACTIVATED with the confirmation
     * outstanding. */
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_INSTALLED);
    CHECK(unit.state != ZARC_UPDATE_HEALTH_PENDING);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_ACTIVATED);
    CHECK(unit.state != ZARC_UPDATE_HEALTH_PENDING);
    CHECK(!unit.health_confirmed);
    CHECK(zarc_update_health(&unit, true, NULL) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_ACCEPTED);
    CHECK(log.recoveries == 0u);

    /* A resumed unit found in HEALTH_PENDING behaves exactly like an ACTIVATED
     * one: a healthy confirmation is accepted. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    unit.state = ZARC_UPDATE_HEALTH_PENDING;
    CHECK(zarc_update_health(&unit, true, NULL) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_ACCEPTED && unit.health_confirmed);
    CHECK(zarc_update_accepted(&unit));

    /* A failed confirmation still needs a reason and still never accepts. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    unit.state = ZARC_UPDATE_HEALTH_PENDING;
    CHECK(zarc_update_health(&unit, false, "") == ZARC_INVALID);
    CHECK(unit.state == ZARC_UPDATE_HEALTH_PENDING);
    CHECK(zarc_update_health(&unit, false, "watchdog") == ZARC_UNAVAILABLE);
    CHECK(unit.state == ZARC_UPDATE_FAILED);
    CHECK(strcmp(unit.disposition, "watchdog") == 0);
    CHECK(!zarc_update_accepted(&unit));

    /* An interrupted confirmation resolves through restart, and the actual
     * identity stays readable while it is unresolved. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    unit.state = ZARC_UPDATE_HEALTH_PENDING;
    CHECK(zarc_update_restart(&unit, "", &log) == ZARC_UNAVAILABLE);
    CHECK(unit.state == ZARC_UPDATE_HEALTH_PENDING);
    CHECK(strcmp(unit.identity, "mcu-a") == 0);
    CHECK(zarc_update_restart(&unit, "previous-image", &log) == ZARC_OK);
    CHECK(unit.state == ZARC_UPDATE_RECOVERED);
    CHECK(!zarc_update_accepted(&unit));

    /* A pending unit is not a settled one: re-install is refused until the
     * confirmation is resolved, and an unconfirmed unit is never accepted. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_activate(&unit, &policy, &log) == ZARC_OK);
    unit.state = ZARC_UPDATE_HEALTH_PENDING;
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_CONFLICT);
    CHECK(unit.state == ZARC_UPDATE_HEALTH_PENDING);
    CHECK(!zarc_update_accepted(&unit));
    /* The pre-activation state stays out of the pending window. */
    memset(&unit, 0, sizeof(unit));
    CHECK(zarc_update_install(&unit, &policy, &artifact, &log) == ZARC_OK);
    CHECK(zarc_update_health(&unit, true, NULL) == ZARC_CONFLICT);
    CHECK(zarc_update_restart(&unit, "previous-image", &log) == ZARC_CONFLICT);
    CHECK(unit.state == ZARC_UPDATE_INSTALLED);
}

int main(void)
{
    test_trust_declaration();
    test_admission_refusals();
    test_recovery_permit();
    test_unit_lifecycle();
    test_restart_recovery();
    test_health_pending_input_state();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-UPDATE-ADMISSION PASS\n");
    return 0;
}
