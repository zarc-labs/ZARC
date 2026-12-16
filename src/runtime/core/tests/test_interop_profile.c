/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/interop_profile.h"
#include "oaif_compatibility_preview.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_publication(void)
{
    struct zarc_interop_binding binding;
    memset(&binding, 0, sizeof(binding));

    CHECK(zarc_interop_publish(NULL, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_EXCHANGE,
        1u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, (enum zarc_interop_peer)9, 1u,
        ZARC_INTEROP_EXCHANGE, 1u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 0u, ZARC_INTEROP_EXCHANGE,
        1u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    /* A direction of none describes nothing. */
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_NONE,
        1u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u,
        (enum zarc_interop_direction)9, 1u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_SEND,
        0u, 1u, 1u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_SEND,
        1u, 0u, 0u, 64u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_SEND,
        1u, 1u, 1u, 0u, 1u) == ZARC_INVALID);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_SEND,
        1u, 1u, 1u, 64u, 0u) == ZARC_INVALID);
    /* A realized behaviour outside the mandatory set is not part of the binding. */
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_SEND,
        1u, 0x1u, 0x2u, 64u, 1u) == ZARC_INVALID);

    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_EXCHANGE,
        1u, 0x3u, 0x3u, 64u, 7u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 1u, ZARC_INTEROP_EXCHANGE,
        1u, 0x3u, 0x3u, 64u, 7u) == ZARC_CONFLICT);
    CHECK(binding.refusals == 1u);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_J1939, 2u, ZARC_INTEROP_RECEIVE,
        1u, 0x1u, 0x0u, 8u, 3u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_OEM, 1u, ZARC_INTEROP_SEND, 1u,
        0x1u, 0x1u, 16u, 4u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 1u, ZARC_INTEROP_EXCHANGE,
        1u, 0x1u, 0x1u, 1u, 5u) == ZARC_OK);
    CHECK(binding.count == ZARC_INTEROP_PROFILES);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_NETWORK, 1u, ZARC_INTEROP_RECEIVE,
        1u, 0x1u, 0x1u, 1u, 6u) == ZARC_FULL);
}

static void test_admission(void)
{
    struct zarc_interop_binding binding;
    uint32_t missing = 0u;
    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_AUTOSAR, 2u, ZARC_INTEROP_EXCHANGE,
        0x3u, 0x3u, 0x3u, 64u, 1u) == ZARC_OK);
    /* The J1939 binding makes two behaviours mandatory but realizes one. */
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_J1939, 2u, ZARC_INTEROP_RECEIVE,
        1u, 0x3u, 0x1u, 8u, 3u) == ZARC_OK);

    CHECK(zarc_interop_admit(NULL, ZARC_PEER_AUTOSAR, 2u, 1u, &missing) ==
        ZARC_INVALID);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_AUTOSAR, 2u, 1u, NULL) ==
        ZARC_INVALID);
    CHECK(zarc_interop_admit(&binding, (enum zarc_interop_peer)9, 2u, 1u, &missing)
        == ZARC_INVALID);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_AUTOSAR, 2u, 0u, &missing) ==
        ZARC_INVALID);

    /* A peer with no binding at all is unknown, not a mismatch. */
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_OEM, 1u, 1u, &missing) ==
        ZARC_UNKNOWN);
    CHECK(binding.mismatches == 0u);
    /* The same peer at an unpublished version is a mismatch. */
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_AUTOSAR, 1u, 1u, &missing) ==
        ZARC_INCOMPATIBLE);
    CHECK(missing == 0u);
    CHECK(binding.mismatches == 1u);

    /* An unrealized mandatory behaviour is refused and named. */
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_J1939, 2u, 1u, &missing) ==
        ZARC_INCOMPATIBLE);
    CHECK(missing == 0x2u);
    CHECK(binding.linked == false);

    /* An unauthorized role is denied. */
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_AUTOSAR, 2u, 0x4u, &missing) ==
        ZARC_DENIED);
    CHECK(binding.linked == false);

    CHECK(zarc_interop_admit(&binding, ZARC_PEER_AUTOSAR, 2u, 0x2u, &missing) ==
        ZARC_OK);
    CHECK(binding.linked == true);
    CHECK(binding.active_peer == (uint16_t)ZARC_PEER_AUTOSAR);
    CHECK(binding.refusals == 3u);
}

static void test_exchange_and_loss(void)
{
    struct zarc_interop_binding binding;
    uint32_t missing = 0u;
    uint32_t limit = 0u;
    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_OEM, 1u, ZARC_INTEROP_SEND,
        1u, 0x1u, 0x1u, 16u, 4u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 1u, ZARC_INTEROP_EXCHANGE,
        1u, 0x1u, 0x1u, 1u, 5u) == ZARC_OK);

    /* No exchange before the link is admitted. */
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) ==
        ZARC_UNAVAILABLE);
    CHECK(zarc_interop_exchange(NULL, ZARC_INTEROP_SEND, &limit) == ZARC_INVALID);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, NULL) == ZARC_INVALID);

    CHECK(zarc_interop_admit(&binding, ZARC_PEER_OEM, 1u, 1u, &missing) == ZARC_OK);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) == ZARC_OK);
    CHECK(limit == 16u);
    /* A send-only binding cannot be used to receive. */
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_RECEIVE, &limit) ==
        ZARC_DENIED);
    CHECK(zarc_interop_exchange(&binding, (enum zarc_interop_direction)9, &limit) ==
        ZARC_INVALID);
    CHECK(binding.exchanges == 1u);

    /* An exchange binding covers both directions. */
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 1u, &missing) == ZARC_OK);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_RECEIVE, &limit) == ZARC_OK);
    CHECK(limit == 1u);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) == ZARC_OK);

    /* Loss is explicit, exchanges stop, and admission is the recovery. */
    CHECK(zarc_interop_lost(&binding) == ZARC_OK);
    CHECK(binding.linked == false);
    CHECK(binding.lost == true);
    CHECK(binding.losses == 1u);
    CHECK(zarc_interop_lost(&binding) == ZARC_CONFLICT);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) ==
        ZARC_UNAVAILABLE);

    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 1u, &missing) == ZARC_OK);
    CHECK(binding.lost == false);
    CHECK(binding.recoveries == 1u);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) == ZARC_OK);
}

/* A refusal of a new proposal is not loss of an existing local link.
 * Characterize the native policy before introducing exact-digest negotiation. */
static void test_oaif_provider_boundaries(void)
{
    struct zarc_interop_binding binding;
    uint32_t missing = 99u, limit = 99u;
    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 1u,
        ZARC_INTEROP_SEND, 1u, 3u, 3u, 16u, 7u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 2u,
        ZARC_INTEROP_SEND, 1u, 3u, 1u, 32u, 8u) == ZARC_OK);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 1u, &missing) == ZARC_OK);
    const uint8_t active = binding.active;
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 2u, 1u, &missing)
          == ZARC_INCOMPATIBLE);
    CHECK(missing == 2u && binding.linked && binding.active == active);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 3u, 1u, &missing)
          == ZARC_INCOMPATIBLE);
    CHECK(missing == 0u && binding.linked && binding.active == active);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 2u, &missing)
          == ZARC_DENIED);
    CHECK(binding.linked && binding.active == active);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_RECEIVE, &limit) == ZARC_DENIED);
    CHECK(limit == 99u);
    CHECK(zarc_interop_exchange(&binding, ZARC_INTEROP_SEND, &limit) == ZARC_OK);
    CHECK(limit == 16u);
    CHECK(zarc_interop_lost(&binding) == ZARC_OK);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 2u, 1u, &missing)
          == ZARC_INCOMPATIBLE);
    CHECK(!binding.linked && binding.lost);
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 1u, &missing) == ZARC_OK);
    CHECK(binding.linked && !binding.lost && binding.recoveries == 1u);
}

static void test_oaif_provider_preview(void)
{
    struct zarc_interop_binding binding, before;
    memset(&binding, 0, sizeof(binding));
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 1u,
        ZARC_INTEROP_SEND, 3u, 3u, 3u, 16u, 7u) == ZARC_OK);
    CHECK(zarc_interop_publish(&binding, ZARC_PEER_FILE, 2u,
        ZARC_INTEROP_EXCHANGE, 1u, 3u, 1u, 32u, 8u) == ZARC_OK);
    struct review_provider_request req = {binding.profiles[0], 3u, ZARC_INTEROP_SEND};
    memcpy(&before, &binding, sizeof(binding));
    struct review_result r = review_provider_preview(&binding, &req);
    CHECK(r.status == REVIEW_PREVIEW_ONLY && r.native_called && r.native_status == ZARC_OK && r.value == 16u);
    CHECK(memcmp(&before, &binding, sizeof(binding)) == 0 && !binding.linked);
    /* Every requested role, not just one overlapping bit. */
    for (uint32_t roles = 0u; roles < 16u; ++roles) {
        req.roles = roles;
        r = review_provider_preview(&binding, &req);
        enum review_status expected = roles == 0u ? REVIEW_INVALID :
            ((roles & 3u) == roles ? REVIEW_PREVIEW_ONLY : REVIEW_ROLE);
        CHECK(r.status == expected);
        if (expected != REVIEW_PREVIEW_ONLY) CHECK(!r.native_called && r.value == 0u);
        CHECK(memcmp(&before, &binding, sizeof(binding)) == 0);
    }
    req.roles = 1u;
    req.direction = ZARC_INTEROP_RECEIVE;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_DIRECTION);
    req.direction = ZARC_INTEROP_EXCHANGE;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_DIRECTION);
    req.direction = ZARC_INTEROP_NONE;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_INVALID);
    req.direction = ZARC_INTEROP_SEND;
    req.expected.semantics++;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_IDENTITY);
    req.expected = binding.profiles[0]; req.expected.limit++;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_IDENTITY);
    req.expected = binding.profiles[1];
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_FEATURES);
    req.expected = binding.profiles[0];
    uint32_t missing = 0u;
    CHECK(zarc_interop_admit(&binding, ZARC_PEER_FILE, 1u, 1u, &missing) == ZARC_OK);
    CHECK(zarc_interop_lost(&binding) == ZARC_OK);
    memcpy(&before, &binding, sizeof(binding));
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_PREVIEW_ONLY);
    CHECK(memcmp(&before, &binding, sizeof(binding)) == 0 && binding.lost);
    binding.profiles[1] = binding.profiles[0];
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_INVALID);
    binding.count = ZARC_INTEROP_PROFILES + 1u;
    CHECK(review_provider_preview(&binding, &req).status == REVIEW_INVALID);
    CHECK(review_provider_preview(NULL, &req).status == REVIEW_INVALID);
}

int main(void)
{
    test_oaif_provider_preview();
    test_oaif_provider_boundaries();
    test_publication();
    test_admission();
    test_exchange_and_loss();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-INTEROP-PROFILE PASS\n");
    return 0;
}
