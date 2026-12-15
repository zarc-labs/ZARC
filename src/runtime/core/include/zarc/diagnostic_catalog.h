/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DIAGNOSTIC_CATALOG_H
#define ZARC_DIAGNOSTIC_CATALOG_H
#include "zarc/core.h"

#ifdef __cplusplus
extern "C" {
#endif
/* Candidate versioned diagnostic service catalog (ZARC-ADOPT-017).
 *
 * The catalog is published once with its own version and its configured
 * response codes, so a tester never has to infer what an unsupported service, an
 * unavailable service or a denied service looks like: each outcome has a code
 * the integration chose and can be compared against an approved machine-readable
 * tester input.
 *
 * Every entry names the service and data identifier it covers, its semantics,
 * the minimum diagnostic session, the authorized roles and the positive
 * response code. An entry that claims to be read only but carries a writing or
 * routine semantic is not a catalog entry. A request needs both the session and
 * the role the entry declares, and diagnostic codes map onto the same entries,
 * so a code cannot point at a service that was never published.
 *
 * The catalog is data, not a session: diagnostic session and transport behaviour
 * are verified independently. No I/O. */

#define ZARC_CATALOG_SERVICES 8u
#define ZARC_CATALOG_DTCS 6u

enum zarc_diag_session {
    ZARC_DIAG_DEFAULT = 0,
    ZARC_DIAG_EXTENDED,
    ZARC_DIAG_PROGRAMMING,
    ZARC_DIAG_SAFETY
};

enum zarc_diag_semantics {
    ZARC_DIAG_READ = 0,
    ZARC_DIAG_WRITE,
    ZARC_DIAG_ROUTINE,
    ZARC_DIAG_IO_CONTROL
};

struct zarc_catalog_entry {
    uint16_t service;
    uint16_t identifier;
    uint32_t response;
    uint32_t role_mask;
    enum zarc_diag_semantics semantics;
    enum zarc_diag_session session;
    bool read_only;
    bool available;
};

struct zarc_catalog_code {
    uint32_t dtc;
    uint16_t service;
    uint16_t identifier;
    uint8_t failure;
};

struct zarc_diagnostic_catalog {
    struct zarc_catalog_entry entries[ZARC_CATALOG_SERVICES];
    struct zarc_catalog_code codes[ZARC_CATALOG_DTCS];
    uint8_t count;
    uint8_t code_count;
    uint32_t version;
    uint32_t unsupported_response;
    uint32_t unavailable_response;
    uint32_t denied_response;
    uint32_t refusals;
    uint32_t denials;
    bool published;
};

/* The version and the three configured responses are installed once, because a
 * tester that already read one version must not silently see another. */
enum zarc_result zarc_catalog_publish(struct zarc_diagnostic_catalog *catalog,
    uint32_t version, uint32_t unsupported_response, uint32_t unavailable_response,
    uint32_t denied_response);
/* A service and identifier pair appears once, and its declared semantics have to
 * agree with its read-only claim. */
enum zarc_result zarc_catalog_add(struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier, enum zarc_diag_semantics semantics,
    enum zarc_diag_session session, uint32_t role_mask, uint32_t response,
    bool read_only);
/* A diagnostic code maps onto a published entry, so the mapping can never point
 * at a service the integration does not expose. */
enum zarc_result zarc_catalog_map(struct zarc_diagnostic_catalog *catalog,
    uint32_t dtc, uint16_t service, uint16_t identifier, uint8_t failure);
enum zarc_result zarc_catalog_code(const struct zarc_diagnostic_catalog *catalog,
    uint32_t dtc, struct zarc_catalog_code *out);
/* An entry whose backing service is not currently available keeps its place in
 * the catalog but answers with the configured unavailable code. */
enum zarc_result zarc_catalog_available(struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier, bool available);
/* Admits a request against one entry and always publishes the response code the
 * outcome corresponds to: the positive code, or the configured unsupported,
 * unavailable or denied code. */
enum zarc_result zarc_catalog_admit(struct zarc_diagnostic_catalog *catalog,
    enum zarc_diag_session session, uint32_t role, uint16_t service,
    uint16_t identifier, uint32_t *response);
bool zarc_catalog_supported(const struct zarc_diagnostic_catalog *catalog,
    uint16_t service, uint16_t identifier);
#ifdef __cplusplus
}
#endif
#endif
