/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_UPDATE_ADMISSION_H
#define ZARC_UPDATE_ADMISSION_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Update admission, version policy and per-unit activation state
 * (ZARC-ASR-006, ZARC-ASR-017, ZARC-ASR-007, ZARC-ASR-030, ZARC-TEC-004,
 * ZARC-ENG-033).
 *
 * Admission verifies authenticity, artifact identity, target hardware,
 * configuration, security epoch, state-schema transition and dependent
 * deployment-unit compatibility before anything becomes active. A policy that
 * does not declare its trust anchor, signing authority, key custodian and
 * revocation path is refused at approval, not deferred to admission.
 *
 * The unit state machine keeps installation, activation, post-activation
 * health and acceptance as separate durable states, so "installed" is never
 * reported as "accepted" and an interrupted activation resolves to an explicit
 * compatible artifact, recoverable state or allocated unavailable
 * disposition with the actual identity reported.
 *
 * This module performs no flashing, no transport and no signature operation;
 * the caller supplies attested evidence. No heap. */

#define ZARC_UPDATE_ID_MAX 33
#define ZARC_UPDATE_DIGEST_MAX 65
#define ZARC_UPDATE_MAX_DEPS 4
#define ZARC_UPDATE_MAX_SCHEMAS 8
#define ZARC_UPDATE_MAX_RECOVERY 4
#define ZARC_UPDATE_MAX_INSTALLED 8

struct zarc_update_version { uint16_t major, minor, patch; };
enum zarc_artifact_class {
    ZARC_ARTIFACT_IMAGE,
    ZARC_ARTIFACT_COMPONENT,
    ZARC_ARTIFACT_CONFIGURATION,
    ZARC_ARTIFACT_DATA,
    ZARC_ARTIFACT_CLASS_COUNT
};
enum zarc_update_state {
    ZARC_UPDATE_EMPTY,
    ZARC_UPDATE_INSTALLED,
    ZARC_UPDATE_ACTIVATED,
    /* Post-activation window in which the new schema is running and the health
     * confirmation has not been recorded yet. This module never assigns it:
     * zarc_update_activate reaches ZARC_UPDATE_ACTIVATED, which already carries
     * that meaning (health_confirmed is cleared there), and this enum is the
     * published state vocabulary whose ordinals callers may persist. The value
     * is kept as an accepted *input* state so a caller that records the window
     * externally - a watchdog snapshot, a rebooted process resuming a pending
     * confirmation - can drive the same unit through zarc_update_health and
     * zarc_update_restart without a synthetic transition (MD-D1-06). Removing it
     * would renumber ACCEPTED, FAILED and RECOVERED for no behavioural gain;
     * inventing a producing transition would duplicate ACTIVATED. The module test
     * pins both readings: no module path yields this state, and a unit found in
     * it resolves exactly like an ACTIVATED one. */
    ZARC_UPDATE_HEALTH_PENDING,
    ZARC_UPDATE_ACCEPTED,
    ZARC_UPDATE_FAILED,
    ZARC_UPDATE_RECOVERED
};
/* Why an artifact was not admitted. NONE accompanies ZARC_OK. */
enum zarc_update_refusal {
    ZARC_UPDATE_ADMITTED,
    ZARC_UPDATE_REF_TRUST_UNDECLARED,
    ZARC_UPDATE_REF_UNATTESTED,
    ZARC_UPDATE_REF_IDENTITY,
    ZARC_UPDATE_REF_DIGEST,
    ZARC_UPDATE_REF_CLASS,
    ZARC_UPDATE_REF_TARGET,
    ZARC_UPDATE_REF_CONFIGURATION,
    ZARC_UPDATE_REF_EPOCH,
    ZARC_UPDATE_REF_SCHEMA,
    ZARC_UPDATE_REF_DEPENDENCY,
    ZARC_UPDATE_REF_COMPATIBILITY
};

struct zarc_update_trust {
    char anchor[ZARC_UPDATE_ID_MAX];
    char authority[ZARC_UPDATE_ID_MAX];
    char custodian[ZARC_UPDATE_ID_MAX];
    char revocation[ZARC_UPDATE_ID_MAX];
};
struct zarc_update_schema_rule { uint32_t from, to; };
struct zarc_update_installed {
    char identity[ZARC_UPDATE_ID_MAX];
    struct zarc_update_version compatibility;
    uint32_t schema;
    bool present;
};
struct zarc_update_policy {
    struct zarc_update_trust trust;
    char hardware[ZARC_UPDATE_ID_MAX];
    char configuration[ZARC_UPDATE_ID_MAX];
    uint32_t classes;            /* bit mask of enum zarc_artifact_class */
    uint32_t min_epoch;          /* anti-rollback security epoch floor */
    struct zarc_update_version min_compatibility, max_compatibility;
    struct zarc_update_schema_rule schemas[ZARC_UPDATE_MAX_SCHEMAS];
    size_t schema_count;
    char approved_recovery[ZARC_UPDATE_MAX_RECOVERY][ZARC_UPDATE_DIGEST_MAX];
    size_t recovery_count;
    struct zarc_update_installed installed[ZARC_UPDATE_MAX_INSTALLED];
    size_t installed_count;
};
struct zarc_update_artifact {
    enum zarc_artifact_class cls;
    char identity[ZARC_UPDATE_ID_MAX];
    char digest[ZARC_UPDATE_DIGEST_MAX];
    char hardware[ZARC_UPDATE_ID_MAX];
    char configuration[ZARC_UPDATE_ID_MAX];
    struct zarc_update_version release;
    struct zarc_update_version compatibility;
    uint32_t security_epoch;
    uint32_t from_schema, to_schema;
    char dependencies[ZARC_UPDATE_MAX_DEPS][ZARC_UPDATE_ID_MAX];
    size_t dependency_count;
    bool authenticity_attested;
    bool signed_by_authority;
};
struct zarc_update_unit {
    char identity[ZARC_UPDATE_ID_MAX];
    char digest[ZARC_UPDATE_DIGEST_MAX];
    struct zarc_update_version release;
    uint32_t schema, next_schema;
    enum zarc_update_state state;
    char disposition[ZARC_UPDATE_ID_MAX];
    bool health_confirmed, configured;
};
struct zarc_update_log { uint32_t admitted, refused, activations, recoveries; };

/* Approval of the trust configuration itself: all four custody fields, a
 * target hardware, a configuration identity and at least one artifact class
 * must be declared. */
enum zarc_result zarc_update_policy_approve(const struct zarc_update_policy *policy);
enum zarc_result zarc_update_policy_install(struct zarc_update_policy *policy,
    const char *identity, struct zarc_update_version compatibility, uint32_t schema);
/* Records an explicitly approved recovery digest (ZARC-TEC-004). */
enum zarc_result zarc_update_approve_recovery(struct zarc_update_policy *policy,
    const char *digest);
enum zarc_result zarc_update_admit(const struct zarc_update_policy *policy,
    const struct zarc_update_artifact *artifact, enum zarc_update_refusal *refusal);
/* Recovery is permitted only for an explicitly approved digest that still
 * satisfies the compatibility window and the security-epoch floor. */
enum zarc_result zarc_update_recovery_permit(const struct zarc_update_policy *policy,
    const struct zarc_update_artifact *artifact, enum zarc_update_refusal *refusal);

enum zarc_result zarc_update_install(struct zarc_update_unit *unit,
    const struct zarc_update_policy *policy, const struct zarc_update_artifact *artifact,
    struct zarc_update_log *log);
/* Activation requires an approved schema transition from the unit's current
 * schema; the unit then waits for an explicit health confirmation. */
enum zarc_result zarc_update_activate(struct zarc_update_unit *unit,
    const struct zarc_update_policy *policy, struct zarc_update_log *log);
/* Post-activation health acceptance. A failed check leaves FAILED with the
 * supplied reason and never reports acceptance. */
enum zarc_result zarc_update_health(struct zarc_update_unit *unit, bool healthy,
    const char *reason);
bool zarc_update_accepted(const struct zarc_update_unit *unit);
/* Resolves an activation interrupted at a durable boundary. Without an
 * allocated unavailable disposition the unit stays unresolved and reports
 * ZARC_UNAVAILABLE; the actual identity remains readable either way. */
enum zarc_result zarc_update_restart(struct zarc_update_unit *unit,
    const char *unavailable_disposition, struct zarc_update_log *log);
#ifdef __cplusplus
}
#endif
#endif
