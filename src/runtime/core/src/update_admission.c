/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/update_admission.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text)
{
    return text != NULL && text[0] != '\0';
}

static bool fits(const char *text, size_t cap)
{
    return named(text) && strlen(text) < cap;
}

static bool hex_digest(const char *digest)
{
    size_t i;
    if (digest == NULL || strlen(digest) != ZARC_UPDATE_DIGEST_MAX - 1u) return false;
    for (i = 0; i < ZARC_UPDATE_DIGEST_MAX - 1u; i++) {
        char c = digest[i];
        bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
        if (!ok) return false;
    }
    return true;
}

static int version_cmp(struct zarc_update_version a, struct zarc_update_version b)
{
    if (a.major != b.major) return a.major < b.major ? -1 : 1;
    if (a.minor != b.minor) return a.minor < b.minor ? -1 : 1;
    if (a.patch != b.patch) return a.patch < b.patch ? -1 : 1;
    return 0;
}

static const struct zarc_update_installed *find_installed(
    const struct zarc_update_policy *policy, const char *identity)
{
    size_t i;
    for (i = 0; i < policy->installed_count && i < ZARC_UPDATE_MAX_INSTALLED; i++) {
        if (policy->installed[i].present && strcmp(policy->installed[i].identity, identity) == 0)
            return &policy->installed[i];
    }
    return NULL;
}

static bool schema_rule(const struct zarc_update_policy *policy, uint32_t from, uint32_t to)
{
    size_t i;
    for (i = 0; i < policy->schema_count && i < ZARC_UPDATE_MAX_SCHEMAS; i++) {
        if (policy->schemas[i].from == from && policy->schemas[i].to == to) return true;
    }
    return false;
}

static bool recovery_listed(const struct zarc_update_policy *policy, const char *digest)
{
    size_t i;
    for (i = 0; i < policy->recovery_count && i < ZARC_UPDATE_MAX_RECOVERY; i++) {
        if (strcmp(policy->approved_recovery[i], digest) == 0) return true;
    }
    return false;
}

static bool compatible(const struct zarc_update_policy *policy,
    struct zarc_update_version version)
{
    return version_cmp(version, policy->min_compatibility) >= 0 &&
        version_cmp(version, policy->max_compatibility) <= 0;
}

enum zarc_result zarc_update_policy_approve(const struct zarc_update_policy *policy)
{
    if (policy == NULL) return ZARC_INVALID;
    if (!named(policy->trust.anchor) || !named(policy->trust.authority) ||
        !named(policy->trust.custodian) || !named(policy->trust.revocation))
        return ZARC_DENIED;
    if (!fits(policy->hardware, ZARC_UPDATE_ID_MAX) ||
        !fits(policy->configuration, ZARC_UPDATE_ID_MAX))
        return ZARC_DENIED;
    if ((policy->classes & ~((1u << ZARC_ARTIFACT_CLASS_COUNT) - 1u)) != 0u ||
        policy->classes == 0u)
        return ZARC_INVALID;
    if (version_cmp(policy->min_compatibility, policy->max_compatibility) > 0)
        return ZARC_INVALID;
    return ZARC_OK;
}

enum zarc_result zarc_update_policy_install(struct zarc_update_policy *policy,
    const char *identity, struct zarc_update_version compatibility, uint32_t schema)
{
    struct zarc_update_installed *slot;
    if (policy == NULL || !fits(identity, ZARC_UPDATE_ID_MAX)) return ZARC_INVALID;
    if (policy->installed_count >= ZARC_UPDATE_MAX_INSTALLED) return ZARC_FULL;
    slot = &policy->installed[policy->installed_count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->identity, ZARC_UPDATE_ID_MAX, identity);
    slot->compatibility = compatibility;
    slot->schema = schema;
    slot->present = true;
    policy->installed_count++;
    return ZARC_OK;
}

enum zarc_result zarc_update_approve_recovery(struct zarc_update_policy *policy,
    const char *digest)
{
    if (policy == NULL || !hex_digest(digest)) return ZARC_INVALID;
    if (policy->recovery_count >= ZARC_UPDATE_MAX_RECOVERY) return ZARC_FULL;
    copy_text(policy->approved_recovery[policy->recovery_count], ZARC_UPDATE_DIGEST_MAX, digest);
    policy->recovery_count++;
    return ZARC_OK;
}

enum zarc_result zarc_update_admit(const struct zarc_update_policy *policy,
    const struct zarc_update_artifact *artifact, enum zarc_update_refusal *refusal)
{
    enum zarc_update_refusal why = ZARC_UPDATE_ADMITTED;
    enum zarc_result result = ZARC_DENIED;
    const struct zarc_update_installed *self;
    size_t i;

    if (policy == NULL || artifact == NULL) return ZARC_INVALID;
    if (refusal != NULL) *refusal = ZARC_UPDATE_ADMITTED;
    if (zarc_update_policy_approve(policy) != ZARC_OK) {
        why = ZARC_UPDATE_REF_TRUST_UNDECLARED;
        goto refuse;
    }
    if (artifact->cls < 0 || artifact->cls >= ZARC_ARTIFACT_CLASS_COUNT ||
        (policy->classes & (1u << artifact->cls)) == 0u) {
        why = ZARC_UPDATE_REF_CLASS;
        goto refuse;
    }
    if (!artifact->authenticity_attested || !artifact->signed_by_authority) {
        why = ZARC_UPDATE_REF_UNATTESTED;
        goto refuse;
    }
    if (!fits(artifact->identity, ZARC_UPDATE_ID_MAX)) {
        why = ZARC_UPDATE_REF_IDENTITY;
        goto refuse;
    }
    if (!hex_digest(artifact->digest)) {
        why = ZARC_UPDATE_REF_DIGEST;
        goto refuse;
    }
    if (strcmp(artifact->hardware, policy->hardware) != 0) {
        why = ZARC_UPDATE_REF_TARGET;
        goto refuse;
    }
    if (!named(artifact->configuration) ||
        strcmp(artifact->configuration, policy->configuration) != 0) {
        why = ZARC_UPDATE_REF_CONFIGURATION;
        goto refuse;
    }
    if (artifact->security_epoch < policy->min_epoch) {
        why = ZARC_UPDATE_REF_EPOCH;
        goto refuse;
    }
    self = find_installed(policy, artifact->identity);
    if (self == NULL ? artifact->from_schema != 0u
                     : artifact->from_schema != self->schema) {
        why = ZARC_UPDATE_REF_SCHEMA;
        goto refuse;
    }
    if (!schema_rule(policy, artifact->from_schema, artifact->to_schema)) {
        why = ZARC_UPDATE_REF_SCHEMA;
        goto refuse;
    }
    if (!compatible(policy, artifact->compatibility)) {
        why = ZARC_UPDATE_REF_COMPATIBILITY;
        goto refuse;
    }
    if (artifact->dependency_count > ZARC_UPDATE_MAX_DEPS) {
        why = ZARC_UPDATE_REF_DEPENDENCY;
        goto refuse;
    }
    for (i = 0; i < artifact->dependency_count; i++) {
        const struct zarc_update_installed *dep = find_installed(policy, artifact->dependencies[i]);
        if (dep == NULL) { why = ZARC_UPDATE_REF_DEPENDENCY; goto refuse; }
        if (!compatible(policy, dep->compatibility)) {
            why = ZARC_UPDATE_REF_DEPENDENCY;
            goto refuse;
        }
    }
    if (refusal != NULL) *refusal = ZARC_UPDATE_ADMITTED;
    return ZARC_OK;

refuse:
    if (refusal != NULL) *refusal = why;
    if (why == ZARC_UPDATE_REF_TARGET || why == ZARC_UPDATE_REF_COMPATIBILITY ||
        why == ZARC_UPDATE_REF_SCHEMA)
        result = ZARC_INCOMPATIBLE;
    return result;
}

enum zarc_result zarc_update_recovery_permit(const struct zarc_update_policy *policy,
    const struct zarc_update_artifact *artifact, enum zarc_update_refusal *refusal)
{
    if (policy == NULL || artifact == NULL) return ZARC_INVALID;
    if (refusal != NULL) *refusal = ZARC_UPDATE_ADMITTED;
    if (!hex_digest(artifact->digest)) {
        if (refusal != NULL) *refusal = ZARC_UPDATE_REF_DIGEST;
        return ZARC_INVALID;
    }
    if (!recovery_listed(policy, artifact->digest)) {
        if (refusal != NULL) *refusal = ZARC_UPDATE_REF_IDENTITY;
        return ZARC_DENIED;
    }
    if (artifact->security_epoch < policy->min_epoch) {
        if (refusal != NULL) *refusal = ZARC_UPDATE_REF_EPOCH;
        return ZARC_DENIED;
    }
    if (!compatible(policy, artifact->compatibility)) {
        if (refusal != NULL) *refusal = ZARC_UPDATE_REF_COMPATIBILITY;
        return ZARC_INCOMPATIBLE;
    }
    if (!schema_rule(policy, artifact->from_schema, artifact->to_schema)) {
        if (refusal != NULL) *refusal = ZARC_UPDATE_REF_SCHEMA;
        return ZARC_INCOMPATIBLE;
    }
    return ZARC_OK;
}

enum zarc_result zarc_update_install(struct zarc_update_unit *unit,
    const struct zarc_update_policy *policy, const struct zarc_update_artifact *artifact,
    struct zarc_update_log *log)
{
    enum zarc_update_refusal refusal = ZARC_UPDATE_ADMITTED;
    if (unit == NULL || policy == NULL || artifact == NULL) return ZARC_INVALID;
    /* Only a settled unit may be re-installed. An activation awaiting health
     * confirmation - ACTIVATED here, HEALTH_PENDING as recorded by a caller -
     * must be resolved by zarc_update_health or zarc_update_restart first, so an
     * interrupted update cannot be papered over by a fresh install (MD-D1-06). */
    if (unit->configured && unit->state != ZARC_UPDATE_EMPTY &&
        unit->state != ZARC_UPDATE_RECOVERED && unit->state != ZARC_UPDATE_FAILED)
        return ZARC_CONFLICT;
    if (zarc_update_admit(policy, artifact, &refusal) != ZARC_OK) {
        if (log != NULL) log->refused++;
        return ZARC_DENIED;
    }
    memset(unit, 0, sizeof(*unit));
    copy_text(unit->identity, ZARC_UPDATE_ID_MAX, artifact->identity);
    copy_text(unit->digest, ZARC_UPDATE_DIGEST_MAX, artifact->digest);
    unit->release = artifact->release;
    unit->schema = artifact->from_schema;
    unit->next_schema = artifact->to_schema;
    unit->state = ZARC_UPDATE_INSTALLED;
    unit->health_confirmed = false;
    unit->configured = true;
    if (log != NULL) log->admitted++;
    return ZARC_OK;
}

enum zarc_result zarc_update_activate(struct zarc_update_unit *unit,
    const struct zarc_update_policy *policy, struct zarc_update_log *log)
{
    uint32_t target;
    if (unit == NULL || policy == NULL || !unit->configured) return ZARC_INVALID;
    if (unit->state != ZARC_UPDATE_INSTALLED) return ZARC_CONFLICT;
    target = unit->next_schema;
    if (target == 0u || !schema_rule(policy, unit->schema, target))
        return ZARC_INCOMPATIBLE;
    unit->schema = target;
    unit->state = ZARC_UPDATE_ACTIVATED;
    unit->health_confirmed = false;
    if (log != NULL) log->activations++;
    return ZARC_OK;
}

enum zarc_result zarc_update_health(struct zarc_update_unit *unit, bool healthy,
    const char *reason)
{
    if (unit == NULL || !unit->configured) return ZARC_INVALID;
    /* ACTIVATED is the state this module produces for an unconfirmed activation;
     * HEALTH_PENDING is the equivalent window as recorded by a caller that lost
     * the process between activation and confirmation. Neither is accepted
     * silently, and no transition in this module assigns HEALTH_PENDING
     * (MD-D1-06). */
    if (unit->state != ZARC_UPDATE_ACTIVATED && unit->state != ZARC_UPDATE_HEALTH_PENDING)
        return ZARC_CONFLICT;
    if (!healthy && !named(reason)) return ZARC_INVALID;
    if (healthy) {
        unit->state = ZARC_UPDATE_ACCEPTED;
        unit->health_confirmed = true;
        unit->disposition[0] = '\0';
        return ZARC_OK;
    }
    unit->state = ZARC_UPDATE_FAILED;
    unit->health_confirmed = false;
    copy_text(unit->disposition, ZARC_UPDATE_ID_MAX, reason);
    return ZARC_UNAVAILABLE;
}

bool zarc_update_accepted(const struct zarc_update_unit *unit)
{
    return unit != NULL && unit->configured && unit->state == ZARC_UPDATE_ACCEPTED &&
        unit->health_confirmed;
}

enum zarc_result zarc_update_restart(struct zarc_update_unit *unit,
    const char *unavailable_disposition, struct zarc_update_log *log)
{
    if (unit == NULL || !unit->configured) return ZARC_INVALID;
    if (unit->state == ZARC_UPDATE_ACCEPTED) return ZARC_OK;
    /* Same accepted-input pair as zarc_update_health: an interrupted activation
     * that a caller recorded as HEALTH_PENDING resolves through this path rather
     * than being reported as an unresolvable state (MD-D1-06). */
    if (unit->state != ZARC_UPDATE_ACTIVATED && unit->state != ZARC_UPDATE_HEALTH_PENDING)
        return ZARC_CONFLICT;
    if (!named(unavailable_disposition)) return ZARC_UNAVAILABLE;
    unit->state = ZARC_UPDATE_RECOVERED;
    unit->health_confirmed = false;
    copy_text(unit->disposition, ZARC_UPDATE_ID_MAX, unavailable_disposition);
    if (log != NULL) log->recoveries++;
    return ZARC_OK;
}
