/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_HOST_BINDING_H
#define ZARC_HOST_BINDING_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate host binding contract (ZARC-HOST-004/005/006/009).
 *
 * The binding records which host release it was pinned to, which properties and
 * identifiers were approved, and it answers per request whether the approved
 * mapping permits it. Service readiness and physical readiness are reported
 * separately, never collapsed into one flag. Nothing here talks to a host. */

#define ZARC_HOST_BINDING_NAME_MAX 24u
#define ZARC_VHAL_PROPERTIES 8u
#define ZARC_VHAL_POWER_RULES 8u
#define ZARC_SDV_SERVICES 8u
#define ZARC_SOMEIP_IDS 8u

/* ZARC-HOST-004: property and power semantics preserved in VHAL mappings. The
 * pin is recorded so a mapping is never evaluated against an unknown release. */
enum zarc_vhal_access { ZARC_VHAL_READ = 1u << 0, ZARC_VHAL_WRITE = 1u << 1 };

enum zarc_vhal_availability {
    ZARC_VHAL_AVAILABLE = 0,
    ZARC_VHAL_UNAVAILABLE,
    ZARC_VHAL_NOT_SUPPORTED
};

struct zarc_vhal_property {
    uint32_t id;
    uint32_t access_mask;
    uint32_t power_mask;
    bool registered;
};

struct zarc_vhal_binding {
    char release[ZARC_HOST_BINDING_NAME_MAX];
    char backend[ZARC_HOST_BINDING_NAME_MAX];
    char interface_revision[ZARC_HOST_BINDING_NAME_MAX];
    struct zarc_vhal_property properties[ZARC_VHAL_PROPERTIES];
    uint8_t property_count;
    uint32_t refusals;
    bool pinned;
};

enum zarc_result zarc_vhal_pin(struct zarc_vhal_binding *binding,
    const char *release, const char *backend, const char *interface_revision);
enum zarc_result zarc_vhal_property_add(struct zarc_vhal_binding *binding,
    uint32_t id, uint32_t access_mask, uint32_t power_mask);
/* An unmapped property is rejected explicitly as not supported; an allocated
 * property that is unusable in this power state reports unavailable. */
enum zarc_result zarc_vhal_map(const struct zarc_vhal_binding *binding,
    uint32_t id, enum zarc_vhal_access access, unsigned power_state,
    enum zarc_vhal_availability *availability);

/* ZARC-HOST-005: service readiness and physical readiness stay distinct. */
enum zarc_sdv_readiness {
    ZARC_SDV_READY = 0,
    ZARC_SDV_SERVICE_ONLY,
    ZARC_SDV_PHYSICAL_ONLY,
    ZARC_SDV_DOWN
};

struct zarc_sdv_service {
    char name[ZARC_HOST_BINDING_NAME_MAX];
    bool service_up;
    bool physical_up;
    bool registered;
};

struct zarc_sdv_binding {
    struct zarc_sdv_service services[ZARC_SDV_SERVICES];
    uint8_t service_count;
    uint32_t refusals;
};

enum zarc_result zarc_sdv_register(struct zarc_sdv_binding *binding,
    const char *service);
enum zarc_result zarc_sdv_report(struct zarc_sdv_binding *binding,
    const char *service, bool service_up, bool physical_up);
enum zarc_result zarc_sdv_readiness(const struct zarc_sdv_binding *binding,
    const char *service, enum zarc_sdv_readiness *readiness);

/* ZARC-HOST-006: approved service, method, event, instance and version
 * identifiers for the selected SOME/IP binding, verified by an independent
 * peer against the same pinned fixtures. */
enum zarc_someip_kind {
    ZARC_SOMEIP_SERVICE = 0,
    ZARC_SOMEIP_METHOD = 1,
    ZARC_SOMEIP_EVENT = 2
};

enum zarc_someip_mismatch {
    ZARC_SOMEIP_MATCH = 0,
    ZARC_SOMEIP_SERVICE_MISMATCH,
    ZARC_SOMEIP_INSTANCE_MISMATCH,
    ZARC_SOMEIP_MAJOR_MISMATCH,
    ZARC_SOMEIP_MINOR_MISMATCH,
    ZARC_SOMEIP_MEMBER_MISMATCH,
    ZARC_SOMEIP_KIND_MISMATCH
};

struct zarc_someip_identity {
    uint16_t service_id;
    uint16_t instance_id;
    uint16_t member_id;
    uint8_t major_version;
    uint8_t minor_version;
    enum zarc_someip_kind kind;
    bool approved;
};

struct zarc_someip_binding {
    struct zarc_someip_identity identities[ZARC_SOMEIP_IDS];
    uint8_t identity_count;
    uint32_t refusals;
};

enum zarc_result zarc_someip_declare(struct zarc_someip_binding *binding,
    const struct zarc_someip_identity *identity);
/* Reports the first differing identifier so a peer rejection is actionable. */
enum zarc_result zarc_someip_verify(const struct zarc_someip_binding *binding,
    const struct zarc_someip_identity *peer,
    enum zarc_someip_mismatch *mismatch);

/* ZARC-HOST-009: VHAL power request/report direction and state-dependent
 * parameters, with cancel and postpone cases decided by the pinned rule. */
enum zarc_vhal_direction { ZARC_VHAL_REQUEST = 0, ZARC_VHAL_REPORT = 1 };
enum zarc_vhal_power_case { ZARC_POWER_SET = 0, ZARC_POWER_CANCEL = 1, ZARC_POWER_POSTPONE = 2 };

enum zarc_vhal_verdict {
    ZARC_VHAL_PERMITTED = 0,
    ZARC_VHAL_UNSUPPORTED,
    ZARC_VHAL_DIRECTION_REFUSED,
    ZARC_VHAL_STATE_REFUSED,
    ZARC_VHAL_PARAMETER_REFUSED
};

struct zarc_vhal_power_rule {
    uint32_t property;
    enum zarc_vhal_direction direction;
    uint32_t allowed_states;
    uint32_t allowed_cases;      /* 1u << case */
    uint32_t allowed_parameters;
    bool registered;
};

struct zarc_vhal_power_binding {
    struct zarc_vhal_power_rule rules[ZARC_VHAL_POWER_RULES];
    uint8_t rule_count;
    uint32_t verdicts[5];
};

enum zarc_result zarc_vhal_power_rule_add(struct zarc_vhal_power_binding *binding,
    uint32_t property, enum zarc_vhal_direction direction,
    uint32_t allowed_states, uint32_t allowed_cases, uint32_t allowed_parameters);
enum zarc_result zarc_vhal_power_admit(struct zarc_vhal_power_binding *binding,
    uint32_t property, enum zarc_vhal_direction direction,
    enum zarc_vhal_power_case power_case, unsigned power_state,
    uint32_t parameter, enum zarc_vhal_verdict *verdict);
#ifdef __cplusplus
}
#endif
#endif
