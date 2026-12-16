/* SPDX-License-Identifier: Apache-2.0 */
#include "zarc/session_reset.h"

#include <stdio.h>
#include <string.h>

static int failures;

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #expr); failures++; } } while (0)

static void test_epoch_and_assumptions(void)
{
    struct zarc_session session;
    uint32_t epoch;
    memset(&session, 0, sizeof(session));

    CHECK(zarc_session_init(NULL, 1u, 0u) == ZARC_INVALID);
    CHECK(zarc_session_init(&session, 0u, 0u) == ZARC_INVALID);
    CHECK(zarc_session_init(&session, 5u, 1000u) == ZARC_OK);
    epoch = session.epoch;

    /* Nothing is assumed before a snapshot exists. */
    CHECK(zarc_session_assume(&session, 1u, 1010u) == ZARC_DENIED);
    CHECK(session.refusals == 1u);
    CHECK(zarc_session_snapshot(&session, 1020u) == ZARC_OK);
    CHECK(zarc_session_assume(&session, 1u, 1030u) == ZARC_OK);
    CHECK(zarc_session_assume(&session, 1u, 1030u) == ZARC_CONFLICT);
    CHECK(session.assumption_count == 1u);

    /* The reset opens a new epoch and invalidates the old one. */
    CHECK(zarc_session_reset(&session, ZARC_RESET_SOFTWARE, true, epoch, 2000u) ==
        ZARC_OK);
    CHECK(session.epoch == epoch + 1u);
    CHECK(session.assumption_count == 0u);
    CHECK(session.snapshot_fresh == false);
    CHECK(zarc_session_epoch_matches(&session, epoch) == false);
    CHECK(zarc_session_epoch_matches(&session, session.epoch) == true);
    CHECK(zarc_session_epoch_matches(&session, 0u) == false);
    /* Retained state is not a fresh snapshot. */
    CHECK(zarc_session_assume(&session, 2u, 2010u) == ZARC_DENIED);
    CHECK(zarc_session_snapshot(&session, 2020u) == ZARC_OK);
    CHECK(zarc_session_assume(&session, 2u, 2030u) == ZARC_OK);
}

static void test_retained_reuse(void)
{
    struct zarc_session session;
    uint32_t epoch;
    memset(&session, 0, sizeof(session));
    CHECK(zarc_session_init(&session, 9u, 0u) == ZARC_OK);
    epoch = session.epoch;

    /* A software reset with valid state from the replaced epoch reuses it. */
    CHECK(zarc_session_reset(&session, ZARC_RESET_SOFTWARE, true, epoch, 100u) ==
        ZARC_OK);
    CHECK(session.retained_reused == true);
    CHECK(session.cause == ZARC_RESET_SOFTWARE);

    /* A cold power-on reset never reuses retained state. */
    epoch = session.epoch;
    CHECK(zarc_session_reset(&session, ZARC_RESET_POWER_ON, true, epoch, 200u) ==
        ZARC_OK);
    CHECK(session.retained_reused == false);

    /* A watchdog reset is not a warm reset either. */
    epoch = session.epoch;
    CHECK(zarc_session_reset(&session, ZARC_RESET_WATCHDOG, true, epoch, 300u) ==
        ZARC_OK);
    CHECK(session.retained_reused == false);

    /* Stale retained state from an older epoch is not reusable. */
    epoch = session.epoch;
    CHECK(zarc_session_reset(&session, ZARC_RESET_SOFTWARE, true, epoch - 1u,
        400u) == ZARC_OK);
    CHECK(session.retained_reused == false);
    /* Nor is state the storage itself reports as invalid. */
    epoch = session.epoch;
    CHECK(zarc_session_reset(&session, ZARC_RESET_SOFTWARE, false, epoch, 500u) ==
        ZARC_OK);
    CHECK(session.retained_reused == false);

    CHECK(zarc_session_reset(&session, (enum zarc_reset_cause)9, true, epoch, 600u)
        == ZARC_INVALID);
}

static void test_assumption_capacity(void)
{
    struct zarc_session session;
    uint32_t key;
    memset(&session, 0, sizeof(session));
    CHECK(zarc_session_init(&session, 1u, 0u) == ZARC_OK);
    CHECK(zarc_session_snapshot(&session, 10u) == ZARC_OK);
    for (key = 1u; key <= ZARC_SESSION_ASSUMPTIONS; key++)
        CHECK(zarc_session_assume(&session, key, 20u) == ZARC_OK);
    CHECK(zarc_session_assume(&session, 100u, 20u) == ZARC_FULL);
    CHECK(session.assumption_count == ZARC_SESSION_ASSUMPTIONS);
    CHECK(zarc_session_assume(&session, 0u, 20u) == ZARC_INVALID);
    CHECK(zarc_session_snapshot(NULL, 0u) == ZARC_INVALID);
}

int main(void)
{
    test_epoch_and_assumptions();
    test_retained_reuse();
    test_assumption_capacity();
    if (failures != 0) { fprintf(stderr, "%d failure(s)\n", failures); return 1; }
    printf("ZARC-SESSION-RESET PASS\n");
    return 0;
}
