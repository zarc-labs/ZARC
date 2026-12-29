/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_MODEL_DEPLOY_H
#define ZARC_MODEL_DEPLOY_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Model deployment admission and rollback recovery (ZARC-ADOPT-061,
 * ZARC-ADOPT-062).
 *
 * A candidate artifact is staged, then admitted against the exact target. The
 * four checks are deliberately separate and each has its own reason code, so a
 * refusal says what was wrong:
 *
 *   authenticity  the signature identity is present and the artifact was
 *                 authorized under the target's current security policy
 *   firmware      the artifact was built for this firmware — checked apart
 *                 from authenticity so a model admission can never be
 *                 satisfied, or failed, by the firmware version alone
 *   compatibility runtime and schema versions agree
 *   budget        peak memory and persistent storage fit the target profile
 *
 * What authenticity is NOT at this revision: `signature` is a caller-supplied
 * identity marker, so admitting a candidate only shows that the integrator
 * filled that field with a nonzero value and named the target's current
 * security policy. This module verifies no cryptographic signature and reads no
 * artifact bytes, so it cannot establish authenticity on its own. The
 * verification-only provider (`zarc/native_trust.h`, `zarc_openssl_verify`:
 * ED25519 against an independently admitted policy fingerprint) is the
 * mechanism an integrator is expected to run before staging and to record the
 * outcome of in `signature`; wiring it in here needs artifact bytes, key and
 * policy plumbing the candidate struct does not carry, which is a design
 * decision and not a local fix. No in-tree production writer populates
 * `signature` at this revision.
 *
 * A refused candidate is consumed and the active model is left exactly as it
 * was, so a failed admission can never half-activate an artifact.
 *
 * Activation records the previously active model as the recovery point. A
 * rollback restores it only while it still matches the current firmware,
 * runtime, schema and security policy; otherwise the rollback is refused rather
 * than restoring an artifact the target no longer permits. When there is no
 * recovery point at all the deploy settles into the explicit disabled state,
 * which is itself a recoverable, reportable outcome. An interrupted activation
 * or a device restart drops the staged candidate and keeps the previous active
 * model — that is the fallback state a fixture verifies. An admitted retarget
 * disables the old model and discards staged work; no old model becomes
 * active under the new target. No I/O or durable power-loss recovery. */

enum zarc_deploy_reason {
    ZARC_DEPLOY_NONE = 0,
    ZARC_DEPLOY_AUTHENTICITY,
    ZARC_DEPLOY_FIRMWARE,
    ZARC_DEPLOY_COMPATIBILITY,
    ZARC_DEPLOY_BUDGET,
    ZARC_DEPLOY_ABSENT
};

struct zarc_deploy_target {
    uint32_t firmware;
    uint32_t runtime;
    uint32_t schema;
    uint32_t security;
    uint32_t memory_kb;
    uint32_t storage_kb;
};

struct zarc_deploy_candidate {
    uint32_t artifact;
    uint32_t firmware;
    uint32_t runtime;
    uint32_t schema;
    uint32_t security;
    /* Caller-supplied marker that a signature identity exists (0 means absent).
     * Not a signature, not a digest and not verified here: see the authenticity
     * note above. `zarc_openssl_verify` in zarc/native_trust.h is the provider
     * that establishes the identity this field claims. */
    uint32_t signature;
    uint32_t memory_kb;
    uint32_t storage_kb;
};

struct zarc_deploy {
    struct zarc_deploy_target target;
    struct zarc_deploy_candidate pending;
    uint32_t active;
    uint32_t active_firmware;
    uint32_t active_runtime;
    uint32_t active_schema;
    uint32_t active_security;
    uint32_t last_accepted;
    uint32_t last_accepted_firmware;
    uint32_t last_accepted_runtime;
    uint32_t last_accepted_schema;
    uint32_t last_accepted_security;
    uint32_t activations;
    uint32_t rollbacks;
    uint32_t interruptions;
    uint32_t restarts;
    uint32_t refusals;
    uint32_t authenticity_failures;
    uint32_t firmware_failures;
    uint32_t compatibility_failures;
    uint32_t budget_failures;
    bool configured;
    bool staged;
    bool disabled;
};

/* Fixes the exact deployment target once: firmware, runtime, schema, security
 * policy and the peak memory and storage profile. */
enum zarc_result zarc_deploy_configure(struct zarc_deploy *deploy,
    const struct zarc_deploy_target *target);
/* Advances the target. Firmware only moves forward and the security policy
 * never weakens. A successful retarget disables the old model and cancels
 * staged work; a refused retarget leaves both unchanged. */
enum zarc_result zarc_deploy_retarget(struct zarc_deploy *deploy,
    const struct zarc_deploy_target *target);
/* Stages one candidate without activating it. One candidate at a time. */
enum zarc_result zarc_deploy_stage(struct zarc_deploy *deploy,
    const struct zarc_deploy_candidate *candidate);
/* Admits the staged candidate, naming the failing check. Nothing becomes active
 * unless every check passes. */
enum zarc_result zarc_deploy_admit(struct zarc_deploy *deploy,
    enum zarc_deploy_reason *reason);
/* Restores the recovery point while the target still permits it, otherwise the
 * explicit disabled state. */
enum zarc_result zarc_deploy_rollback(struct zarc_deploy *deploy,
    enum zarc_deploy_reason *reason);
/* An interrupted activation: the staged candidate is dropped and the active
 * model is unchanged. */
enum zarc_result zarc_deploy_interrupt(struct zarc_deploy *deploy);
/* A device restart: the staged candidate is dropped, the active or disabled
 * state survives. */
enum zarc_result zarc_deploy_restart(struct zarc_deploy *deploy);
/* Enters the explicit disabled state, keeping the recovery point intact. */
enum zarc_result zarc_deploy_disable(struct zarc_deploy *deploy);
#ifdef __cplusplus
}
#endif
#endif
