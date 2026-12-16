/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/diagnostic_catalog.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

#define RESP_UNSUPPORTED 0x11u
#define RESP_UNAVAILABLE 0x22u
#define RESP_DENIED 0x33u

static void prepare(struct zarc_diagnostic_catalog *catalog)
{
    memset(catalog, 0, sizeof(*catalog));
    CHECK(zarc_catalog_publish(catalog, 3u, RESP_UNSUPPORTED, RESP_UNAVAILABLE,
        RESP_DENIED) == ZARC_OK);
    CHECK(zarc_catalog_add(catalog, 0x22u, 0xF190u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT,
        1u, 0x62u, true) == ZARC_OK);
    CHECK(zarc_catalog_add(catalog, 0x2Eu, 0x0100u, ZARC_DIAG_WRITE,
        ZARC_DIAG_EXTENDED, 2u, 0x6Eu, false) == ZARC_OK);
    CHECK(zarc_catalog_add(catalog, 0x31u, 0x0201u, ZARC_DIAG_ROUTINE,
        ZARC_DIAG_PROGRAMMING, 4u, 0x71u, false) == ZARC_OK);
}

static void test_publication(void)
{
    struct zarc_diagnostic_catalog catalog;
    memset(&catalog, 0, sizeof(catalog));

    CHECK(zarc_catalog_publish(NULL, 1u, 1u, 2u, 3u) == ZARC_INVALID);
    CHECK(zarc_catalog_publish(&catalog, 0u, 1u, 2u, 3u) == ZARC_INVALID);
    CHECK(zarc_catalog_publish(&catalog, 1u, 0u, 2u, 3u) == ZARC_INVALID);
    /* Outcomes a tester cannot tell apart are not configured responses. */
    CHECK(zarc_catalog_publish(&catalog, 1u, 1u, 1u, 3u) == ZARC_INVALID);
    CHECK(zarc_catalog_publish(&catalog, 1u, 1u, 2u, 2u) == ZARC_INVALID);
    /* Nothing can be added before the catalog has a version. */
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT,
        1u, 0x62u, true) == ZARC_UNAVAILABLE);
    CHECK(zarc_catalog_publish(&catalog, 7u, 1u, 2u, 3u) == ZARC_OK);
    CHECK(catalog.version == 7u);
    /* A published catalog is not republished under a new version. */
    CHECK(zarc_catalog_publish(&catalog, 8u, 1u, 2u, 3u) == ZARC_CONFLICT);
}

static void test_entries(void)
{
    struct zarc_diagnostic_catalog catalog;
    prepare(&catalog);

    CHECK(zarc_catalog_add(NULL, 0x22u, 1u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT, 1u,
        1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0u, 1u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT, 1u,
        1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT,
        1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, (enum zarc_diag_semantics)9,
        ZARC_DIAG_DEFAULT, 1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, ZARC_DIAG_READ,
        (enum zarc_diag_session)9, 1u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT,
        0u, 1u, true) == ZARC_INVALID);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, ZARC_DIAG_READ, ZARC_DIAG_DEFAULT,
        1u, 0u, true) == ZARC_INVALID);
    /* A read-only entry cannot declare an effect. */
    CHECK(zarc_catalog_add(&catalog, 0x22u, 1u, ZARC_DIAG_WRITE, ZARC_DIAG_DEFAULT,
        1u, 1u, true) == ZARC_INVALID);
    /* The same service and identifier pair appears once. */
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF190u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_CONFLICT);
    CHECK(catalog.refusals == 1u);

    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF191u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_OK);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF192u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_OK);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF193u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_OK);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF194u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_OK);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF195u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_OK);
    CHECK(catalog.count == ZARC_CATALOG_SERVICES);
    CHECK(zarc_catalog_add(&catalog, 0x22u, 0xF196u, ZARC_DIAG_READ,
        ZARC_DIAG_DEFAULT, 1u, 0x62u, true) == ZARC_FULL);

    CHECK(zarc_catalog_supported(&catalog, 0x22u, 0xF190u) == true);
    CHECK(zarc_catalog_supported(&catalog, 0x22u, 0xF1FFu) == false);
    CHECK(zarc_catalog_supported(NULL, 0x22u, 0xF190u) == false);
}

static void test_admission(void)
{
    struct zarc_diagnostic_catalog catalog;
    uint32_t response = 0u;
    prepare(&catalog);

    CHECK(zarc_catalog_admit(NULL, ZARC_DIAG_DEFAULT, 1u, 0x22u, 0xF190u,
        &response) == ZARC_INVALID);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_DEFAULT, 1u, 0x22u, 0xF190u,
        NULL) == ZARC_INVALID);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_DEFAULT, 0u, 0x22u, 0xF190u,
        &response) == ZARC_INVALID);
    CHECK(zarc_catalog_admit(&catalog, (enum zarc_diag_session)9, 1u, 0x22u,
        0xF190u, &response) == ZARC_INVALID);

    /* Authorized read in the default session. */
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_DEFAULT, 1u, 0x22u, 0xF190u,
        &response) == ZARC_OK);
    CHECK(response == 0x62u);

    /* An unknown identifier is unsupported, with the configured code. */
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_DEFAULT, 1u, 0x22u, 0xF1FFu,
        &response) == ZARC_UNKNOWN);
    CHECK(response == RESP_UNSUPPORTED);
    CHECK(zarc_catalog_supported(&catalog, 0x22u, 0xF1FFu) == false);

    /* A write needs both the extended session and the writing role. */
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_DEFAULT, 2u, 0x2Eu, 0x0100u,
        &response) == ZARC_DENIED);
    CHECK(response == RESP_DENIED);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_EXTENDED, 1u, 0x2Eu, 0x0100u,
        &response) == ZARC_DENIED);
    CHECK(response == RESP_DENIED);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_EXTENDED, 2u, 0x2Eu, 0x0100u,
        &response) == ZARC_OK);
    CHECK(response == 0x6Eu);
    CHECK(catalog.denials == 2u);

    /* A present but unavailable service answers with the unavailable code. */
    CHECK(zarc_catalog_available(&catalog, 0x31u, 0x0201u, false) == ZARC_OK);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_PROGRAMMING, 4u, 0x31u, 0x0201u,
        &response) == ZARC_UNAVAILABLE);
    CHECK(response == RESP_UNAVAILABLE);
    CHECK(zarc_catalog_available(&catalog, 0x31u, 0x0201u, true) == ZARC_OK);
    CHECK(zarc_catalog_admit(&catalog, ZARC_DIAG_PROGRAMMING, 4u, 0x31u, 0x0201u,
        &response) == ZARC_OK);
    CHECK(response == 0x71u);
    CHECK(zarc_catalog_available(&catalog, 0x31u, 0x9999u, false) == ZARC_UNAVAILABLE);
    CHECK(catalog.refusals == 3u);
}

static void test_codes(void)
{
    struct zarc_diagnostic_catalog catalog;
    struct zarc_catalog_code code;
    memset(&code, 0, sizeof(code));
    prepare(&catalog);

    CHECK(zarc_catalog_map(NULL, 1u, 0x22u, 0xF190u, 1u) == ZARC_INVALID);
    CHECK(zarc_catalog_map(&catalog, 0u, 0x22u, 0xF190u, 1u) == ZARC_INVALID);
    CHECK(zarc_catalog_map(&catalog, 1u, 0x22u, 0xF190u, 0u) == ZARC_INVALID);
    /* A code cannot point at a service the catalog does not publish. */
    CHECK(zarc_catalog_map(&catalog, 1u, 0x22u, 0xF1FFu, 1u) == ZARC_UNAVAILABLE);

    CHECK(zarc_catalog_map(&catalog, 0x0A1234u, 0x22u, 0xF190u, 5u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 0x0A1234u, 0x2Eu, 0x0100u, 6u) == ZARC_CONFLICT);
    CHECK(catalog.refusals == 2u);

    CHECK(zarc_catalog_code(&catalog, 0x0A1234u, &code) == ZARC_OK);
    CHECK(code.dtc == 0x0A1234u);
    CHECK(code.service == 0x22u);
    CHECK(code.identifier == 0xF190u);
    CHECK(code.failure == 5u);
    CHECK(zarc_catalog_code(&catalog, 0x0A9999u, &code) == ZARC_UNAVAILABLE);
    CHECK(zarc_catalog_code(NULL, 0x0A1234u, &code) == ZARC_INVALID);
    CHECK(zarc_catalog_code(&catalog, 0x0A1234u, NULL) == ZARC_INVALID);

    CHECK(zarc_catalog_map(&catalog, 2u, 0x22u, 0xF190u, 1u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 3u, 0x22u, 0xF190u, 1u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 4u, 0x22u, 0xF190u, 1u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 5u, 0x22u, 0xF190u, 1u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 6u, 0x22u, 0xF190u, 1u) == ZARC_OK);
    CHECK(zarc_catalog_map(&catalog, 7u, 0x22u, 0xF190u, 1u) == ZARC_FULL);
    CHECK(catalog.code_count == ZARC_CATALOG_DTCS);
}

int main(void)
{
    test_publication();
    test_entries();
    test_admission();
    test_codes();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-DIAGNOSTIC-CATALOG PASS\n");
    return 0;
}
