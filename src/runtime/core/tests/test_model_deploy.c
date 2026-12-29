/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_deploy.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void target(struct zarc_deploy_target *out)
{
    memset(out, 0, sizeof(*out));
    out->firmware = 10u;
    out->runtime = 2u;
    out->schema = 3u;
    out->security = 7u;
    out->memory_kb = 512u;
    out->storage_kb = 256u;
}

static void candidate(struct zarc_deploy_candidate *out, uint32_t artifact)
{
    memset(out, 0, sizeof(*out));
    out->artifact = artifact;
    out->firmware = 10u;
    out->runtime = 2u;
    out->schema = 3u;
    out->security = 7u;
    out->signature = 0xAAu;
    out->memory_kb = 256u;
    out->storage_kb = 128u;
}

static void configure(struct zarc_deploy *deploy)
{
    struct zarc_deploy_target spec;
    memset(deploy, 0, sizeof(*deploy));
    target(&spec);
    CHECK(zarc_deploy_configure(deploy, &spec) == ZARC_OK);
}

static void admit_model(struct zarc_deploy *deploy, uint32_t artifact)
{
    struct zarc_deploy_candidate next;
    enum zarc_deploy_reason reason = ZARC_DEPLOY_ABSENT;
    candidate(&next, artifact);
    CHECK(zarc_deploy_stage(deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(deploy, &reason) == ZARC_OK);
    CHECK(reason == ZARC_DEPLOY_NONE);
}

static void test_configure(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_target spec;
    memset(&deploy, 0, sizeof(deploy));
    target(&spec);
    CHECK(zarc_deploy_configure(NULL, &spec) == ZARC_INVALID);
    CHECK(zarc_deploy_configure(&deploy, NULL) == ZARC_INVALID);
    /* An omitted limit cannot be admitted against. */
    spec.storage_kb = 0u;
    CHECK(zarc_deploy_configure(&deploy, &spec) == ZARC_INVALID);
    target(&spec);
    CHECK(zarc_deploy_configure(&deploy, &spec) == ZARC_OK);
    CHECK(deploy.configured == true);
    CHECK(deploy.disabled && deploy.active == 0u);
    CHECK(zarc_deploy_configure(&deploy, &spec) == ZARC_CONFLICT);
}

static void test_stage(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_candidate next;
    memset(&deploy, 0, sizeof(deploy));
    candidate(&next, 1u);
    /* Nothing is staged before the target exists. */
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_UNAVAILABLE);
    CHECK(deploy.refusals == 1u);

    configure(&deploy);
    CHECK(zarc_deploy_stage(NULL, &next) == ZARC_INVALID);
    CHECK(zarc_deploy_stage(&deploy, NULL) == ZARC_INVALID);
    next.artifact = 0u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_INVALID);
    candidate(&next, 1u);
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(deploy.staged == true);
    /* One candidate at a time. */
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_CONFLICT);
    CHECK(deploy.refusals == 1u);
}

static void test_admit_reasons(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_candidate next;
    enum zarc_deploy_reason reason = ZARC_DEPLOY_ABSENT;
    configure(&deploy);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_UNAVAILABLE);

    admit_model(&deploy, 1u);
    CHECK(deploy.active == 1u);
    CHECK(deploy.activations == 1u);
    CHECK(deploy.disabled == false);

    /* Authenticity: no signature, then a foreign security policy. */
    candidate(&next, 2u);
    next.signature = 0u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_DENIED);
    CHECK(reason == ZARC_DEPLOY_AUTHENTICITY);
    CHECK(deploy.authenticity_failures == 1u);
    CHECK(deploy.staged == false);
    CHECK(deploy.active == 1u);

    candidate(&next, 2u);
    next.security = 8u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_DENIED);
    CHECK(reason == ZARC_DEPLOY_AUTHENTICITY);

    /* Firmware is checked separately from authenticity: a valid signature with
     * the wrong firmware fails on firmware alone. */
    candidate(&next, 2u);
    next.firmware = 11u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_INCOMPATIBLE);
    CHECK(reason == ZARC_DEPLOY_FIRMWARE);
    CHECK(deploy.firmware_failures == 1u);
    CHECK(deploy.authenticity_failures == 2u);
    CHECK(deploy.active == 1u);

    /* Runtime and schema compatibility. */
    candidate(&next, 2u);
    next.runtime = 3u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_INCOMPATIBLE);
    CHECK(reason == ZARC_DEPLOY_COMPATIBILITY);
    candidate(&next, 2u);
    next.schema = 4u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_INCOMPATIBLE);
    CHECK(reason == ZARC_DEPLOY_COMPATIBILITY);
    CHECK(deploy.compatibility_failures == 2u);

    /* Resource admission against the declared peak profile. */
    candidate(&next, 2u);
    next.memory_kb = 513u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_FULL);
    CHECK(reason == ZARC_DEPLOY_BUDGET);
    candidate(&next, 2u);
    next.storage_kb = 257u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_FULL);
    CHECK(reason == ZARC_DEPLOY_BUDGET);
    CHECK(deploy.budget_failures == 2u);

    /* Every refusal left the active model exactly as it was. */
    CHECK(deploy.active == 1u);
    CHECK(deploy.activations == 1u);

    /* A fully matching candidate is admitted. */
    admit_model(&deploy, 2u);
    CHECK(deploy.active == 2u);
    CHECK(deploy.last_accepted == 1u);
}

/* The authenticity gate is a caller-supplied marker, not a verified signature.
 * This fixture pins both halves of that fact, so the gap cannot be closed or
 * widened by accident: nothing a caller can declare besides the marker produces
 * an authentic verdict, and the marker alone is sufficient -- which is exactly
 * why an integrator has to verify the identity (zarc/native_trust.h) before it
 * stages, and why release notes must not call admission authentication. */
static void test_authenticity_marker(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_candidate next;
    enum zarc_deploy_reason reason = ZARC_DEPLOY_ABSENT;
    configure(&deploy);

    /* Every other field matches the target exactly and the declared budget
     * fits, yet with no signature identity declared the candidate is refused
     * on authenticity alone: the firmware, compatibility and budget counters
     * prove no other check was the reason. */
    candidate(&next, 9u);
    next.signature = 0u;
    next.firmware = deploy.target.firmware;
    next.runtime = deploy.target.runtime;
    next.schema = deploy.target.schema;
    next.security = deploy.target.security;
    next.memory_kb = 1u;
    next.storage_kb = 1u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_DENIED);
    CHECK(reason == ZARC_DEPLOY_AUTHENTICITY);
    CHECK(deploy.authenticity_failures == 1u);
    CHECK(deploy.firmware_failures == 0u);
    CHECK(deploy.compatibility_failures == 0u);
    CHECK(deploy.budget_failures == 0u);
    CHECK(deploy.staged == false);
    /* No "authentic" verdict is reachable downstream either: nothing activated,
     * so no active model and no recovery point exist for a later report. */
    CHECK(deploy.active == 0u);
    CHECK(deploy.last_accepted == 0u);
    CHECK(deploy.activations == 0u);
    CHECK(deploy.disabled == true);
    CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_OK);
    CHECK(reason == ZARC_DEPLOY_ABSENT);
    CHECK(deploy.active == 0u);

    /* And the marker is sufficient by itself: any nonzero value admits, because
     * no signature is ever checked here. Asserted rather than assumed so that
     * connecting real verification must change this fixture on purpose. */
    candidate(&next, 10u);
    next.signature = 1u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_OK);
    CHECK(reason == ZARC_DEPLOY_NONE);
    CHECK(deploy.active == 10u);
    CHECK(deploy.activations == 1u);
    CHECK(deploy.authenticity_failures == 1u);
}

static void test_recovery(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_target spec;
    struct zarc_deploy_candidate next;
    enum zarc_deploy_reason reason = ZARC_DEPLOY_NONE;
    configure(&deploy);

    /* No recovery point at all settles into the explicit disabled state. */
    CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_OK);
    CHECK(reason == ZARC_DEPLOY_ABSENT);
    CHECK(deploy.active == 0u);
    CHECK(deploy.disabled == true);
    CHECK(deploy.rollbacks == 1u);

    configure(&deploy);
    admit_model(&deploy, 1u);
    admit_model(&deploy, 2u);
    CHECK(deploy.active == 2u);
    CHECK(deploy.last_accepted == 1u);
    /* The recovery point is restored while the target still permits it. */
    CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_OK);
    CHECK(reason == ZARC_DEPLOY_NONE);
    CHECK(deploy.active == 1u);
    CHECK(deploy.rollbacks == 1u);
    /* A second rollback is a no-op, not a second step backwards. */
    CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_OK);
    CHECK(deploy.active == 1u);
    CHECK(deploy.rollbacks == 2u);

    /* A retarget moves the target forward and invalidates the recovery point. */
    candidate(&next, 9u);
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    target(&spec);
    spec.firmware = 9u;
    CHECK(zarc_deploy_retarget(&deploy, &spec) == ZARC_CONFLICT);
    CHECK(deploy.active == 1u && deploy.staged);
    target(&spec);
    spec.firmware = 11u;
    spec.security = 6u;
    CHECK(zarc_deploy_retarget(&deploy, &spec) == ZARC_DENIED);
    CHECK(deploy.active == 1u && deploy.staged);
    target(&spec);
    spec.firmware = 11u;
    CHECK(zarc_deploy_retarget(&deploy, &spec) == ZARC_OK);
    CHECK(deploy.active == 0u && deploy.disabled && !deploy.staged);
    CHECK(deploy.active_firmware == 0u && deploy.active_security == 0u);
    CHECK(deploy.active_runtime == 0u && deploy.active_schema == 0u);
    CHECK(zarc_deploy_restart(&deploy) == ZARC_OK);
    CHECK(deploy.active == 0u && deploy.disabled);
    CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_INCOMPATIBLE);
    CHECK(reason == ZARC_DEPLOY_COMPATIBILITY);
    CHECK(deploy.active == 0u && deploy.disabled);
    /* The new firmware only accepts a model built for it. */
    candidate(&next, 3u);
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_INCOMPATIBLE);
    CHECK(reason == ZARC_DEPLOY_FIRMWARE);
    candidate(&next, 3u);
    next.firmware = 11u;
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_admit(&deploy, &reason) == ZARC_OK);
    CHECK(deploy.active == 3u);
}

static void test_interrupt_and_restart(void)
{
    struct zarc_deploy deploy;
    struct zarc_deploy_candidate next;
    configure(&deploy);
    admit_model(&deploy, 1u);

    /* An interrupted activation leaves the active model in place. */
    candidate(&next, 2u);
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_interrupt(&deploy) == ZARC_OK);
    CHECK(deploy.staged == false);
    CHECK(deploy.interruptions == 1u);
    CHECK(deploy.active == 1u);

    /* A restart drops the uncommitted candidate and keeps the active model. */
    CHECK(zarc_deploy_stage(&deploy, &next) == ZARC_OK);
    CHECK(zarc_deploy_restart(&deploy) == ZARC_OK);
    CHECK(deploy.staged == false);
    CHECK(deploy.restarts == 1u);
    CHECK(deploy.active == 1u);

    /* The explicit disabled state keeps the recovery point recoverable. */
    admit_model(&deploy, 2u);
    CHECK(deploy.active == 2u);
    CHECK(deploy.last_accepted == 1u);
    CHECK(zarc_deploy_disable(&deploy) == ZARC_OK);
    CHECK(deploy.active == 0u);
    CHECK(deploy.disabled == true);
    CHECK(deploy.last_accepted == 1u);
    {
        enum zarc_deploy_reason reason = ZARC_DEPLOY_NONE;
        CHECK(zarc_deploy_rollback(&deploy, &reason) == ZARC_OK);
        CHECK(reason == ZARC_DEPLOY_NONE);
        CHECK(deploy.active == 1u);
        CHECK(deploy.disabled == false);
    }
}

int main(void)
{
    test_configure();
    test_stage();
    test_admit_reasons();
    test_authenticity_marker();
    test_recovery();
    test_interrupt_and_restart();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-MODEL-DEPLOY PASS\n");
    return 0;
}
