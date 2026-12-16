/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/access_policy.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static const struct zarc_access_object *find_object(const struct zarc_access_policy *policy,
    uint32_t id)
{
    size_t i;
    for (i = 0; i < policy->object_count && i < ZARC_ACCESS_OBJECTS; i++)
        if (policy->objects[i].id == id) return &policy->objects[i];
    return NULL;
}

enum zarc_result zarc_access_object_add(struct zarc_access_policy *policy, uint32_t id,
    const char *name, const char *classification, enum zarc_access_scope scope)
{
    struct zarc_access_object *object;
    if (policy == NULL || !named(name) || !named(classification)) return ZARC_INVALID;
    if (scope < 0 || scope >= ZARC_SCOPE_COUNT) return ZARC_INVALID;
    if (policy->object_count >= ZARC_ACCESS_OBJECTS) return ZARC_FULL;
    if (find_object(policy, id) != NULL) return ZARC_CONFLICT;
    object = &policy->objects[policy->object_count];
    memset(object, 0, sizeof(*object));
    object->id = id;
    copy_text(object->name, ZARC_ACCESS_NAME_MAX, name);
    copy_text(object->classification, ZARC_ACCESS_NAME_MAX, classification);
    object->scope = scope;
    policy->object_count++;
    return ZARC_OK;
}

enum zarc_result zarc_access_grant_add(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, uint32_t operations, enum zarc_access_scope scope)
{
    struct zarc_access_grant *grant;
    if (policy == NULL) return ZARC_INVALID;
    if (find_object(policy, object) == NULL) return ZARC_INVALID;
    if (scope < 0 || scope >= ZARC_SCOPE_COUNT) return ZARC_INVALID;
    if (operations == 0u ||
        (operations & ~((1u << ZARC_OP_OPERATION_COUNT) - 1u)) != 0u) return ZARC_INVALID;
    if (policy->grant_count >= ZARC_ACCESS_GRANTS) return ZARC_FULL;
    grant = &policy->grants[policy->grant_count];
    memset(grant, 0, sizeof(*grant));
    grant->role = role;
    grant->object = object;
    grant->operations = operations;
    grant->scope = scope;
    policy->grant_count++;
    return ZARC_OK;
}

enum zarc_result zarc_access_complete(const struct zarc_access_policy *policy,
    uint32_t *unclassified_mask)
{
    size_t i, j;
    uint32_t mask = 0u;
    if (policy == NULL) return ZARC_INVALID;
    if (unclassified_mask != NULL) *unclassified_mask = 0u;
    if (policy->object_count == 0u) return ZARC_INVALID;
    for (i = 0; i < policy->object_count; i++) {
        bool granted = false;
        if (!named(policy->objects[i].classification)) mask |= 1u << i;
        for (j = 0; j < policy->grant_count; j++) {
            if (policy->grants[j].object == policy->objects[i].id &&
                (policy->grants[j].operations & (1u << ZARC_OP_READ_OBSERVATION)) != 0u)
                granted = true;
        }
        if (!granted) mask |= 1u << i;
    }
    if (unclassified_mask != NULL) *unclassified_mask = mask;
    return mask == 0u ? ZARC_OK : ZARC_DENIED;
}

static enum zarc_result decide(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object_id, enum zarc_access_operation operation,
    enum zarc_access_scope caller_scope, bool *may_disclose)
{
    const struct zarc_access_object *object;
    size_t i;
    if (policy == NULL) return ZARC_INVALID;
    if (may_disclose != NULL) *may_disclose = false;
    if (operation < 0 || operation >= ZARC_OP_OPERATION_COUNT)
        return ZARC_INVALID;
    if (caller_scope < 0 || caller_scope >= ZARC_SCOPE_COUNT) return ZARC_INVALID;
    object = find_object(policy, object_id);
    if (object == NULL) { policy->denials++; return ZARC_UNAVAILABLE; }
    for (i = 0; i < policy->grant_count && i < ZARC_ACCESS_GRANTS; i++) {
        const struct zarc_access_grant *grant = &policy->grants[i];
        if (grant->role != role || grant->object != object_id) continue;
        if ((grant->operations & (1u << operation)) == 0u) continue;
        if (grant->scope > caller_scope) continue;
        if (grant->scope < object->scope) continue;
        if (may_disclose != NULL) *may_disclose = true;
        policy->disclosures++;
        return ZARC_OK;
    }
    policy->denials++;
    return ZARC_DENIED;
}

enum zarc_result zarc_access_check(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, enum zarc_access_operation operation,
    enum zarc_access_scope caller_scope, bool *may_disclose)
{
    return decide(policy, role, object, operation, caller_scope, may_disclose);
}

enum zarc_result zarc_access_authorize(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, enum zarc_access_operation operation,
    enum zarc_access_scope caller_scope, bool intent_approved, bool *permitted)
{
    bool disclose = false;
    enum zarc_result result;
    if (permitted != NULL) *permitted = false;
    if (!intent_approved) return ZARC_DENIED;
    result = decide(policy, role, object, operation, caller_scope, &disclose);
    if (result != ZARC_OK) return result;
    if (permitted != NULL) *permitted = true;
    return ZARC_OK;
}

enum zarc_result zarc_data_declare_purpose(struct zarc_data_policy *policy,
    const char *purpose)
{
    if (policy == NULL || !named(purpose)) return ZARC_INVALID;
    if (policy->purpose_count >= ZARC_ACCESS_PURPOSES) return ZARC_FULL;
    copy_text(policy->purposes[policy->purpose_count], ZARC_ACCESS_NAME_MAX, purpose);
    policy->purpose_count++;
    return ZARC_OK;
}

enum zarc_result zarc_data_admit(struct zarc_data_policy *policy,
    const struct zarc_data_record *record)
{
    size_t i;
    bool purpose_known = false;
    if (policy == NULL || record == NULL) return ZARC_INVALID;
    if (!named(record->owner)) { policy->refused++; return ZARC_DENIED; }
    for (i = 0; i < policy->purpose_count && i < ZARC_ACCESS_PURPOSES; i++)
        if (strcmp(policy->purposes[i], record->purpose) == 0) purpose_known = true;
    if (!purpose_known) { policy->refused++; return ZARC_DENIED; }
    if (record->retention_ms == 0u || record->retention_ms > policy->max_retention_ms) {
        policy->refused++;
        return ZARC_DENIED;
    }
    policy->admitted++;
    return ZARC_OK;
}

bool zarc_data_expired(const struct zarc_data_record *record, uint32_t now_ms)
{
    if (record == NULL || record->state == ZARC_DATA_DELETED) return false;
    return now_ms - record->created_ms > record->retention_ms;
}

enum zarc_result zarc_data_dispose(struct zarc_data_policy *policy,
    struct zarc_data_record *record, uint32_t now_ms)
{
    if (policy == NULL || record == NULL) return ZARC_INVALID;
    if (!zarc_data_expired(record, now_ms)) return ZARC_CONFLICT;
    if (policy->deletion_available) {
        record->state = ZARC_DATA_DELETED;
        record->owner[0] = '\0';
    } else {
        /* No deletion method: anonymize and keep the retention outcome visible. */
        record->state = ZARC_DATA_ANONYMIZED;
        record->owner[0] = '\0';
    }
    policy->disposed++;
    return ZARC_OK;
}
