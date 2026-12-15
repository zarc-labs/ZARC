/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/diagnostic_catalog.h"

#include <string.h>

static struct zarc_catalog_entry *find(struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier)
{
    size_t i;
    for (i = 0; i < catalog->count && i < ZARC_CATALOG_SERVICES; i++)
        if (catalog->entries[i].service == service &&
            catalog->entries[i].identifier == identifier)
            return &catalog->entries[i];
    return NULL;
}

static const struct zarc_catalog_entry *find_const(
    const struct zarc_diagnostic_catalog *catalog, uint16_t service,
    uint16_t identifier)
{
    size_t i;
    for (i = 0; i < catalog->count && i < ZARC_CATALOG_SERVICES; i++)
        if (catalog->entries[i].service == service &&
            catalog->entries[i].identifier == identifier)
            return &catalog->entries[i];
    return NULL;
}

enum zarc_result zarc_catalog_publish(struct zarc_diagnostic_catalog *catalog,
    uint32_t version, uint32_t unsupported_response, uint32_t unavailable_response,
    uint32_t denied_response)
{
    if (catalog == NULL) return ZARC_INVALID;
    if (version == 0u) return ZARC_INVALID;
    /* Without a distinct configured code every outcome would look the same to a
     * tester, so all three are mandatory and they must differ. */
    if (unsupported_response == 0u || unavailable_response == 0u ||
        denied_response == 0u)
        return ZARC_INVALID;
    if (unsupported_response == unavailable_response ||
        unsupported_response == denied_response ||
        unavailable_response == denied_response)
        return ZARC_INVALID;
    if (catalog->published) return ZARC_CONFLICT;
    catalog->version = version;
    catalog->unsupported_response = unsupported_response;
    catalog->unavailable_response = unavailable_response;
    catalog->denied_response = denied_response;
    catalog->published = true;
    return ZARC_OK;
}

enum zarc_result zarc_catalog_add(struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier, enum zarc_diag_semantics semantics,
    enum zarc_diag_session session, uint32_t role_mask, uint32_t response,
    bool read_only)
{
    struct zarc_catalog_entry *slot;
    if (catalog == NULL) return ZARC_INVALID;
    /* A catalog that has not been published has no version to add entries to. */
    if (!catalog->published) return ZARC_UNAVAILABLE;
    if (service == 0u || identifier == 0u) return ZARC_INVALID;
    if ((unsigned)semantics > (unsigned)ZARC_DIAG_IO_CONTROL) return ZARC_INVALID;
    if ((unsigned)session > (unsigned)ZARC_DIAG_SAFETY) return ZARC_INVALID;
    if (role_mask == 0u || response == 0u) return ZARC_INVALID;
    /* A read-only entry cannot carry an effect. */
    if (read_only && semantics != ZARC_DIAG_READ) return ZARC_INVALID;
    if (find(catalog, service, identifier) != NULL) {
        catalog->refusals++;
        return ZARC_CONFLICT;
    }
    if (catalog->count >= ZARC_CATALOG_SERVICES) return ZARC_FULL;
    slot = &catalog->entries[catalog->count];
    memset(slot, 0, sizeof(*slot));
    slot->service = service;
    slot->identifier = identifier;
    slot->semantics = semantics;
    slot->session = session;
    slot->role_mask = role_mask;
    slot->response = response;
    slot->read_only = read_only;
    slot->available = true;
    catalog->count++;
    return ZARC_OK;
}

enum zarc_result zarc_catalog_map(struct zarc_diagnostic_catalog *catalog,
    uint32_t dtc, uint16_t service, uint16_t identifier, uint8_t failure)
{
    struct zarc_catalog_code *slot;
    size_t i;
    if (catalog == NULL) return ZARC_INVALID;
    if (!catalog->published) return ZARC_UNAVAILABLE;
    if (dtc == 0u || failure == 0u) return ZARC_INVALID;
    /* A code that points at no published entry would be unfalsifiable. */
    if (find(catalog, service, identifier) == NULL) {
        catalog->refusals++;
        return ZARC_UNAVAILABLE;
    }
    for (i = 0; i < catalog->code_count && i < ZARC_CATALOG_DTCS; i++)
        if (catalog->codes[i].dtc == dtc) {
            catalog->refusals++;
            return ZARC_CONFLICT;
        }
    if (catalog->code_count >= ZARC_CATALOG_DTCS) return ZARC_FULL;
    slot = &catalog->codes[catalog->code_count];
    memset(slot, 0, sizeof(*slot));
    slot->dtc = dtc;
    slot->service = service;
    slot->identifier = identifier;
    slot->failure = failure;
    catalog->code_count++;
    return ZARC_OK;
}

enum zarc_result zarc_catalog_code(const struct zarc_diagnostic_catalog *catalog,
    uint32_t dtc, struct zarc_catalog_code *out)
{
    size_t i;
    if (catalog == NULL || out == NULL) return ZARC_INVALID;
    if (!catalog->published) return ZARC_UNAVAILABLE;
    for (i = 0; i < catalog->code_count && i < ZARC_CATALOG_DTCS; i++)
        if (catalog->codes[i].dtc == dtc) {
            *out = catalog->codes[i];
            return ZARC_OK;
        }
    return ZARC_UNAVAILABLE;
}

bool zarc_catalog_supported(const struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier)
{
    if (catalog == NULL || !catalog->published) return false;
    return find_const(catalog, service, identifier) != NULL;
}

enum zarc_result zarc_catalog_available(struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier, bool available)
{
    struct zarc_catalog_entry *entry;
    if (catalog == NULL) return ZARC_INVALID;
    if (!catalog->published) return ZARC_UNAVAILABLE;
    entry = find(catalog, service, identifier);
    if (entry == NULL) { catalog->refusals++; return ZARC_UNAVAILABLE; }
    entry->available = available;
    return ZARC_OK;
}

enum zarc_result zarc_catalog_admit(struct zarc_diagnostic_catalog *catalog,
    enum zarc_diag_session session, uint32_t role, uint16_t service,
    uint16_t identifier, uint32_t *response)
{
    const struct zarc_catalog_entry *entry;
    if (catalog == NULL || response == NULL) return ZARC_INVALID;
    if (!catalog->published) return ZARC_UNAVAILABLE;
    if (role == 0u) return ZARC_INVALID;
    if ((unsigned)session > (unsigned)ZARC_DIAG_SAFETY) return ZARC_INVALID;
    entry = find_const(catalog, service, identifier);
    /* An unsupported service is answered with the configured unsupported code
     * rather than being silently ignored. */
    if (entry == NULL) {
        catalog->refusals++;
        *response = catalog->unsupported_response;
        return ZARC_UNKNOWN;
    }
    /* A service that is present but not available is answered with the
     * configured unavailable code. */
    if (!entry->available) {
        catalog->refusals++;
        *response = catalog->unavailable_response;
        return ZARC_UNAVAILABLE;
    }
    /* A request below the declared session is denied, not unavailable. */
    if ((unsigned)session < (unsigned)entry->session) {
        catalog->denials++;
        *response = catalog->denied_response;
        return ZARC_DENIED;
    }
    if ((entry->role_mask & role) == 0u) {
        catalog->denials++;
        *response = catalog->denied_response;
        return ZARC_DENIED;
    }
    *response = entry->response;
    return ZARC_OK;
}
