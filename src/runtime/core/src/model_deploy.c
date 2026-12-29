/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/model_deploy.h"

static bool target_incomplete(const struct zarc_deploy_target *target)
{
    return target->firmware == 0u || target->runtime == 0u ||
        target->schema == 0u || target->security == 0u ||
        target->memory_kb == 0u || target->storage_kb == 0u;
}

static void remember_active(struct zarc_deploy *deploy)
{
    /* The model that is active now becomes the recovery point for the model
     * about to replace it. */
    deploy->last_accepted = deploy->active;
    deploy->last_accepted_firmware = deploy->active_firmware;
    deploy->last_accepted_runtime = deploy->active_runtime;
    deploy->last_accepted_schema = deploy->active_schema;
    deploy->last_accepted_security = deploy->active_security;
}

enum zarc_result zarc_deploy_configure(struct zarc_deploy *deploy,
    const struct zarc_deploy_target *target)
{
    if (deploy == NULL || target == NULL) return ZARC_INVALID;
    if (target_incomplete(target)) return ZARC_INVALID;
    /* The target is one exact device configuration and is fixed once. */
    if (deploy->configured) return ZARC_CONFLICT;
    deploy->target = *target;
    deploy->configured = true;
    deploy->disabled = true;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_retarget(struct zarc_deploy *deploy,
    const struct zarc_deploy_target *target)
{
    if (deploy == NULL || target == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (target_incomplete(target)) return ZARC_INVALID;
    /* Firmware moves forward only and the security policy never weakens, so a
     * downgrade cannot arrive disguised as an approved retarget. */
    if (target->firmware <= deploy->target.firmware) {
        deploy->refusals++;
        return ZARC_CONFLICT;
    }
    if (target->security < deploy->target.security) {
        deploy->refusals++;
        return ZARC_DENIED;
    }
    deploy->target = *target;
    /* The active model and any staged candidate belong to the old target.
     * Do not expose either as admitted under the new configuration. */
    return zarc_deploy_disable(deploy);
}

enum zarc_result zarc_deploy_stage(struct zarc_deploy *deploy,
    const struct zarc_deploy_candidate *candidate)
{
    if (deploy == NULL || candidate == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* Without an identity there is nothing to activate or report later. */
    if (candidate->artifact == 0u) return ZARC_INVALID;
    if (deploy->staged) {
        deploy->refusals++;
        return ZARC_CONFLICT;
    }
    deploy->pending = *candidate;
    deploy->staged = true;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_admit(struct zarc_deploy *deploy,
    enum zarc_deploy_reason *reason)
{
    const struct zarc_deploy_candidate *candidate;
    if (deploy == NULL || reason == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    if (!deploy->staged) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    candidate = &deploy->pending;
    *reason = ZARC_DEPLOY_NONE;
    /* Authenticity is the signature identity plus the security policy the
     * artifact was authorized under. It is checked on its own so it can never
     * be satisfied by a matching firmware version.
     * The gate is presence and policy agreement only: `signature` is a
     * caller-supplied marker and nothing here verifies it, so a nonzero value
     * cannot be read as evidence that an artifact was authenticated. An
     * integrator establishes the identity with the verification-only provider
     * (zarc/native_trust.h) before staging. */
    if (candidate->signature == 0u ||
        candidate->security != deploy->target.security) {
        deploy->authenticity_failures++;
        deploy->refusals++;
        deploy->staged = false;
        *reason = ZARC_DEPLOY_AUTHENTICITY;
        return ZARC_DENIED;
    }
    /* Firmware compatibility is a separate check from authenticity. */
    if (candidate->firmware != deploy->target.firmware) {
        deploy->firmware_failures++;
        deploy->refusals++;
        deploy->staged = false;
        *reason = ZARC_DEPLOY_FIRMWARE;
        return ZARC_INCOMPATIBLE;
    }
    /* Runtime and schema compatibility. */
    if (candidate->runtime != deploy->target.runtime ||
        candidate->schema != deploy->target.schema) {
        deploy->compatibility_failures++;
        deploy->refusals++;
        deploy->staged = false;
        *reason = ZARC_DEPLOY_COMPATIBILITY;
        return ZARC_INCOMPATIBLE;
    }
    /* Resource admission against the declared peak profile. */
    if (candidate->memory_kb > deploy->target.memory_kb ||
        candidate->storage_kb > deploy->target.storage_kb) {
        deploy->budget_failures++;
        deploy->refusals++;
        deploy->staged = false;
        *reason = ZARC_DEPLOY_BUDGET;
        return ZARC_FULL;
    }
    remember_active(deploy);
    deploy->active = candidate->artifact;
    deploy->active_firmware = candidate->firmware;
    deploy->active_runtime = candidate->runtime;
    deploy->active_schema = candidate->schema;
    deploy->active_security = candidate->security;
    deploy->disabled = false;
    deploy->staged = false;
    deploy->activations++;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_rollback(struct zarc_deploy *deploy,
    enum zarc_deploy_reason *reason)
{
    if (deploy == NULL || reason == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    *reason = ZARC_DEPLOY_NONE;
    if (deploy->last_accepted == 0u) {
        /* No recovery point exists, so the explicit disabled state is the only
         * recoverable outcome; it is reported, not hidden. */
        (void)zarc_deploy_disable(deploy);
        deploy->rollbacks++;
        *reason = ZARC_DEPLOY_ABSENT;
        return ZARC_OK;
    }
    /* The recovery point is restored only while the target still permits it.
     * Firmware, runtime, schema and security policy all have to agree. */
    if (deploy->last_accepted_firmware != deploy->target.firmware ||
        deploy->last_accepted_runtime != deploy->target.runtime ||
        deploy->last_accepted_schema != deploy->target.schema ||
        deploy->last_accepted_security != deploy->target.security) {
        deploy->refusals++;
        *reason = ZARC_DEPLOY_COMPATIBILITY;
        return ZARC_INCOMPATIBLE;
    }
    deploy->active = deploy->last_accepted;
    deploy->active_firmware = deploy->last_accepted_firmware;
    deploy->active_runtime = deploy->last_accepted_runtime;
    deploy->active_schema = deploy->last_accepted_schema;
    deploy->active_security = deploy->last_accepted_security;
    deploy->disabled = false;
    deploy->staged = false;
    deploy->rollbacks++;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_interrupt(struct zarc_deploy *deploy)
{
    if (deploy == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* An activation that did not complete leaves nothing behind: the staged
     * candidate is dropped and the active model is untouched. */
    deploy->staged = false;
    deploy->interruptions++;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_restart(struct zarc_deploy *deploy)
{
    if (deploy == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* A restart drops uncommitted work; the active or disabled state is what
     * the device comes back with. */
    deploy->staged = false;
    deploy->restarts++;
    return ZARC_OK;
}

enum zarc_result zarc_deploy_disable(struct zarc_deploy *deploy)
{
    if (deploy == NULL) return ZARC_INVALID;
    if (!deploy->configured) {
        deploy->refusals++;
        return ZARC_UNAVAILABLE;
    }
    /* The explicit disabled state is deliberate and keeps the recovery point,
     * so a later policy decision can still roll back. */
    deploy->active = 0u;
    deploy->active_firmware = 0u;
    deploy->active_runtime = 0u;
    deploy->active_schema = 0u;
    deploy->active_security = 0u;
    deploy->disabled = true;
    deploy->staged = false;
    return ZARC_OK;
}
