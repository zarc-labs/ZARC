/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/host_binding.h"

#include <string.h>

static void copy_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0;
    if (cap == 0u) return;
    if (src == NULL) { dst[0] = '\0'; return; }
    while (src[i] != '\0' && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = '\0';
}

static bool named(const char *text) { return text != NULL && text[0] != '\0'; }

static bool one_bit(uint32_t value) { return value != 0u && (value & (value - 1u)) == 0u; }

enum zarc_result zarc_vhal_pin(struct zarc_vhal_binding *binding,
    const char *release, const char *backend, const char *interface_revision)
{
    if (binding == NULL) return ZARC_INVALID;
    if (!named(release) || strlen(release) >= ZARC_HOST_BINDING_NAME_MAX) return ZARC_INVALID;
    if (!named(backend) || strlen(backend) >= ZARC_HOST_BINDING_NAME_MAX) return ZARC_INVALID;
    if (!named(interface_revision) ||
        strlen(interface_revision) >= ZARC_HOST_BINDING_NAME_MAX) return ZARC_INVALID;
    /* Re-pinning against another release drops mappings taken against the old
     * one; they were never evaluated against the new pin. */
    binding->property_count = 0u;
    memset(binding->properties, 0, sizeof(binding->properties));
    copy_text(binding->release, ZARC_HOST_BINDING_NAME_MAX, release);
    copy_text(binding->backend, ZARC_HOST_BINDING_NAME_MAX, backend);
    copy_text(binding->interface_revision, ZARC_HOST_BINDING_NAME_MAX, interface_revision);
    binding->pinned = true;
    return ZARC_OK;
}

enum zarc_result zarc_vhal_property_add(struct zarc_vhal_binding *binding,
    uint32_t id, uint32_t access_mask, uint32_t power_mask)
{
    size_t i;
    if (binding == NULL || !binding->pinned) return ZARC_INVALID;
    if (id == 0u || access_mask == 0u || power_mask == 0u) return ZARC_INVALID;
    if ((access_mask & ~(uint32_t)(ZARC_VHAL_READ | ZARC_VHAL_WRITE)) != 0u) return ZARC_INVALID;
    for (i = 0; i < binding->property_count && i < ZARC_VHAL_PROPERTIES; i++)
        if (binding->properties[i].id == id) return ZARC_CONFLICT;
    if (binding->property_count >= ZARC_VHAL_PROPERTIES) return ZARC_FULL;
    binding->properties[binding->property_count].id = id;
    binding->properties[binding->property_count].access_mask = access_mask;
    binding->properties[binding->property_count].power_mask = power_mask;
    binding->properties[binding->property_count].registered = true;
    binding->property_count++;
    return ZARC_OK;
}

enum zarc_result zarc_vhal_map(const struct zarc_vhal_binding *binding,
    uint32_t id, enum zarc_vhal_access access, unsigned power_state,
    enum zarc_vhal_availability *availability)
{
    size_t i;
    if (binding == NULL || availability == NULL) return ZARC_INVALID;
    if (!binding->pinned) return ZARC_INVALID;
    if (power_state >= 32u) return ZARC_INVALID;
    if (!one_bit((uint32_t)access)) return ZARC_INVALID;
    for (i = 0; i < binding->property_count && i < ZARC_VHAL_PROPERTIES; i++) {
        if (binding->properties[i].id != id) continue;
        if ((binding->properties[i].access_mask & (uint32_t)access) == 0u) {
            *availability = ZARC_VHAL_UNAVAILABLE;
            return ZARC_DENIED;
        }
        if ((binding->properties[i].power_mask & (1u << power_state)) == 0u) {
            *availability = ZARC_VHAL_UNAVAILABLE;
            return ZARC_UNAVAILABLE;
        }
        *availability = ZARC_VHAL_AVAILABLE;
        return ZARC_OK;
    }
    /* An unmapped property is rejected as unsupported rather than guessed. */
    *availability = ZARC_VHAL_NOT_SUPPORTED;
    return ZARC_UNAVAILABLE;
}

static struct zarc_sdv_service *find_service(struct zarc_sdv_binding *binding,
    const char *service)
{
    size_t i;
    for (i = 0; i < binding->service_count && i < ZARC_SDV_SERVICES; i++)
        if (strcmp(binding->services[i].name, service) == 0)
            return &binding->services[i];
    return NULL;
}

enum zarc_result zarc_sdv_register(struct zarc_sdv_binding *binding,
    const char *service)
{
    struct zarc_sdv_service *slot;
    if (binding == NULL) return ZARC_INVALID;
    if (!named(service) || strlen(service) >= ZARC_HOST_BINDING_NAME_MAX) return ZARC_INVALID;
    if (find_service(binding, service) != NULL) return ZARC_CONFLICT;
    if (binding->service_count >= ZARC_SDV_SERVICES) return ZARC_FULL;
    slot = &binding->services[binding->service_count];
    memset(slot, 0, sizeof(*slot));
    copy_text(slot->name, ZARC_HOST_BINDING_NAME_MAX, service);
    slot->registered = true;
    binding->service_count++;
    return ZARC_OK;
}

enum zarc_result zarc_sdv_report(struct zarc_sdv_binding *binding,
    const char *service, bool service_up, bool physical_up)
{
    struct zarc_sdv_service *slot;
    if (binding == NULL || !named(service)) return ZARC_INVALID;
    slot = find_service(binding, service);
    if (slot == NULL) {
        binding->refusals++;
        return ZARC_UNAVAILABLE;
    }
    slot->service_up = service_up;
    slot->physical_up = physical_up;
    return ZARC_OK;
}

enum zarc_result zarc_sdv_readiness(const struct zarc_sdv_binding *binding,
    const char *service, enum zarc_sdv_readiness *readiness)
{
    size_t i;
    if (binding == NULL || readiness == NULL || !named(service)) return ZARC_INVALID;
    for (i = 0; i < binding->service_count && i < ZARC_SDV_SERVICES; i++) {
        const struct zarc_sdv_service *slot = &binding->services[i];
        if (!slot->registered || strcmp(slot->name, service) != 0) continue;
        if (slot->service_up && slot->physical_up) *readiness = ZARC_SDV_READY;
        else if (slot->service_up) *readiness = ZARC_SDV_SERVICE_ONLY;
        else if (slot->physical_up) *readiness = ZARC_SDV_PHYSICAL_ONLY;
        else *readiness = ZARC_SDV_DOWN;
        return ZARC_OK;
    }
    return ZARC_UNAVAILABLE;
}

static bool same_identity(const struct zarc_someip_identity *left,
    const struct zarc_someip_identity *right)
{
    return left->service_id == right->service_id &&
        left->instance_id == right->instance_id &&
        left->member_id == right->member_id &&
        left->major_version == right->major_version &&
        left->minor_version == right->minor_version &&
        left->kind == right->kind;
}

enum zarc_result zarc_someip_declare(struct zarc_someip_binding *binding,
    const struct zarc_someip_identity *identity)
{
    size_t i;
    if (binding == NULL || identity == NULL) return ZARC_INVALID;
    if (identity->service_id == 0u || identity->instance_id == 0u ||
        identity->member_id == 0u) return ZARC_INVALID;
    if (identity->major_version == 0u) return ZARC_INVALID;
    if ((unsigned)identity->kind > (unsigned)ZARC_SOMEIP_EVENT) return ZARC_INVALID;
    /* Only an approved fixture may become the pinned binding. */
    if (!identity->approved) {
        binding->refusals++;
        return ZARC_DENIED;
    }
    for (i = 0; i < binding->identity_count && i < ZARC_SOMEIP_IDS; i++)
        if (same_identity(&binding->identities[i], identity)) return ZARC_CONFLICT;
    if (binding->identity_count >= ZARC_SOMEIP_IDS) return ZARC_FULL;
    binding->identities[binding->identity_count] = *identity;
    binding->identity_count++;
    return ZARC_OK;
}

enum zarc_result zarc_someip_verify(const struct zarc_someip_binding *binding,
    const struct zarc_someip_identity *peer,
    enum zarc_someip_mismatch *mismatch)
{
    size_t i;
    bool same_service = false;
    bool same_kind = false;
    if (binding == NULL || peer == NULL || mismatch == NULL) return ZARC_INVALID;
    *mismatch = ZARC_SOMEIP_MATCH;

    for (i = 0; i < binding->identity_count && i < ZARC_SOMEIP_IDS; i++)
        if (same_identity(&binding->identities[i], peer)) return ZARC_OK;

    /* Report the most specific difference the pinned fixtures can explain. */
    for (i = 0; i < binding->identity_count && i < ZARC_SOMEIP_IDS; i++) {
        const struct zarc_someip_identity *candidate = &binding->identities[i];
        if (candidate->service_id != peer->service_id) continue;
        same_service = true;
        if (candidate->kind != peer->kind) continue;
        same_kind = true;
        if (candidate->member_id != peer->member_id) continue;
        if (candidate->instance_id != peer->instance_id) {
            *mismatch = ZARC_SOMEIP_INSTANCE_MISMATCH;
        } else if (candidate->major_version != peer->major_version) {
            *mismatch = ZARC_SOMEIP_MAJOR_MISMATCH;
        } else if (candidate->minor_version != peer->minor_version) {
            *mismatch = ZARC_SOMEIP_MINOR_MISMATCH;
        }
        return ZARC_INCOMPATIBLE;
    }
    if (same_kind) *mismatch = ZARC_SOMEIP_MEMBER_MISMATCH;
    else if (same_service) *mismatch = ZARC_SOMEIP_KIND_MISMATCH;
    else *mismatch = ZARC_SOMEIP_SERVICE_MISMATCH;
    return ZARC_INCOMPATIBLE;
}

enum zarc_result zarc_vhal_power_rule_add(struct zarc_vhal_power_binding *binding,
    uint32_t property, enum zarc_vhal_direction direction,
    uint32_t allowed_states, uint32_t allowed_cases, uint32_t allowed_parameters)
{
    size_t i;
    struct zarc_vhal_power_rule *slot;
    uint32_t known_cases = (1u << ZARC_POWER_SET) | (1u << ZARC_POWER_CANCEL) |
        (1u << ZARC_POWER_POSTPONE);
    if (binding == NULL) return ZARC_INVALID;
    if (property == 0u || allowed_states == 0u) return ZARC_INVALID;
    if ((unsigned)direction > (unsigned)ZARC_VHAL_REPORT) return ZARC_INVALID;
    if (allowed_cases == 0u || (allowed_cases & ~known_cases) != 0u) return ZARC_INVALID;
    /* A set carries a parameter, so a rule that permits it must permit one. */
    if ((allowed_cases & (1u << ZARC_POWER_SET)) != 0u && allowed_parameters == 0u)
        return ZARC_INVALID;
    for (i = 0; i < binding->rule_count && i < ZARC_VHAL_POWER_RULES; i++)
        if (binding->rules[i].property == property &&
            binding->rules[i].direction == direction) return ZARC_CONFLICT;
    if (binding->rule_count >= ZARC_VHAL_POWER_RULES) return ZARC_FULL;
    slot = &binding->rules[binding->rule_count];
    slot->property = property;
    slot->direction = direction;
    slot->allowed_states = allowed_states;
    slot->allowed_cases = allowed_cases;
    slot->allowed_parameters = allowed_parameters;
    slot->registered = true;
    binding->rule_count++;
    return ZARC_OK;
}

enum zarc_result zarc_vhal_power_admit(struct zarc_vhal_power_binding *binding,
    uint32_t property, enum zarc_vhal_direction direction,
    enum zarc_vhal_power_case power_case, unsigned power_state,
    uint32_t parameter, enum zarc_vhal_verdict *verdict)
{
    size_t i;
    const struct zarc_vhal_power_rule *rule = NULL;
    bool known_property = false;
    if (binding == NULL || verdict == NULL) return ZARC_INVALID;
    if (power_state >= 32u) return ZARC_INVALID;
    if ((unsigned)power_case > (unsigned)ZARC_POWER_POSTPONE) return ZARC_INVALID;
    if ((unsigned)direction > (unsigned)ZARC_VHAL_REPORT) return ZARC_INVALID;
    for (i = 0; i < binding->rule_count && i < ZARC_VHAL_POWER_RULES; i++) {
        const struct zarc_vhal_power_rule *candidate = &binding->rules[i];
        if (!candidate->registered || candidate->property != property) continue;
        known_property = true;
        if (candidate->direction == direction) { rule = candidate; break; }
    }
    if (rule == NULL) {
        *verdict = known_property ? ZARC_VHAL_DIRECTION_REFUSED : ZARC_VHAL_UNSUPPORTED;
        binding->verdicts[known_property ? ZARC_VHAL_DIRECTION_REFUSED
            : ZARC_VHAL_UNSUPPORTED]++;
        return known_property ? ZARC_DENIED : ZARC_UNAVAILABLE;
    }
    if ((rule->allowed_cases & (1u << (unsigned)power_case)) == 0u) {
        *verdict = ZARC_VHAL_UNSUPPORTED;
        binding->verdicts[ZARC_VHAL_UNSUPPORTED]++;
        return ZARC_DENIED;
    }
    if ((rule->allowed_states & (1u << power_state)) == 0u) {
        *verdict = ZARC_VHAL_STATE_REFUSED;
        binding->verdicts[ZARC_VHAL_STATE_REFUSED]++;
        return ZARC_DENIED;
    }
    if (power_case == ZARC_POWER_SET) {
        if (!one_bit(parameter) || (rule->allowed_parameters & parameter) == 0u) {
            *verdict = ZARC_VHAL_PARAMETER_REFUSED;
            binding->verdicts[ZARC_VHAL_PARAMETER_REFUSED]++;
            return ZARC_INVALID;
        }
    }
    *verdict = ZARC_VHAL_PERMITTED;
    binding->verdicts[ZARC_VHAL_PERMITTED]++;
    return ZARC_OK;
}
