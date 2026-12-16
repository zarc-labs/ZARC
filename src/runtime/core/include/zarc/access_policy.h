/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_ACCESS_POLICY_H
#define ZARC_ACCESS_POLICY_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Authorized intents, object access classification and personal/sensitive data
 * handling (ZARC-ASR-004, ZARC-ASR-029, ZARC-ADOPT-029).
 *
 * Every exposed engineering object is registered with a scope and a
 * classification, and an operation is permitted only through a grant that
 * covers the requesting role, the object and the operation. A grant whose scope
 * is narrower than the object's scope is refused, so an own-scope caller can
 * never observe fleet or cross-customer data. A refused or unavailable check
 * reports no content at all: the caller receives no disclosure right and the
 * denial is counted.
 *
 * Collected personal or sensitive data is admitted only for a declared purpose
 * with an accountable owner and a retention bound inside the approved maximum;
 * an expired record is disposed of by deletion or anonymization with a recorded
 * disposition.
 *
 * No heap. The caller authenticates the principal; the wire identity is never
 * proof. */

#define ZARC_ACCESS_NAME_MAX 33
#define ZARC_ACCESS_OBJECTS 8
#define ZARC_ACCESS_GRANTS 8
#define ZARC_ACCESS_PURPOSES 4
#define ZARC_ACCESS_RECORDS 4

enum zarc_access_scope {
    ZARC_SCOPE_OWN,
    ZARC_SCOPE_FLEET,
    ZARC_SCOPE_CROSS_CUSTOMER,
    ZARC_SCOPE_COUNT
};
enum zarc_access_operation {
    ZARC_OP_READ_OBSERVATION,
    ZARC_OP_WRITE_CONFIGURATION,
    ZARC_OP_CREDENTIAL,
    ZARC_OP_OPERATION_COUNT
};
enum zarc_data_state { ZARC_DATA_ACTIVE, ZARC_DATA_ANONYMIZED, ZARC_DATA_DELETED };

struct zarc_access_object {
    uint32_t id;
    char name[ZARC_ACCESS_NAME_MAX];
    char classification[ZARC_ACCESS_NAME_MAX];
    enum zarc_access_scope scope;
};
struct zarc_access_grant {
    uint32_t role;
    uint32_t object;
    uint32_t operations;   /* bit mask of enum zarc_access_operation */
    enum zarc_access_scope scope;
};
struct zarc_access_policy {
    struct zarc_access_object objects[ZARC_ACCESS_OBJECTS];
    size_t object_count;
    struct zarc_access_grant grants[ZARC_ACCESS_GRANTS];
    size_t grant_count;
    uint32_t denials, disclosures;
};
struct zarc_data_record {
    char owner[ZARC_ACCESS_NAME_MAX];
    char purpose[ZARC_ACCESS_NAME_MAX];
    uint32_t created_ms, retention_ms;
    enum zarc_data_state state;
};
struct zarc_data_policy {
    char purposes[ZARC_ACCESS_PURPOSES][ZARC_ACCESS_NAME_MAX];
    size_t purpose_count;
    uint32_t max_retention_ms;
    bool deletion_available;
    uint32_t admitted, refused, disposed;
};

enum zarc_result zarc_access_object_add(struct zarc_access_policy *policy, uint32_t id,
    const char *name, const char *classification, enum zarc_access_scope scope);
enum zarc_result zarc_access_grant_add(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, uint32_t operations, enum zarc_access_scope scope);
/* Every registered object must carry a classification and at least one grant. */
enum zarc_result zarc_access_complete(const struct zarc_access_policy *policy,
    uint32_t *unclassified_mask);
/* Authorization check. A grant must exist for the role, object and operation,
 * and the caller scope must reach the object scope. On refusal
 * may_disclose is false and no content is returned. */
enum zarc_result zarc_access_check(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, enum zarc_access_operation operation,
    enum zarc_access_scope caller_scope, bool *may_disclose);
/* An unapproved intent never changes state, whatever the role grants. */
enum zarc_result zarc_access_authorize(struct zarc_access_policy *policy, uint32_t role,
    uint32_t object, enum zarc_access_operation operation,
    enum zarc_access_scope caller_scope, bool intent_approved, bool *permitted);

/* Data minimization: purpose must be approved, the owner accountable, the
 * retention inside the maximum, and sensitive records require an available
 * deletion method. */
enum zarc_result zarc_data_declare_purpose(struct zarc_data_policy *policy,
    const char *purpose);
enum zarc_result zarc_data_admit(struct zarc_data_policy *policy,
    const struct zarc_data_record *record);
bool zarc_data_expired(const struct zarc_data_record *record, uint32_t now_ms);
/* Disposal is deletion when available, otherwise anonymization; the resulting
 * state is reported. */
enum zarc_result zarc_data_dispose(struct zarc_data_policy *policy,
    struct zarc_data_record *record, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif
